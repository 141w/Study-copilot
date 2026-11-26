"""Stage 3 服务层测试：文档管理 / 抽取审核 / 本体报告。

用 SQLite 内存库（conftest 的 db_session fixture），不连真库。
重点覆盖：

1. v1 基线文档拒删（保护 M0-M5 可复现性）；
2. 五类资源统计必须五类都出现（没数据的显示 0，前端要能看出哪类没采集）；
3. 审核三态（approve/reject/defer）各自落到正确 status，且 reject 留痕不删；
4. CQ 汇总按 status 字段统计（不是 passed——读错字段会得到全 0 假象）。
"""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.experimental.netqa import service as svc
from app.experimental.netqa.models import (
    ExpNetqaConcept,
    ExpNetqaDocument,
    ExpNetqaRelation,
)


def _doc(
    doc_id: str,
    filename: str,
    source_type: str,
    corpus_version: str,
    *,
    chars: int = 1000,
):
    return ExpNetqaDocument(
        id=doc_id,
        user_id="u1",
        filename=filename,
        source_type=source_type,
        corpus_version=corpus_version,
        file_sha256="0" * 64,
        page_count=10,
        char_count=chars,
        status="ready",
    )


@pytest.fixture
async def seeded(db_session):
    """灌入 v1 基线文档 + v2 新文档 + 概念 + 关系。"""
    db_session.add_all([
        _doc("d1", "第01章.pptx", "slides", "netqa_v3"),
        _doc("d2", "408真题.md", "exam", "netqa_exam_v1"),
        _doc("d3", "教学大纲.docx", "syllabus", "netqa_v2"),
    ])
    db_session.add_all([
        ExpNetqaConcept(id="C_A", name="概念A", concept_type="CONCEPT"),
        ExpNetqaConcept(id="C_B", name="概念B", concept_type="CONCEPT"),
        ExpNetqaConcept(id="S_X", name="状态X", concept_type="STATE"),
    ])
    db_session.add_all([
        ExpNetqaRelation(
            id="r1", source_id="C_A", target_id="C_B",
            relation_type="PrerequisiteOf", strength="strong",
            status="active", confidence=0.9, signal="curated",
        ),
        ExpNetqaRelation(
            id="r2", source_id="C_A", target_id="C_B",
            relation_type="ContrastsWith", status="pending",
            confidence=0.5, signal="chapter_order_jaccard",
        ),
        ExpNetqaRelation(
            id="r3", source_id="C_A", target_id="C_A",
            relation_type="PrerequisiteOf", strength="strong",
            status="pending", confidence=0.4, signal="curated",
        ),
    ])
    await db_session.commit()
    return db_session


# ── Tab 1 文档管理 ──────────────────────────────────────────────


async def test_list_documents_returns_all_with_frozen_flag(seeded):
    res = await svc.list_documents(seeded)
    assert res["ok"] is True
    assert len(res["documents"]) == 3
    frozen = {d["filename"]: d["frozen"] for d in res["documents"]}
    assert frozen["第01章.pptx"] is True   # netqa_v3 = v1 基线
    assert frozen["408真题.md"] is True    # netqa_exam_v1 = v1 基线
    assert frozen["教学大纲.docx"] is False  # netqa_v2 = 新语料


async def test_by_source_lists_all_five_types(seeded):
    """五类必须都出现——没采集的也要显示 0，前端要能看出缺口。"""
    res = await svc.list_documents(seeded)
    types = [x["source_type"] for x in res["by_source"]]
    assert types == ["syllabus", "textbook", "slides", "exam", "online"]
    present = {x["source_type"]: x["present"] for x in res["by_source"]}
    assert present["syllabus"] is True
    assert present["slides"] is True
    assert present["textbook"] is False
    assert present["online"] is False
    # 缺失的两类 chunk 数必须是 0，不能是 None
    for x in res["by_source"]:
        if not x["present"]:
            assert x["chunks"] == 0
            assert x["documents"] == 0


async def test_list_documents_filters_by_source_type(seeded):
    res = await svc.list_documents(seeded, source_type="syllabus")
    assert len(res["documents"]) == 1
    assert res["documents"][0]["filename"] == "教学大纲.docx"


async def test_delete_v1_baseline_document_is_refused(seeded):
    """v1 基线文档拒删——删了 M0-M5 就没法复现。"""
    res = await svc.delete_document(seeded, "d1")
    assert res["ok"] is False
    assert res["reason"] == "frozen_baseline"
    assert "可复现" in res["detail"]
    # 确认没真删
    row = (
        await seeded.execute(select(ExpNetqaDocument).where(ExpNetqaDocument.id == "d1"))
    ).scalar_one_or_none()
    assert row is not None


async def test_delete_v2_document_succeeds(seeded):
    res = await svc.delete_document(seeded, "d3")
    assert res["ok"] is True
    assert res["deleted"] == "教学大纲.docx"


async def test_delete_missing_document(seeded):
    res = await svc.delete_document(seeded, "nope")
    assert res["ok"] is False
    assert res["reason"] == "not_found"


# ── Tab 2 抽取审核 ──────────────────────────────────────────────


async def test_pending_queue_returns_pending_only(seeded):
    res = await svc.list_pending_relations(seeded)
    assert res["ok"] is True
    assert res["total"] == 2  # r2, r3（r1 是 active）
    ids = {i["id"] for i in res["items"]}
    assert ids == {"r2", "r3"}
    # 每条都带两端概念名（前端不用再查一次概念表）
    for item in res["items"]:
        assert item["source"]["name"]
        assert item["target"]["name"]


async def test_pending_queue_filters_by_signal(seeded):
    res = await svc.list_pending_relations(seeded, signal="curated")
    assert res["total"] == 1
    assert res["items"][0]["id"] == "r3"


async def test_pending_queue_only_unjudged(seeded):
    """only_unjudged 只返回 llm_verdict 为空的。"""
    rel = (
        await seeded.execute(
            select(ExpNetqaRelation).where(ExpNetqaRelation.id == "r2")
        )
    ).scalar_one()
    rel.llm_verdict = "reject"
    await seeded.commit()

    res = await svc.list_pending_relations(seeded, only_unjudged=True)
    assert res["total"] == 1
    assert res["items"][0]["id"] == "r3"


async def test_review_approve_activates_relation(seeded):
    res = await svc.review_relation(
        seeded, "r2", action="approve", reviewer_id="user-1", note="原文明确"
    )
    assert res["ok"] is True
    assert res["new_status"] == "active"
    rel = (
        await seeded.execute(
            select(ExpNetqaRelation).where(ExpNetqaRelation.id == "r2")
        )
    ).scalar_one()
    assert rel.status == "active"
    assert rel.reviewed_by == "user-1"
    assert rel.reviewed_at is not None
    # 人工意见追加而不覆盖模型判定
    assert "[人工终审:approve] 原文明确" in (rel.llm_reason or "")


async def test_review_reject_keeps_trace(seeded):
    """reject 是 rejected 不是删除——留痕防误杀。"""
    res = await svc.review_relation(
        seeded, "r2", action="reject", reviewer_id="user-1"
    )
    assert res["new_status"] == "rejected"
    rel = (
        await seeded.execute(
            select(ExpNetqaRelation).where(ExpNetqaRelation.id == "r2")
        )
    ).scalar_one_or_none()
    assert rel is not None  # 行还在
    assert rel.status == "rejected"


async def test_review_defer_stays_pending(seeded):
    res = await svc.review_relation(
        seeded, "r2", action="defer", reviewer_id="user-1", note="资料不足"
    )
    assert res["new_status"] == "pending"


async def test_review_invalid_action_rejected(seeded):
    res = await svc.review_relation(
        seeded, "r2", action="delete", reviewer_id="user-1"
    )
    assert res["ok"] is False
    assert res["reason"] == "invalid_action"


async def test_review_missing_relation(seeded):
    res = await svc.review_relation(
        seeded, "nope", action="approve", reviewer_id="user-1"
    )
    assert res["ok"] is False
    assert res["reason"] == "not_found"


async def test_review_stats_counts_by_status(seeded):
    res = await svc.get_review_stats(seeded)
    assert res["by_status"]["active"]["total"] == 1
    assert res["by_status"]["pending"]["total"] == 2
    assert res["by_status"]["pending"]["llm_judged"] == 0


# ── Tab 3 本体报告 ──────────────────────────────────────────────


async def test_ontology_report_structure(seeded):
    res = await svc.build_ontology_report(seeded)
    assert res["ok"] is True
    assert res["concepts"] == 3
    assert res["relations"] == 1  # 只读 active
    assert [r["rule"] for r in res["validation"]["rules"]] == ["C1", "C2", "C3"]
    assert set(res["inference"]) == {
        "r1_contrast_symmetry",
        "r2_prerequisite_transitivity",
        "r3_mitigation_chain",
    }


async def test_ontology_report_cq_summary_uses_status_field(seeded):
    """CQ 汇总必须按 status 字段统计，不是 passed。

    ontology.py 的判定字段叫 status（pass/partial/fail），
    读成 passed 会得到「全 0」的假象——2026-11-26 实测踩过。
    """
    res = await svc.build_ontology_report(seeded)
    cq = res["cq"]
    assert cq, "CQ should not be None"
    summary = res["cq_summary"]
    assert summary is not None
    assert summary["total"] == len(cq)
    assert summary["pass"] + summary["partial"] + summary["fail"] == len(cq)
    # 每条 CQ 项必须有 status 字段
    for item in cq:
        assert item["status"] in ("pass", "partial", "fail")


async def test_ontology_report_catches_c1_violation(seeded):
    """SolvesProblem 指向非 STATE 必须被抓出来。"""
    seeded.add(
        ExpNetqaRelation(
            id="r_bad", source_id="C_A", target_id="C_B",
            relation_type="SolvesProblem", status="active",
        )
    )
    await seeded.commit()
    res = await svc.build_ontology_report(seeded)
    c1 = next(r for r in res["validation"]["rules"] if r["rule"] == "C1")
    assert c1["passed"] is False
    assert c1["violations"] >= 1


async def test_ontology_report_detects_cycle(seeded):
    """强先修成环必须被 C2 抓到。"""
    # fixture 已有 r1: C_A->C_B strong active，补反向边即构成 2-环
    seeded.add(
        ExpNetqaRelation(
            id="c2", source_id="C_B", target_id="C_A",
            relation_type="PrerequisiteOf", strength="strong", status="active",
        )
    )
    await seeded.commit()
    res = await svc.build_ontology_report(seeded)
    c2 = next(r for r in res["validation"]["rules"] if r["rule"] == "C2")
    assert c2["passed"] is False


async def test_load_ontology_from_db_active_only(seeded):
    concepts, relations = await svc.load_ontology_from_db(seeded)
    assert len(concepts) == 3
    assert len(relations) == 1
    assert relations[0]["id"] == "r1"


async def test_load_ontology_from_db_include_pending(seeded):
    concepts, relations = await svc.load_ontology_from_db(
        seeded, include_pending=True
    )
    assert len(relations) == 3


async def test_export_ontology_files_writes_both_formats(seeded, tmp_path):
    res = await svc.export_ontology_files(seeded, tmp_path)
    assert res["ok"] is True
    assert res["roundtrip_consistent"] is True
    assert res["stats"]["individuals"] == 3
    from pathlib import Path

    assert Path(res["owl_path"]).exists()
    assert Path(res["ttl_path"]).exists()


async def test_sync_to_neo4j_degrades_when_unconfigured(seeded, monkeypatch):
    """未配置 Neo4j 必须降级而不是抛异常。"""
    for k in ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD"):
        monkeypatch.delenv(k, raising=False)
    res = await svc.sync_ontology_to_neo4j(seeded)
    assert res["ok"] is False
    assert res["degraded"] is True


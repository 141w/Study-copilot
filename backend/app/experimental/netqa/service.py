"""Stage 3 实验通道服务层：文档管理 / 抽取审核 / 本体构建导出。

对应任务书五大功能模块中的前三个（文档管理、知识抽取、本体生成与存储）。
逻辑集中在这里而不是散在 router.py 里，原因：

* router.py 已 450+ 行，再塞 CRUD 会失控；
* 服务层函数可以不经过 HTTP 直接单测（构造 session 即可）；
* 后续 Tab 2 的前端轮询、Tab 3 的异步构建都要复用同一套逻辑。
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.experimental.netqa.models import (
    ExpNetqaChunk,
    ExpNetqaConcept,
    ExpNetqaDocument,
    ExpNetqaRelation,
    ExpNetqaUnit,
)

logger = logging.getLogger(__name__)

#: 五类资源的展示名与说明（Tab 1 分类统计用）。
SOURCE_TYPE_LABELS: dict[str, str] = {
    "syllabus": "教学大纲",
    "textbook": "教材核心章",
    "slides": "配套课件",
    "exam": "习题/408真题",
    "online": "在线资源",
}

#: v1 基线版本（只读冻结，Tab 1 要标出来防止误删）。
V1_CORPUS_VERSIONS: tuple[str, ...] = ("netqa_v3", "netqa_exam_v1")


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _iso(value: Any) -> str | None:
    """把时间字段安全转 ISO 字符串。

    PostgreSQL 驱动返回 datetime，SQLite 返回 str——直接 .isoformat()
    会在 SQLite 测试库上炸（AttributeError: 'str' has no attribute）。
    """
    if value is None:
        return None
    if isinstance(value, str):
        return value
    iso = getattr(value, "isoformat", None)
    return iso() if callable(iso) else str(value)


# ── Tab 1 · 文档管理 ─────────────────────────────────────────────


async def list_documents(
    session: AsyncSession,
    *,
    source_type: str | None = None,
    corpus_version: str | None = None,
    include_frozen: bool = True,
) -> dict[str, Any]:
    """列文档 + 按五类资源聚合统计。

    Args:
        source_type: 只列某一类；None = 全部。
        corpus_version: 只列某一语料版本；None = 全部。
        include_frozen: 是否包含 v1 基线文档（默认含，但会打 frozen 标记）。
    """
    conds: list[str] = ["1=1"]
    params: dict[str, Any] = {}
    if source_type:
        conds.append("d.source_type = :st")
        params["st"] = source_type
    if corpus_version:
        conds.append("d.corpus_version = :cv")
        params["cv"] = corpus_version
    where = " AND ".join(conds)

    rows = (
        await session.execute(
            text(
                f"""
                SELECT d.id, d.filename, d.source_type, d.corpus_version,
                       d.file_sha256, d.page_count, d.char_count, d.status,
                       d.created_at,
                       (SELECT count(*) FROM exp_netqa_units u
                         WHERE u.document_id = d.id) AS units,
                       (SELECT count(*) FROM exp_netqa_chunks c
                         WHERE c.document_id = d.id
                           AND c.duplicate_of IS NULL
                           AND c.subsumed_by IS NULL
                           AND c.low_text = FALSE) AS chunks
                FROM exp_netqa_documents d
                WHERE {where}
                ORDER BY d.source_type, d.filename
                """
            ),
            params,
        )
    ).mappings().all()

    documents = []
    for r in rows:
        cv = r["corpus_version"] or ""
        documents.append({
            "id": r["id"],
            "filename": r["filename"],
            "source_type": r["source_type"],
            "source_label": SOURCE_TYPE_LABELS.get(r["source_type"], r["source_type"]),
            "corpus_version": cv,
            "frozen": cv in V1_CORPUS_VERSIONS,
            "file_sha256": r["file_sha256"],
            "page_count": r["page_count"],
            "char_count": r["char_count"],
            "units": r["units"],
            "chunks": r["chunks"],
            "status": r["status"],
            "created_at": _iso(r["created_at"]),
        })

    by_source = await summarize_by_source(session)
    return {"ok": True, "documents": documents, "by_source": by_source}


async def summarize_by_source(session: AsyncSession) -> list[dict[str, Any]]:
    """按五类资源聚合，保证五类都出现（没数据的也显示 0）。

    前端 Tab 1 的分类卡片要能看出「哪一类还没采集」——所以不能只返回
    有数据的类。
    """
    # 用相关子查询而非 `= ANY(SELECT ...)`：后者在 SQLite 上不成立，
    # 而测试库是 SQLite（2026-11-26 实测踩过）。EXISTS 形式 PG/SQLite 都支持。
    rows = (
        await session.execute(
            text(
                "SELECT d.source_type, d.corpus_version, "
                "count(*) AS docs, "
                "coalesce(sum(d.char_count), 0) AS chars, "
                "(SELECT count(*) FROM exp_netqa_chunks c "
                "  WHERE c.document_id IN ( "
                "      SELECT x.id FROM exp_netqa_documents x "
                "      WHERE x.source_type = d.source_type "
                "        AND x.corpus_version = d.corpus_version) "
                "    AND c.low_text = FALSE "
                "    AND c.duplicate_of IS NULL "
                "    AND c.subsumed_by IS NULL) AS chunks "
                "FROM exp_netqa_documents d "
                "GROUP BY d.source_type, d.corpus_version "
                "ORDER BY d.source_type, d.corpus_version"
            )
        )
    ).mappings().all()

    out: list[dict[str, Any]] = []
    for st in SOURCE_TYPE_LABELS:
        matched = [r for r in rows if r["source_type"] == st]
        out.append({
            "source_type": st,
            "label": SOURCE_TYPE_LABELS[st],
            "documents": sum(int(r["docs"]) for r in matched),
            "chunks": sum(int(r["chunks"]) for r in matched),
            "chars": sum(int(r["chars"]) for r in matched),
            "versions": sorted({r["corpus_version"] for r in matched}),
            "present": bool(matched),
        })
    return out


async def delete_document(session: AsyncSession, doc_id: str) -> dict[str, Any]:
    """删文档（FK CASCADE 连带 units/chunks）。

    **v1 基线文档拒绝删除**——那会破坏 M0-M5 的可复现性。
    返回 409 由 router 转 HTTPException。
    """
    doc = (
        await session.execute(
            select(ExpNetqaDocument).where(ExpNetqaDocument.id == doc_id)
        )
    ).scalar_one_or_none()
    if doc is None:
        return {"ok": False, "reason": "not_found"}
    if (doc.corpus_version or "") in V1_CORPUS_VERSIONS:
        return {
            "ok": False,
            "reason": "frozen_baseline",
            "detail": (
                f"{doc.filename} 属于 v1 基线语料（{doc.corpus_version}），"
                "删除会破坏 M0-M5 消融实验的可复现性，已拒绝。"
            ),
        }

    await session.execute(
        delete(ExpNetqaDocument).where(ExpNetqaDocument.id == doc_id)
    )
    await session.commit()
    return {"ok": True, "deleted": doc.filename}


# ── Tab 2 · 知识抽取与人工审核 ───────────────────────────────────


async def list_pending_relations(
    session: AsyncSession,
    *,
    limit: int = 50,
    offset: int = 0,
    signal: str | None = None,
    only_unjudged: bool = False,
) -> dict[str, Any]:
    """pending 关系审核队列（Tab 2 主体）。

    每条带：两端概念名、候选关系、规则信号、LLM 判定与理由、
    以及**证据切片原文**（前端要高亮 evidence_quote）。

    only_unjudged=True 只返回 llm_verdict 为空的——终审时优先处理
    「模型还没看过」的，避免人工重复劳动。
    """
    conds = ["r.status = 'pending'"]
    params: dict[str, Any] = {"lim": int(limit), "off": int(offset)}
    if signal:
        conds.append("r.signal = :sig")
        params["sig"] = signal
    if only_unjudged:
        conds.append("r.llm_verdict IS NULL")
    where = " AND ".join(conds)

    total = (
        await session.execute(
            text(f"SELECT count(*) FROM exp_netqa_relations r WHERE {where}"),
            params,
        )
    ).scalar() or 0

    rows = (
        await session.execute(
            text(
                f"""
                SELECT r.id, r.source_id, r.target_id, r.relation_type,
                       r.strength, r.confidence, r.signal, r.status,
                       r.llm_verdict, r.llm_reason, r.evidence_quote,
                       r.evidence_chunk_ids, r.reviewed_by, r.reviewed_at,
                       sc.name AS source_name, sc.concept_type AS source_type,
                       tc.name AS target_name, tc.concept_type AS target_type
                FROM exp_netqa_relations r
                LEFT JOIN exp_netqa_concepts sc ON sc.id = r.source_id
                LEFT JOIN exp_netqa_concepts tc ON tc.id = r.target_id
                WHERE {where}
                ORDER BY r.confidence DESC, r.id
                LIMIT :lim OFFSET :off
                """
            ),
            params,
        )
    ).mappings().all()

    items = []
    for r in rows:
        evidence = await _load_evidence_chunks(session, r["evidence_chunk_ids"])
        items.append({
            "id": r["id"],
            "source": {
                "id": r["source_id"],
                "name": r["source_name"] or r["source_id"],
                "type": r["source_type"],
            },
            "target": {
                "id": r["target_id"],
                "name": r["target_name"] or r["target_id"],
                "type": r["target_type"],
            },
            "relation_type": r["relation_type"],
            "strength": r["strength"],
            "confidence": r["confidence"],
            "signal": r["signal"],
            "llm_verdict": r["llm_verdict"],
            "llm_reason": r["llm_reason"],
            "evidence_quote": r["evidence_quote"],
            "evidence_chunks": evidence,
            "reviewed_by": r["reviewed_by"],
            "reviewed_at": _iso(r["reviewed_at"]),
        })

    return {"ok": True, "items": items, "total": int(total), "limit": limit, "offset": offset}


async def _load_evidence_chunks(
    session: AsyncSession, raw_ids: Any, limit: int = 3
) -> list[dict[str, Any]]:
    """按 id 取证据切片原文（供前端高亮 evidence_quote）。"""
    ids = raw_ids if isinstance(raw_ids, list) else []
    ids = [str(i) for i in ids][:limit]
    if not ids:
        return []
    rows = (
        await session.execute(
            text(
                """
                SELECT id, unit_title, section_path, locator, content
                FROM exp_netqa_chunks WHERE id = ANY(:ids)
                """
            ),
            {"ids": ids},
        )
    ).mappings().all()
    return [
        {
            "id": r["id"],
            "unit_title": r["unit_title"],
            "section_path": r["section_path"],
            "locator": r["locator"],
            "content": (r["content"] or "")[:1200],
        }
        for r in rows
    ]


async def review_relation(
    session: AsyncSession,
    relation_id: str,
    *,
    action: str,
    reviewer_id: str,
    note: str | None = None,
) -> dict[str, Any]:
    """人工终审单条候选关系。

    action:
        approve -> status=active（进入检索路径）
        reject  -> status=rejected（留痕不删，防误杀后可恢复）
        defer   -> 维持 pending（信息不足，留待后续）

    审核后必须 invalidate_concept_index()：概念/关系状态变了，
    「db」来源的实体链接索引要重建，否则新 active 的边不会生效。
    """
    if action not in ("approve", "reject", "defer"):
        return {"ok": False, "reason": "invalid_action"}

    rel = (
        await session.execute(
            select(ExpNetqaRelation).where(ExpNetqaRelation.id == relation_id)
        )
    ).scalar_one_or_none()
    if rel is None:
        return {"ok": False, "reason": "not_found"}

    new_status = {"approve": "active", "reject": "rejected", "defer": "pending"}[action]
    rel.status = new_status
    rel.reviewed_by = reviewer_id
    rel.reviewed_at = _now()
    if note:
        # 人工意见追加到 llm_reason 之后，不覆盖模型判定（两者都要留）
        suffix = "[人工终审:" + action + "] " + note
        rel.llm_reason = ((rel.llm_reason or "") + "\n" + suffix).strip()
    await session.commit()

    # 状态变了，动态概念索引要失效
    from app.experimental.netqa.concept_index import invalidate_concept_index

    invalidate_concept_index("db")

    return {
        "ok": True,
        "id": relation_id,
        "action": action,
        "new_status": new_status,
    }


async def get_review_stats(session: AsyncSession) -> dict[str, Any]:
    """审核队列概览（Tab 2 顶栏用）。"""
    rows = (
        await session.execute(
            text(
                "SELECT status, count(*) AS n, "
                "count(llm_verdict) AS judged, "
                "count(*) FILTER (WHERE signal = 'quote_mismatch') AS quote_mismatch "
                "FROM exp_netqa_relations GROUP BY status ORDER BY status"
            )
        )
    ).mappings().all()

    by_status = {
        r["status"]: {
            "total": int(r["n"]),
            "llm_judged": int(r["judged"]),
            "quote_mismatch": int(r["quote_mismatch"] or 0),
        }
        for r in rows
    }
    return {"ok": True, "by_status": by_status}


# ── Tab 3 · 本体生成与存储 ───────────────────────────────────────


async def load_ontology_from_db(
    session: AsyncSession,
    *,
    corpus_version: str | None = None,
    include_pending: bool = False,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """从库里读概念与关系（owl_exporter / reasoning 的输入）。

    include_pending=False 只读 active——与检索期实际使用的本体一致，
    「导出的就是检索走的」。人工审核台要看全量时才传 True。
    """
    c_conds = ["1=1"]
    c_params: dict[str, Any] = {}
    if not include_pending:
        c_conds.append("status = 'active'")
    if corpus_version:
        # 概念的 corpus_version 要经 chunk_concepts 反查，代价高；
        # 本体本身是跨版本的（v1 概念不随语料版本变），故此处只过滤关系侧。
        pass

    concepts = (
        await session.execute(
            text(
                "SELECT id, name, concept_type AS type, aliases, section_path, "
                "description, status FROM exp_netqa_concepts "
                "WHERE " + " AND ".join(c_conds) + " ORDER BY id"
            ),
            c_params,
        )
    ).mappings().all()

    r_conds = ["1=1"]
    r_params: dict[str, Any] = {}
    if not include_pending:
        r_conds.append("status = 'active'")
    relations = (
        await session.execute(
            text(
                "SELECT id, source_id, target_id, relation_type, strength, "
                "confidence, signal, status, evidence_chunk_ids "
                "FROM exp_netqa_relations "
                "WHERE " + " AND ".join(r_conds) + " ORDER BY id"
            ),
            r_params,
        )
    ).mappings().all()

    return [dict(c) for c in concepts], [dict(r) for r in relations]


async def build_ontology_report(session: AsyncSession) -> dict[str, Any]:
    """本体质检报告：CQ + C1-C3 + R1-R3（Tab 3 展示用）。

    三个来源：
    * ontology.py 的 evaluate_cqs —— 20 项能力问题；
    * reasoning.py 的 validate_all_constraints —— C1-C3；
    * reasoning.py 的 infer_all —— R1-R3 推出的隐含边。
    """
    from app.experimental.netqa import reasoning

    concepts, relations = await load_ontology_from_db(session)
    by_id = {c["id"]: c for c in concepts}

    validation = reasoning.validate_all_constraints(relations, by_id)
    inference = reasoning.infer_all(relations)
    inferred_counts = {k: len(v) for k, v in inference.items()}

    # CQ 需要 ConceptIndex；失败不该让整个报告挂掉
    cq_report = None
    try:
        from app.experimental.netqa.ontology import evaluate_cqs

        # evaluate_cqs(concepts, relations)：第一个参数是概念 id 可迭代对象，
        # 第二个是关系字典列表。别把 ConceptIndex 传进去——它的签名不是
        # (relations, index)（2026-11-26 实测踩过，传反了静默走 except 分支）。
        cq_report = evaluate_cqs(by_id.keys(), relations)
    except Exception as exc:
        logger.warning("CQ evaluation failed: %s", exc)

    cq_summary = None
    if cq_report:
        # status 取值 pass / partial / fail（ontology.py 的判定字段是 status，
        # 不是 passed——读错字段会得到「全 0」的假象）。
        counts = {"pass": 0, "partial": 0, "fail": 0}
        for item in cq_report:
            counts[item.get("status", "fail")] = counts.get(item.get("status", "fail"), 0) + 1
        cq_summary = {
            "total": len(cq_report),
            "pass": counts["pass"],
            "partial": counts["partial"],
            "fail": counts["fail"],
            # partial 多为「关系还在 pending 未终审」——终审后会转 pass，
            # 所以这个数也是 Tab 2 待办量的一个侧面印证。
            "note": "partial 通常因为相关关系尚未人工终审",
        }

    return {
        "ok": True,
        "concepts": len(concepts),
        "relations": len(relations),
        "validation": {
            "rules": [
                {
                    "rule": r["rule"],
                    "checked": r["checked"],
                    "violations": len(r["violations"]),
                    "passed": r["passed"],
                }
                for r in validation["rules"]
            ],
            "total_violations": validation["total_violations"],
            "passed": validation["passed"],
        },
        "inference": inferred_counts,
        "inferred_total": sum(inferred_counts.values()),
        "cq": cq_report,
        "cq_summary": cq_summary,
    }


async def export_ontology_files(
    session: AsyncSession,
    out_dir: Any,
    *,
    include_pending: bool = False,
) -> dict[str, Any]:
    """导出 OWL + TTL 到指定目录，返回文件路径与统计。

    用 load_ontology_from_db 取数（不连 jsonl 归档），这样 Tab 3 的
    「一键下载」永远反映**当前库状态**，而不是上次归档的快照。
    """
    from pathlib import Path

    from app.experimental.netqa.owl_exporter import export_owl, verify_roundtrip
    from app.experimental.netqa.tbox_service import get_approved_extensions

    extensions = await get_approved_extensions(session)
    concepts, relations = await load_ontology_from_db(
        session, include_pending=include_pending
    )
    if not concepts:
        return {"ok": False, "reason": "no_concepts"}

    res = export_owl(
        concepts, relations, Path(out_dir),
        only_active=not include_pending, extensions=extensions,
    )
    rt = verify_roundtrip(
        Path(res["owl_path"]), Path(res["ttl_path"]), extensions=extensions
    )
    return {
        "ok": True,
        "owl_path": res["owl_path"],
        "ttl_path": res["ttl_path"],
        "stats": res["stats"],
        "roundtrip_consistent": rt["consistent"],
    }


async def sync_ontology_to_neo4j(session: AsyncSession) -> dict[str, Any]:
    """把库内 active 本体同步到 Neo4j（Tab 3 一键同步）。

    未配置 Neo4j 时返回降级结果而不是报错——前端据此提示
    「图库未启用，已回退 PostgreSQL」，不至于让按钮点下去没反应。
    """
    from app.experimental.netqa import neo4j_store as ns

    concepts, relations = await load_ontology_from_db(session)
    if not concepts:
        return {"ok": False, "reason": "no_concepts"}
    return ns.sync_ontology(concepts, relations)


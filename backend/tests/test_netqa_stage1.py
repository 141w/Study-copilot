"""Stage 1 契约测试：语料版本隔离 + 动态概念索引 + ORM 新字段。

覆盖三件新落地的东西：

1. `normalize_corpus_versions` / `_version_clause` 的归一化与 SQL 生成
   （重点盯死：基线层是两个真实版本值 netqa_v3 + netqa_exam_v1，不是 "v1"）；
2. 动态概念索引：file 默认路径与旧实现等价、db 路径只认 active、
   缓存可失效、DB 为空时回退 file；
3. ORM 新字段（concepts.status / relations.llm_* / reviewed_*）在
   SQLite create_all 下可用——这是迁移与 ORM 不漂移的回归防线。
"""

from __future__ import annotations

from sqlalchemy import select

from app.experimental.netqa.concept_index import (
    concept_index_stats,
    get_cached_concept_index,
    get_concept_index_for_session,
    invalidate_concept_index,
    load_active_concepts,
    refresh_concept_index_from_db,
)
from app.experimental.netqa.models import ExpNetqaConcept, ExpNetqaRelation
from app.experimental.netqa.ontology import load_seed_concepts
from app.experimental.netqa.retrieval import (
    V1_CORPUS_VERSIONS,
    V2_CORPUS_VERSION,
    _version_clause,
    normalize_corpus_versions,
)

# ── 1. 语料版本归一化 ────────────────────────────────────────────────


def test_v1_corpus_versions_are_the_real_db_values():
    """基线层必须是实测值，不能是字面量 "v1"。

    数据库里 20 篇文档由 netqa_ingest.py --version 写入：
    课件 netqa_v3、真题 netqa_exam_v1。写成 "v1" 会让 M0-M5 复跑 0 命中。
    """
    assert V1_CORPUS_VERSIONS == ("netqa_v3", "netqa_exam_v1")
    assert "v1" not in V1_CORPUS_VERSIONS
    assert V2_CORPUS_VERSION == "netqa_v2"


def test_normalize_corpus_versions_accepts_csv_and_list():
    assert normalize_corpus_versions("netqa_v3,netqa_exam_v1") == [
        "netqa_v3",
        "netqa_exam_v1",
    ]
    assert normalize_corpus_versions(["netqa_v2"]) == ["netqa_v2"]
    assert normalize_corpus_versions(("netqa_v3",)) == ["netqa_v3"]


def test_normalize_corpus_versions_treats_empty_and_all_as_unfiltered():
    """空串 / all / None 一律归一化为 None——保持旧行为，回归安全。"""
    assert normalize_corpus_versions(None) is None
    assert normalize_corpus_versions("") is None
    assert normalize_corpus_versions("   ") is None
    assert normalize_corpus_versions("all") is None
    assert normalize_corpus_versions("ALL") is None
    assert normalize_corpus_versions([]) is None
    assert normalize_corpus_versions("a, ,b") == ["a", "b"]


def test_version_clause_uses_any_array_not_in():
    """必须用 = ANY(数组)：asyncpg 对 IN 展开支持不一，ANY 稳定。"""
    clause, params = _version_clause(["netqa_v3", "netqa_exam_v1"])
    assert "ANY(:corpus_versions)" in clause
    assert "IN (" not in clause
    assert params == {"corpus_versions": ["netqa_v3", "netqa_exam_v1"]}


def test_version_clause_empty_means_no_filter():
    clause, params = _version_clause(None)
    assert clause == ""
    assert params == {}


# ── 2. 动态概念索引 ──────────────────────────────────────────────────


def test_file_index_matches_legacy_static_behaviour():
    """file 来源必须与旧 @lru_cache 静态实现等价（v1 基准确定性复现）。"""
    invalidate_concept_index()
    idx = get_cached_concept_index("file")
    legacy = load_seed_concepts()
    assert len(idx.concepts) == len(legacy)
    sample = legacy[0]
    assert idx.concepts[sample.id].name == sample.name


def test_file_index_is_cached():
    invalidate_concept_index("file")
    a = get_cached_concept_index("file")
    b = get_cached_concept_index("file")
    assert a is b
    assert concept_index_stats("file")["cached"] is True


def test_invalidate_forces_rebuild():
    invalidate_concept_index("file")
    a = get_cached_concept_index("file")
    invalidate_concept_index("file")
    b = get_cached_concept_index("file")
    assert a is not b


def test_invalidate_all_clears_every_source():
    get_cached_concept_index("file")
    get_cached_concept_index("db")
    invalidate_concept_index()
    assert concept_index_stats("file")["cached"] is False
    assert concept_index_stats("db")["cached"] is False


async def test_db_index_only_loads_active_concepts(db_session):
    """db 来源只认 active：pending / rejected 不得进入检索路径。"""
    db_session.add_all(
        [
            ExpNetqaConcept(id="C_ACTIVE", name="活跃概念", concept_type="CONCEPT"),
            ExpNetqaConcept(
                id="C_PENDING", name="待审概念", concept_type="CONCEPT", status="pending"
            ),
            ExpNetqaConcept(
                id="C_REJECTED", name="驳回概念", concept_type="CONCEPT", status="rejected"
            ),
        ]
    )
    await db_session.commit()

    concepts = await load_active_concepts(db_session)
    ids = {c.id for c in concepts}
    assert "C_ACTIVE" in ids
    assert "C_PENDING" not in ids
    assert "C_REJECTED" not in ids


async def test_db_index_falls_back_to_file_when_db_empty(db_session):
    """库里没有 active 概念时回退 file 索引，不让检索路径挂掉。"""
    invalidate_concept_index("db")
    idx = await refresh_concept_index_from_db(db_session)
    fallback = get_cached_concept_index("file")
    assert idx is fallback


async def test_get_concept_index_for_session_db_caches(db_session):
    invalidate_concept_index("db")
    db_session.add(
        ExpNetqaConcept(id="C_ONLY", name="唯一概念", concept_type="CONCEPT")
    )
    await db_session.commit()

    idx = await get_concept_index_for_session(db_session, "db")
    assert "C_ONLY" in idx.concepts
    # 第二次走缓存，不再查库
    idx2 = await get_concept_index_for_session(db_session, "db")
    assert idx2 is idx
    invalidate_concept_index("db")


# ── 3. ORM 新字段 ────────────────────────────────────────────────────


async def test_concept_status_defaults_to_active(db_session):
    db_session.add(ExpNetqaConcept(id="C_DEF", name="默认状态", concept_type="CONCEPT"))
    await db_session.commit()
    row = (
        await db_session.execute(select(ExpNetqaConcept).where(ExpNetqaConcept.id == "C_DEF"))
    ).scalar_one()
    assert row.status == "active"


async def test_relation_review_fields_default_null(db_session):
    """审核溯源字段默认全空——不影响既有 582 条关系。"""
    db_session.add(
        ExpNetqaRelation(
            id="R_REVIEW",
            source_id="C_A",
            target_id="C_B",
            relation_type="PrerequisiteOf",
        )
    )
    await db_session.commit()
    row = (
        await db_session.execute(
            select(ExpNetqaRelation).where(ExpNetqaRelation.id == "R_REVIEW")
        )
    ).scalar_one()
    assert row.llm_verdict is None
    assert row.llm_reason is None
    assert row.evidence_quote is None
    assert row.reviewed_by is None
    assert row.reviewed_at is None


async def test_relation_review_fields_roundtrip(db_session):
    db_session.add(
        ExpNetqaRelation(
            id="R_RT",
            source_id="C_A",
            target_id="C_B",
            relation_type="PrerequisiteOf",
        )
    )
    await db_session.commit()
    row = (
        await db_session.execute(
            select(ExpNetqaRelation).where(ExpNetqaRelation.id == "R_RT")
        )
    ).scalar_one()

    row.llm_verdict = "confirm"
    row.llm_reason = "原文明确说明三次握手"
    row.evidence_quote = "TCP 协议通过三次握手建立连接"
    row.reviewed_by = "user-123"
    await db_session.commit()
    await db_session.refresh(row)
    assert row.llm_verdict == "confirm"
    assert row.evidence_quote == "TCP 协议通过三次握手建立连接"
    assert row.reviewed_by == "user-123"

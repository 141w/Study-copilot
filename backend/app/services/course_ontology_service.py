"""课程知识图谱产品侧编排（plan: docs/2-ARCHITECTURE/course-knowledge-graph-plan.md §4）。

算法全部复用 app.experimental.netqa.ontology（纯函数、0-LLM）。本模块只负责三件事：
产品数据取数 → 字段映射 → 落库。按 plan §2.2 的三条铁律与实验通道保持边界：

* 不写 exp_netqa_*，只读写本模块自己的四张产品表；
* 不产生、不改动任何评测产物；
* 算法保持纯函数，两侧各自编排，不复制代码。

相对初版方案的四条实现修正（评审 P0）：

1. 取数走 course_service.get_course_documents 的双源逻辑——/courses/generate 只把
   source_doc_ids 写进 course.description，不会回填 documents.course_space_id，
   单源 WHERE course_space_id 会取到 0 个切片；
2. 排除 is_parent 与未就绪切片，与检索路径（pgvector_store 的 is_parent IS NOT TRUE）同口径；
3. 概念集收敛为「至少命中 1 个切片」的词表概念，关系只保留两端都在概念集内的边——
   照搬实验脚本会把 523 概念 + 582 条与课程无关的边灌进非网络课程；
4. 算完再单事务换图（deletes + inserts 同一事务提交），取代初版「先删后算」——
   中途抛错或 1800s 看门狗超时不会清空用户已有图谱。
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
from collections import Counter
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any

from sqlalchemy import delete, func, insert, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import (
    CourseSpace,
    DocumentChunk,
    OntologyBuild,
    OntologyChunkConcept,
    OntologyConcept,
    OntologyRelation,
    User,
)
from app.exceptions import ConflictError, NotFoundError, ValidationError
from app.experimental.netqa.ontology import (
    Concept,
    ConceptIndex,
    adjudicate_relations,
    annotate_chunks,
    break_cycles,
    build_contrast_candidates,
    build_curated_prerequisite_candidates,
    build_implemented_by_candidates,
    build_part_of_candidates,
    build_prerequisite_candidates,
    build_problem_solution_candidates,
    evaluate_cqs,
    load_seed_concepts,
    merge_relations,
    transitive_reduce,
)
from app.ontology.ir.filters import COURSE_CHUNK, sql
from app.ontology.metrics_registry import build_metric_result, get_metric_spec
from app.services import course_service

logger = logging.getLogger(__name__)

# 未终态构建：同一课程同时只允许一条（迁移里的部分唯一索引兜底）。
OPEN_BUILD_STATUSES = ("pending", "running")

# 关系信号可用性（plan §4.3）：产品侧无 408 题库，exam_contrast 恒空；
# ContrastsWith 仍会由 CONTRAST_PAIRS 的 curated_pair 产出（weak）。

ProgressCallback = Callable[[float, str], Awaitable[None]]


@dataclass(slots=True)
class GraphStats:
    """一次构建的可观测产物（同时写 task.result 与 ontology_builds）。"""

    concept_count: int = 0
    relation_count: int = 0
    active_relation_count: int = 0
    chunk_count: int = 0
    annotated_chunk_count: int = 0
    coverage: float = 0.0
    cq_passed: int = 0
    cq_total: int = 0
    doc_set_hash: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "concept_count": self.concept_count,
            "relation_count": self.relation_count,
            "active_relation_count": self.active_relation_count,
            "chunk_count": self.chunk_count,
            "annotated_chunk_count": self.annotated_chunk_count,
            "coverage": round(self.coverage, 4),
            "cq_passed": self.cq_passed,
            "cq_total": self.cq_total,
            "doc_set_hash": self.doc_set_hash,
        }


# ── 词表加载（进程内缓存，只读，可跨线程复用） ────────────────────────────


@lru_cache(maxsize=1)
def _seed() -> tuple[tuple[Concept, ...], ConceptIndex]:
    concepts = tuple(load_seed_concepts())
    return concepts, ConceptIndex.from_concepts(concepts)


def seed_concept_count() -> int:
    """产品侧可用词表规模（页面空态与限制说明用）。"""
    return len(_seed()[0])


# ── 产品切片 → 算法输入（plan §4.2） ──────────────────────────────────────


def _as_text(value: Any) -> str:
    """把 heading_chain（可能是 list）之类的字段收敛成单行文本。"""
    if value is None:
        return ""
    if isinstance(value, list | tuple):
        return " > ".join(str(v).strip() for v in value if str(v).strip())
    return str(value).strip()


def chunk_payload(chunk: DocumentChunk) -> dict[str, Any]:
    """document_chunks 行 → annotate_chunks/build_prerequisite_candidates 的输入。

    字段来源优先级（【待定】项按 plan S0 的抽样结论落定）：

    * unit_title：chunk_metadata 的标题字段 → context_header 最后一段；
    * section_path：chunk_metadata 的 section_path/heading_chain → context_header；
    * unit_ordinal：chunk_index（层序信号 layer_stack 的输入）。

    context_header 是面包屑（如「第 3 章 > 3.2 ...」），_chapter_index 只在含「第 N 章」
    时生效；不带章节号时该信号退化，属 plan §6.2 已声明的限制。
    """
    meta = chunk.chunk_metadata or {}
    header = _as_text(chunk.context_header)
    heading_chain = _as_text(meta.get("heading_chain"))

    unit_title = (
        _as_text(meta.get("unit_title"))
        or _as_text(meta.get("section_title"))
        or (header.split(">")[-1].strip() if header else "")
    )
    section_path = (
        _as_text(meta.get("section_path"))
        or heading_chain
        or header
        or None
    )
    return {
        "id": chunk.id,
        "content": chunk.content or "",
        "unit_title": unit_title,
        "section_path": section_path,
        "unit_ordinal": int(chunk.chunk_index or 0),
    }


async def list_course_chunks(
    db: AsyncSession, user: User, course: CourseSpace
) -> tuple[list[DocumentChunk], int]:
    """课程内可参与建图的切片 + 课程文档数。

    取数口径（评审 P0）：

    1. 文档集合用 course_service.get_course_documents——同时覆盖
       documents.course_space_id 与 course.description.source_doc_ids 两种归属；
    2. 排除父块 is_parent：父块是上下位占位，纳入会让覆盖率与 chunk_count 虚高，
       且检索路径本来就用 is_parent IS NOT TRUE 过滤；
    3. 排除 index_status != ready 的切片（在线编辑重索引中途）。
    """
    docs = await course_service.get_course_documents(db, user, course.id)
    doc_ids = [d.id for d in docs]
    if not doc_ids:
        return [], 0
    rows = await db.execute(
        select(DocumentChunk)
        .where(
            DocumentChunk.document_id.in_(doc_ids),
            sql(
                COURSE_CHUNK,
                is_parent=DocumentChunk.is_parent,
                index_status=DocumentChunk.index_status,
            ),
        )
        .order_by(DocumentChunk.document_id, DocumentChunk.chunk_index)
    )
    return list(rows.scalars().all()), len(doc_ids)


def doc_set_hash(chunks: Sequence[DocumentChunk]) -> str:
    """课程文档集指纹：文档 id + 各自的切片数。

    用于判断「图谱是否已过期」——文档增删或切片数变化都会改变指纹，
    页面据此提示重建（初版方案只写「标记 stale」，但 DDL 里没有可承载的字段）。
    """
    counter = Counter(c.document_id for c in chunks)
    digest = hashlib.sha256()
    for doc_id in sorted(counter):
        digest.update(f"{doc_id}:{counter[doc_id]};".encode())
    return digest.hexdigest()


# ── 纯计算（线程池内执行，不碰 DB） ────────────────────────────────────────


def annotate(chunks: Sequence[dict[str, Any]]) -> tuple[list[dict[str, Any]], set[str]]:
    """0-LLM 概念标注。返回标注行与本课程命中概念集。"""
    _, index = _seed()
    annotations = annotate_chunks(chunks, index)
    return annotations, {a["concept_id"] for a in annotations}


def mine_relations(
    chunks: Sequence[dict[str, Any]], hit_ids: set[str]
) -> list[dict[str, Any]]:
    """多信号关系挖掘 + 图质量护栏。

    与实验脚本的差异只有两处：

    * build_contrast_candidates 传空题库——产品侧没有 408 真题，exam_contrast 不可用，
      但 CONTRAST_PAIRS 的 curated_pair 仍会产出（plan §4.3）；
    * 最后按概念集收敛：两端不在本课程命中概念内的边一律丢弃，否则非网络课程会
      得到 523 概念 + 582 条与课程无关的边。
    """
    _, index = _seed()
    relations: list[dict[str, Any]] = []
    relations += build_contrast_candidates([], index)
    relations += build_problem_solution_candidates()
    relations += build_part_of_candidates()
    relations += build_implemented_by_candidates()
    relations += build_curated_prerequisite_candidates()
    relations += build_prerequisite_candidates(chunks, index)
    relations = merge_relations(relations)

    # 图质量护栏：先破环再传递约简，最后裁决 active/pending
    relations = break_cycles(relations)
    relations = transitive_reduce(relations)
    relations = adjudicate_relations(relations)

    return [
        r
        for r in relations
        if r["source_id"] in hit_ids and r["target_id"] in hit_ids
    ]


def evaluate(hit_ids: Sequence[str], relations: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """20 项 CQ 验证（CQ_CHECKS 是《计算机网络》口径，非网络课程只看缺失不误读成质量差）。"""
    return evaluate_cqs(hit_ids, relations)


# ── 构建生命周期 ──────────────────────────────────────────────────────────


async def get_open_build(db: AsyncSession, course_id: str) -> OntologyBuild | None:
    rows = await db.execute(
        select(OntologyBuild).where(
            OntologyBuild.course_space_id == course_id,
            OntologyBuild.status.in_(OPEN_BUILD_STATUSES),
        )
    )
    return rows.scalars().first()


async def create_build(db: AsyncSession, user: User, course: CourseSpace) -> OntologyBuild:
    """为课程登记一次构建；已有未终态构建则 409（并发闸门第一层）。"""
    existing = await get_open_build(db, course.id)
    if existing is not None:
        raise ConflictError("该课程已有图谱构建任务在进行中，请等待完成后再试")
    build = OntologyBuild(
        course_space_id=course.id,
        user_id=user.id,
        status="pending",
    )
    db.add(build)
    try:
        await db.commit()
    except IntegrityError as exc:  # 部分唯一索引兜底（并发闸门第二层）
        await db.rollback()
        raise ConflictError("该课程已有图谱构建任务在进行中，请等待完成后再试") from exc
    await db.refresh(build)
    return build


async def mark_build_failed(db: AsyncSession, build: OntologyBuild, error: str) -> None:
    """失败兜底：图谱数据保持上一次成功的状态（换图只在成功路径发生）。"""
    build.status = "failed"
    build.error = (error or "")[:2000]
    build.finished_at = datetime.now(UTC).replace(tzinfo=None)
    await db.commit()


async def latest_build(
    db: AsyncSession, course_id: str, *, status: str | None = None
) -> OntologyBuild | None:
    stmt = select(OntologyBuild).where(OntologyBuild.course_space_id == course_id)
    if status is not None:
        stmt = stmt.where(OntologyBuild.status == status)
    stmt = stmt.order_by(OntologyBuild.created_at.desc()).limit(1)
    rows = await db.execute(stmt)
    return rows.scalars().first()


async def build_course_graph(
    db: AsyncSession,
    *,
    user: User,
    course: CourseSpace,
    build: OntologyBuild,
    progress: ProgressCallback | None = None,
) -> dict[str, Any]:
    """建图主流程：取数 → 映射 → 标注 → 关系 → 护栏 → CQ → 单事务换图。"""

    async def report(value: float, message: str) -> None:
        if progress is not None:
            await progress(value, message)

    # 0.05 载入切片（双源 + 父块/未就绪过滤）
    await report(0.05, "载入课程切片")
    chunks, doc_count = await list_course_chunks(db, user, course)
    if doc_count == 0:
        raise ValidationError("该课程还没有关联任何文档，请先关联文档再构建图谱")

    build.status = "running"
    build.started_at = datetime.now(UTC).replace(tzinfo=None)
    build.chunk_count = len(chunks)
    build.doc_set_hash = doc_set_hash(chunks)
    await db.commit()

    payloads = [chunk_payload(c) for c in chunks]

    # 0.30 概念标注
    await report(0.30, "概念标注")
    annotations, hit_ids = await asyncio.to_thread(annotate, payloads)

    # 0.60 关系挖掘
    await report(0.60, "关系挖掘")
    relations = await asyncio.to_thread(mine_relations, payloads, hit_ids)

    # 0.80 图质量护栏已在 mine_relations 内完成；此处只做 CQ 验证
    await report(0.80, "CQ 验证")
    hit_ids_sorted = sorted(hit_ids)
    cq_report = await asyncio.to_thread(evaluate, hit_ids_sorted, relations)

    # 0.90 单事务换图
    await report(0.90, "写入图谱")
    stats = await _swap_graph(
        db,
        user=user,
        course=course,
        build=build,
        annotations=annotations,
        relations=relations,
        cq_report=cq_report,
        hit_ids=hit_ids,
        chunk_total=len(chunks),
    )
    await report(1.0, "完成")
    return stats


async def _swap_graph(
    db: AsyncSession,
    *,
    user: User,
    course: CourseSpace,
    build: OntologyBuild,
    annotations: Sequence[dict[str, Any]],
    relations: Sequence[dict[str, Any]],
    cq_report: Sequence[dict[str, Any]],
    hit_ids: set[str],
    chunk_total: int,
) -> dict[str, Any]:
    """单事务换图：DELETE 旧行 + INSERT 新行在同一事务里提交。

    初版方案是「任务开始先 DELETE 三张表」，一旦中途抛错或看门狗超时，
    用户已经建好的图谱就被清空了。这里把 DELETE 挪到计算完成之后，
    并在同一个事务里完成删旧 + 写新：失败即回滚，线上仍是上一版图谱。
    """
    concepts_by_id = {c.id: c for c in _seed()[0]}
    chunk_counts = Counter(a["concept_id"] for a in annotations)

    await db.execute(
        delete(OntologyChunkConcept).where(
            OntologyChunkConcept.course_space_id == course.id
        )
    )
    await db.execute(
        delete(OntologyRelation).where(OntologyRelation.course_space_id == course.id)
    )
    await db.execute(
        delete(OntologyConcept).where(OntologyConcept.course_space_id == course.id)
    )

    if annotations:
        await db.execute(
            insert(OntologyChunkConcept),
            [
                {
                    "course_space_id": course.id,
                    "chunk_id": a["chunk_id"],
                    "lexicon_id": a["concept_id"],
                    "build_id": build.id,
                    "occurrences": int(a["occurrences"]),
                    "weight": float(a["weight"]),
                }
                for a in annotations
            ],
        )

    concept_rows = [
        {
            "course_space_id": course.id,
            "lexicon_id": cid,
            "user_id": user.id,
            "build_id": build.id,
            "name": concepts_by_id[cid].name,
            "concept_type": concepts_by_id[cid].type,
            "aliases": list(concepts_by_id[cid].aliases),
            "description": None,
            "chunk_count": chunk_counts.get(cid, 0),
        }
        for cid in sorted(hit_ids)
        if cid in concepts_by_id
    ]
    if concept_rows:
        await db.execute(insert(OntologyConcept), concept_rows)

    relation_rows = [
        {
            "course_space_id": course.id,
            "source_id": r["source_id"],
            "target_id": r["target_id"],
            "relation_type": r["relation_type"],
            "strength": r.get("strength", "weak"),
            "status": r.get("status", "pending"),
            "user_id": user.id,
            "build_id": build.id,
            "confidence": float(r.get("confidence", 0.0)),
            "signal": str(r.get("signal", ""))[:96],
            "evidence_chunk_ids": list(r.get("evidence_chunk_ids") or []),
        }
        for r in relations
    ]
    if relation_rows:
        await db.execute(insert(OntologyRelation), relation_rows)

    from app.ontology.invalidation import rebuild_inferred_relations

    inferred_stats = await rebuild_inferred_relations(
        db,
        domain="product_course",
        scope_id=course.id,
        source_build_id=build.id,
        relations=relations,
    )

    annotated_chunks = len({a["chunk_id"] for a in annotations})
    active_count = sum(1 for r in relations if r.get("status") == "active")
    cq_passed = sum(1 for cq in cq_report if cq.get("status") == "pass")

    stats = GraphStats(
        concept_count=len(concept_rows),
        relation_count=len(relation_rows),
        active_relation_count=active_count,
        chunk_count=chunk_total,
        annotated_chunk_count=annotated_chunks,
        coverage=(annotated_chunks / chunk_total) if chunk_total else 0.0,
        cq_passed=cq_passed,
        cq_total=len(cq_report),
        doc_set_hash=build.doc_set_hash,
    )

    build.status = "succeeded"
    build.error = None
    build.finished_at = datetime.now(UTC).replace(tzinfo=None)
    build.concept_count = stats.concept_count
    build.relation_count = stats.relation_count
    build.active_relation_count = stats.active_relation_count
    build.annotated_chunk_count = stats.annotated_chunk_count
    build.coverage = stats.coverage
    build.cq_passed = stats.cq_passed
    build.cq_total = stats.cq_total
    build.cq_report = list(cq_report)

    # DELETE + INSERT + 构建状态一次性提交：要么整版生效，要么整版回滚
    await db.commit()
    logger.info(
        "Course ontology built: course=%s concepts=%d relations=%d active=%d coverage=%.2f%%",
        course.id,
        stats.concept_count,
        stats.relation_count,
        stats.active_relation_count,
        stats.coverage * 100,
    )
    return {
        **stats.as_dict(),
        "cq_report": list(cq_report),
        "inferred_relations": inferred_stats,
    }


# ── 读取侧（S3 的 API 会直接复用） ─────────────────────────────────────────


async def graph_overview(db: AsyncSession, user: User, course: CourseSpace) -> dict[str, Any]:
    """图谱总览：构建状态 + 指标 + 是否过期。未构建时返回 built=False（不抛 404）。"""
    build = await latest_build(db, course.id, status="succeeded")
    # 最近一次构建（任意状态）：把失败原因带回页面，而不是只留一个空图谱
    latest = build or await latest_build(db, course.id)
    chunks, doc_count = await list_course_chunks(db, user, course)
    if build is None:
        open_build = await get_open_build(db, course.id)
        return {
            "built": False,
            "stale": False,
            "doc_count": doc_count,
            "chunk_count": len(chunks),
            "build_id": None,
            "status": open_build.status if open_build else None,
            "built_at": None,
            "concept_count": 0,
            "relation_count": 0,
            "active_relation_count": 0,
            "annotated_chunk_count": 0,
            "coverage": 0.0,
            "cq_passed": 0,
            "cq_total": 0,
            "cq_report": [],
            "seed_concept_count": seed_concept_count(),
            "last_status": latest.status if latest else None,
            "last_error": latest.error if latest else None,
            "metric_results": [],
        }
    # 重建进行中时，status 必须报未终态构建的状态，否则前端会在触发重建后
    # 立刻从轮询里退出（看到上一版 succeeded 就以为构建完了）。
    open_build = await get_open_build(db, course.id)
    data_as_of = build.finished_at or build.created_at
    visibility_scope = (
        f"public_course:{course.id}"
        if course.is_public_course
        else f"private_user:{course.user_id}"
    )
    coverage_result = build_metric_result(
        get_metric_spec("course_ontology_coverage"),
        grain=(course.id, build.id),
        value=build.coverage,
        data_as_of=data_as_of,
        visibility_scope=visibility_scope,
    )
    cq_pass_rate = build.cq_passed / build.cq_total if build.cq_total else 0.0
    cq_result = build_metric_result(
        get_metric_spec("ontology_cq_pass_rate"),
        grain=(course.id, build.id),
        value=cq_pass_rate,
        data_as_of=data_as_of,
        visibility_scope=visibility_scope,
    )
    return {
        "built": True,
        "stale": doc_set_hash(chunks) != build.doc_set_hash,
        "doc_count": doc_count,
        "chunk_count": len(chunks),
        "build_id": build.id,
        "status": open_build.status if open_build else build.status,
        "built_at": build.finished_at.isoformat() if build.finished_at else None,
        "concept_count": build.concept_count,
        "relation_count": build.relation_count,
        "active_relation_count": build.active_relation_count,
        "annotated_chunk_count": build.annotated_chunk_count,
        "coverage": round(build.coverage, 4),
        "cq_passed": build.cq_passed,
        "cq_total": build.cq_total,
        "cq_report": build.cq_report or [],
        "seed_concept_count": seed_concept_count(),
        "last_status": latest.status if latest else None,
        "last_error": latest.error if latest else None,
        "metric_results": [coverage_result.as_dict(), cq_result.as_dict()],
    }


async def require_course(db: AsyncSession, user: User, course_id: str) -> CourseSpace:
    """课程归属校验（越权一律 404，不泄漏存在性）。"""
    return await course_service.get_course_space(db, user, course_id)



#: 有方向的关系类型：PrerequisiteOf 的 source 是 target 的先修。
#: 与实验通道 app/experimental/netqa/router.py 的 _assign_roles 同义，产品侧按产品表复刻。
DIRECTED_RELATIONS = frozenset({"PrerequisiteOf"})
ROLE_SEED = "seed"
ROLE_PREREQ = "prerequisite"
ROLE_SUCCESSOR = "successor"
ROLE_NEIGHBOR = "neighbor"

#: 截断优先级：先修链 > 后继 > 邻接（数值越小越先保留）。
#: 否则 1 跳邻接会挤掉 2 跳先修——而先修链才是教学上要展示的东西。
ROLE_PRIORITY: dict[str, int] = {
    ROLE_SEED: 0,
    ROLE_PREREQ: 1,
    ROLE_SUCCESSOR: 2,
    ROLE_NEIGHBOR: 3,
}


def _assign_roles(
    seeds: set[str], depth: dict[str, int], edges: Sequence[dict[str, Any]]
) -> dict[str, str]:
    """按 PrerequisiteOf 方向给非种子节点定角色，供前端分层布局。"""
    roles: dict[str, str] = {cid: ROLE_SEED for cid in seeds}
    # 按跳数由近及远传播，保证 2 跳节点能继承 1 跳节点的角色
    for cid in sorted(depth, key=lambda c: (depth[c], c)):
        if cid in roles:
            continue
        role = ROLE_NEIGHBOR
        for e in edges:
            if e["relation_type"] not in DIRECTED_RELATIONS:
                continue
            if e["source_id"] == cid and roles.get(e["target_id"]) in (ROLE_SEED, ROLE_PREREQ):
                role = ROLE_PREREQ
                break
            if e["target_id"] == cid and roles.get(e["source_id"]) in (ROLE_SEED, ROLE_SUCCESSOR):
                role = ROLE_SUCCESSOR
                break
        roles[cid] = role
    return roles


async def list_concepts(
    db: AsyncSession,
    course_id: str,
    *,
    query: str | None = None,
    concept_type: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[OntologyConcept], int]:
    """概念列表：按命中切片数倒序，支持类型过滤与名称/词表 id 搜索。"""
    stmt = select(OntologyConcept).where(OntologyConcept.course_space_id == course_id)
    if concept_type:
        stmt = stmt.where(OntologyConcept.concept_type == concept_type)
    if query and query.strip():
        like = f"%{query.strip()}%"
        stmt = stmt.where(
            or_(OntologyConcept.name.like(like), OntologyConcept.lexicon_id.like(like))
        )
    total = (
        await db.execute(select(func.count()).select_from(stmt.subquery()))
    ).scalar_one()
    rows = await db.execute(
        stmt.order_by(
            OntologyConcept.chunk_count.desc(), OntologyConcept.name.asc()
        )
        .limit(max(1, min(limit, 200)))
        .offset(max(0, offset))
    )
    return list(rows.scalars().all()), int(total)


async def list_relations(
    db: AsyncSession,
    course_id: str,
    *,
    relation_type: str | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[OntologyRelation], int]:
    """关系列表：按置信度倒序，支持关系类型与 active/pending 过滤。"""
    stmt = select(OntologyRelation).where(
        OntologyRelation.course_space_id == course_id
    )
    if relation_type:
        stmt = stmt.where(OntologyRelation.relation_type == relation_type)
    if status:
        stmt = stmt.where(OntologyRelation.status == status)
    total = (
        await db.execute(select(func.count()).select_from(stmt.subquery()))
    ).scalar_one()
    rows = await db.execute(
        stmt.order_by(
            OntologyRelation.confidence.desc(), OntologyRelation.source_id.asc()
        )
        .limit(max(1, min(limit, 200)))
        .offset(max(0, offset))
    )
    return list(rows.scalars().all()), int(total)


async def subgraph(
    db: AsyncSession,
    course_id: str,
    *,
    concepts: str | None = None,
    query: str | None = None,
    hops: int = 2,
    limit: int = 60,
    include_pending: bool = False,
) -> dict[str, Any]:
    """以种子概念为中心的局部子图（BFS + 角色标注 + 按教学意义的截断）。

    只做局部邻域而非全图：582 条边全画会退化成毛球，反而比徽章更难读。
    默认只取 active 边，与后续检索期实际使用的边一致（v1 暂不接检索）。
    """
    seed_ids = [c.strip() for c in (concepts or "").split(",") if c.strip()]
    if not seed_ids and query and query.strip():
        like = f"%{query.strip()}%"
        rows = await db.execute(
            select(OntologyConcept.lexicon_id)
            .where(
                OntologyConcept.course_space_id == course_id,
                or_(
                    OntologyConcept.name.like(like),
                    OntologyConcept.lexicon_id.like(like),
                ),
            )
            .order_by(OntologyConcept.chunk_count.desc())
            .limit(5)
        )
        seed_ids = [r[0] for r in rows.all()]
    if not seed_ids:
        raise ValidationError("需要 concepts 或能链接到本课程概念的 query")

    statuses = ["active", "pending"] if include_pending else ["active"]
    depth: dict[str, int] = {cid: 0 for cid in seed_ids}
    edges_by_key: dict[tuple[str, str, str], dict[str, Any]] = {}
    frontier = list(seed_ids)
    for hop in range(1, hops + 1):
        rel_rows = await db.execute(
            select(OntologyRelation).where(
                OntologyRelation.course_space_id == course_id,
                OntologyRelation.status.in_(statuses),
                or_(
                    OntologyRelation.source_id.in_(frontier),
                    OntologyRelation.target_id.in_(frontier),
                ),
            )
        )
        next_frontier: list[str] = []
        for rel in rel_rows.scalars().all():
            edges_by_key.setdefault(
                (rel.source_id, rel.target_id, rel.relation_type),
                {
                    "source_id": rel.source_id,
                    "target_id": rel.target_id,
                    "relation_type": rel.relation_type,
                    "confidence": rel.confidence,
                    "status": rel.status,
                    "strength": rel.strength,
                },
            )
            for neighbor in (rel.source_id, rel.target_id):
                if neighbor not in depth:
                    depth[neighbor] = hop
                    next_frontier.append(neighbor)
        if not next_frontier:
            break
        frontier = next_frontier

    all_edges = list(edges_by_key.values())
    all_roles = _assign_roles(set(seed_ids) & set(depth), depth, all_edges)
    ordered = sorted(
        depth,
        key=lambda c: (ROLE_PRIORITY.get(all_roles.get(c, ROLE_NEIGHBOR), 9), depth[c], c),
    )
    kept = ordered[:limit]
    kept_set = set(kept)
    truncated = len(ordered) > len(kept)

    meta_rows = await db.execute(
        select(
            OntologyConcept.lexicon_id,
            OntologyConcept.name,
            OntologyConcept.concept_type,
            OntologyConcept.chunk_count,
        ).where(
            OntologyConcept.course_space_id == course_id,
            OntologyConcept.lexicon_id.in_(kept),
        )
    )
    meta = {r.lexicon_id: r for r in meta_rows.all()}

    edges = [
        e
        for e in all_edges
        if e["source_id"] in kept_set and e["target_id"] in kept_set
    ]
    roles = _assign_roles(set(seed_ids) & kept_set, depth, edges)

    nodes = [
        {
            "id": cid,
            "name": getattr(meta.get(cid), "name", None) or cid,
            "type": getattr(meta.get(cid), "concept_type", None) or "CONCEPT",
            "section_path": None,
            "chunk_count": getattr(meta.get(cid), "chunk_count", 0) or 0,
            "hop": depth[cid],
            "role": roles.get(cid, ROLE_NEIGHBOR),
        }
        for cid in kept
    ]
    return {
        "seeds": [c for c in seed_ids if c in kept_set],
        "nodes": nodes,
        "edges": [
            {
                "source": e["source_id"],
                "target": e["target_id"],
                "type": e["relation_type"],
                "confidence": float(e["confidence"] or 0),
                "status": e["status"],
                "strength": e["strength"],
            }
            for e in edges
        ],
        "hops": hops,
        "truncated": truncated,
        "total_nodes": len(ordered),
    }

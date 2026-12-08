"""课程知识图谱 API（plan: docs/2-ARCHITECTURE/course-knowledge-graph-plan.md §4.4）。

五个端点全部挂在 /api/courses/{course_id}/ontology 下，先统一校验课程归属
（越权一律 404，不泄漏课程是否存在）。

设计取舍：

* 未构建时 GET 总览返回 200 + built=false，而不是 404——前端全局 axios 拦截器
  会对任何错误弹 toast，404 会让用户一进空图谱页就先挨一个红条；
* 触发构建的重复点击不返回错误而是重建；若已有未终态构建则 409（并发闸门）；
* worker 未启动（如单测环境）时任务行已落库为 pending，只记 warning 不报错——
  轮询型 worker 起来后会自动认领。
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import get_current_user
from app.config import settings
from app.core.task_worker import enqueue
from app.db import CourseSpace, User, get_db
from app.experimental.netqa import actions as netqa_actions
from app.services import course_ontology_service, task_service

logger = logging.getLogger(__name__)

router = APIRouter(tags=["课程知识图谱"])

TASK_TYPE = "course_ontology_build"


# ── Schemas ───────────────────────────────────────────────────────────────


class BuildTriggerResponse(BaseModel):
    task_id: str
    build_id: str
    status: str


class OverviewResponse(BaseModel):
    built: bool
    stale: bool = False
    doc_count: int = 0
    chunk_count: int = 0
    build_id: str | None = None
    status: str | None = None
    built_at: str | None = None
    concept_count: int = 0
    relation_count: int = 0
    active_relation_count: int = 0
    annotated_chunk_count: int = 0
    coverage: float = 0.0
    cq_passed: int = 0
    cq_total: int = 0
    cq_report: list[dict] = []
    seed_concept_count: int = 0
    # 最近一次构建（任意状态）的状态与错误：失败时页面要能显示原因
    last_status: str | None = None
    last_error: str | None = None
    metric_results: list[dict] = []


class ConceptItem(BaseModel):
    lexicon_id: str
    name: str
    concept_type: str
    aliases: list[str] = []
    chunk_count: int = 0


class ConceptListResponse(BaseModel):
    items: list[ConceptItem]
    total: int
    limit: int
    offset: int


class RelationItem(BaseModel):
    source_id: str
    target_id: str
    relation_type: str
    strength: str
    status: str
    confidence: float
    signal: str
    evidence_chunk_ids: list[str] = []


class RelationListResponse(BaseModel):
    items: list[RelationItem]
    total: int
    limit: int
    offset: int


class RelationReviewRequest(BaseModel):
    source_id: str = Field(..., min_length=1, max_length=64)
    target_id: str = Field(..., min_length=1, max_length=64)
    relation_type: str = Field(..., min_length=1, max_length=32)
    action: str = Field(..., pattern="^(approve|reject|defer)$")
    note: str | None = Field(None, max_length=2000)


class SubgraphNodeItem(BaseModel):
    id: str
    name: str
    type: str
    section_path: str | None = None
    chunk_count: int = 0
    hop: int = 0
    role: str = "neighbor"


class SubgraphEdgeItem(BaseModel):
    source: str
    target: str
    type: str
    confidence: float = 0.0
    status: str = "active"
    strength: str = "weak"


class SubgraphResponse(BaseModel):
    seeds: list[str]
    nodes: list[SubgraphNodeItem]
    edges: list[SubgraphEdgeItem]
    hops: int
    truncated: bool = False
    total_nodes: int = 0


# ── Endpoints ─────────────────────────────────────────────────────────────


@router.post(
    "/courses/{course_id}/ontology/build",
    response_model=BuildTriggerResponse,
    status_code=202,
)
async def trigger_ontology_build(
    course_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """触发（或重建）课程图谱。重复点击 = 重建；已有未终态构建则 409。"""
    course = await course_ontology_service.require_course(db, current_user, course_id)
    build = await course_ontology_service.create_build(db, current_user, course)
    payload = {"course_space_id": course.id, "build_id": build.id}
    try:
        task = await task_service.create_task(db, current_user.id, TASK_TYPE, payload)
        try:
            await enqueue(task.id, current_user.id, TASK_TYPE, payload)
        except RuntimeError:
            logger.warning("worker 未启动，课程图谱任务 %s 保持 pending", task.id)
    except Exception:
        await course_ontology_service.mark_build_failed(db, build, "创建建图任务失败")
        raise
    return BuildTriggerResponse(task_id=task.id, build_id=build.id, status=build.status)


@router.get("/courses/{course_id}/ontology", response_model=OverviewResponse)
async def get_ontology_overview(
    course_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """图谱总览：指标 + CQ 汇总 + 是否过期。未构建时 built=false（不 404）。"""
    course = await course_ontology_service.require_course(db, current_user, course_id)
    return await course_ontology_service.graph_overview(db, current_user, course)


@router.get("/courses/{course_id}/ontology/concepts", response_model=ConceptListResponse)
async def list_ontology_concepts(
    course_id: str,
    query: str | None = Query(None, max_length=64, description="按名称或词表 id 模糊匹配"),
    concept_type: str | None = Query(None, max_length=32, description="CONCEPT/ALGORITHM/..."),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    course = await course_ontology_service.require_course(db, current_user, course_id)
    rows, total = await course_ontology_service.list_concepts(
        db,
        course.id,
        query=query,
        concept_type=concept_type,
        limit=limit,
        offset=offset,
    )
    return ConceptListResponse(
        items=[
            ConceptItem(
                lexicon_id=r.lexicon_id,
                name=r.name,
                concept_type=r.concept_type,
                aliases=list(r.aliases or []),
                chunk_count=r.chunk_count,
            )
            for r in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/courses/{course_id}/ontology/relations", response_model=RelationListResponse)
async def list_ontology_relations(
    course_id: str,
    relation_type: str | None = Query(None, max_length=32),
    status: str | None = Query(None, pattern="^(active|pending)$"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    course = await course_ontology_service.require_course(db, current_user, course_id)
    rows, total = await course_ontology_service.list_relations(
        db,
        course.id,
        relation_type=relation_type,
        status=status,
        limit=limit,
        offset=offset,
    )
    return RelationListResponse(
        items=[
            RelationItem(
                source_id=r.source_id,
                target_id=r.target_id,
                relation_type=r.relation_type,
                strength=r.strength,
                status=r.status,
                confidence=r.confidence,
                signal=r.signal,
                evidence_chunk_ids=list(r.evidence_chunk_ids or []),
            )
            for r in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.patch("/courses/{course_id}/ontology/relations/review")
async def review_ontology_relation(
    course_id: str,
    body: RelationReviewRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """审核课程关系；开关开启时由对象级策略决定 owner/teacher 权限。"""
    if not settings.ontology_object_policy_enabled:
        course = await db.get(CourseSpace, course_id)
        if course is None:
            raise HTTPException(status_code=404, detail="课程不存在")
        if course.is_public_course:
            if current_user.role != "teacher":
                raise HTTPException(status_code=403, detail="公开课程关系仅教师可审核")
        else:
            await course_ontology_service.require_course(db, current_user, course_id)
    try:
        result = await netqa_actions.review_relation_action(
            db,
            actor=current_user,
            action=body.action,
            note=body.note,
            course_id=course_id,
            source_id=body.source_id,
            target_id=body.target_id,
            relation_type=body.relation_type,
        )
    except netqa_actions.ActionError as exc:
        raise HTTPException(
            status_code=403 if exc.reason == "policy_denied" else 422,
            detail=exc.message,
        ) from exc
    if not result.get("ok"):
        raise HTTPException(status_code=404, detail="关系不存在")
    return result


@router.get("/courses/{course_id}/ontology/subgraph", response_model=SubgraphResponse)
async def get_ontology_subgraph(
    course_id: str,
    concepts: str | None = Query(None, max_length=1024, description="逗号分隔的词表概念 id"),
    query: str | None = Query(None, max_length=64, description="概念名；未给 concepts 时用它链接种子"),
    hops: int = Query(2, ge=1, le=3),
    limit: int = Query(60, ge=5, le=200),
    include_pending: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """局部子图：BFS + 角色标注 + 按先修优先级的截断。"""
    course = await course_ontology_service.require_course(db, current_user, course_id)
    return await course_ontology_service.subgraph(
        db,
        course.id,
        concepts=concepts,
        query=query,
        hops=hops,
        limit=limit,
        include_pending=include_pending,
    )

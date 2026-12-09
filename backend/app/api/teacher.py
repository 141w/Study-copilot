"""教师端聚合路由（T1–T5；A1 试点改由对象策略权威判定）。

覆盖 18 号计划 §3.2 中教师视角的后端衔接：
  * /students                     学生名单 / 启禁用 / 单生画像（T2）
  * /analytics/question-concepts  全班提问知识点热力图（T3）
  * /analytics/wrong-questions    班级高频错题榜（T3）
  * /analytics/weak-alerts        错误率×提问频次双维薄弱点预警（T3）
  * /tbox-extensions              T-Box 受控扩展 提议/审批/列表（T1·A3）
  * /concepts/{id}                概念治理（A2）
  * /actions                      统一审计时间线（A1–A6）+ 发布本体（A4）
  * /quizzes/assign, /quizzes/stats  班级发布测验与统计（T5）
  * /courses/{id}/ontology-engine 查询课程绑定的本体引擎（课程桥接）
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import get_current_user, require_teacher
from app.config import settings
from app.db import User, get_db
from app.db.database import CourseSpace
from app.experimental.netqa import actions as netqa_actions
from app.experimental.netqa import ingest_service, tbox_service
from app.services import dual_role_service

router = APIRouter(prefix="/teacher", tags=["教师端"])
teacher_only = APIRouter(dependencies=[Depends(require_teacher)])


# ── Schemas ──────────────────────────────────────────────────────────────


class StudentPatch(BaseModel):
    is_active: bool | None = None
    class_name: str | None = None


class TboxPropose(BaseModel):
    kind: str = Field("class", pattern="^(class|relation)$")
    code_name: str
    display_name: str
    reason: str | None = None
    parent_class: str | None = None
    domain_class: str | None = None
    range_class: str | None = None
    axioms: list[str] | None = None
    auto_approve: bool = False


class TboxReview(BaseModel):
    action: str = Field(..., pattern="^(approve|reject|defer)$")


class RelationReview(BaseModel):
    action: str = Field(..., pattern="^(approve|reject|defer)$")
    note: str | None = Field(None, max_length=2000)


class ConceptCurate(BaseModel):
    concept_type: str | None = None
    aliases: list[str] | None = None
    status: str | None = None


class QuizAssign(BaseModel):
    quiz_ids: list[str]
    assigned_class: str


# ── T2 学生管理 ──────────────────────────────────────────────────────────


@teacher_only.get("/students")
async def list_students(
    class_name: str | None = Query(None),
    search: str | None = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await dual_role_service.list_students(
        db, class_name=class_name, search=search, limit=limit, offset=offset
    )


@teacher_only.patch("/students/{student_id}")
async def patch_student(
    student_id: str, body: StudentPatch, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    res = await dual_role_service.set_student_status(
        db, student_id, is_active=body.is_active, class_name=body.class_name
    )
    if not res.get("ok"):
        raise HTTPException(status_code=404, detail="学生不存在或角色不符")
    return res


@teacher_only.get("/students/{student_id}/profile")
async def student_profile(student_id: str, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    res = await dual_role_service.get_student_profile(db, student_id)
    if not res.get("ok"):
        raise HTTPException(status_code=404, detail="学生不存在或角色不符")
    return res


# ── T3 学情看板 ──────────────────────────────────────────────────────────


@teacher_only.get("/analytics/question-concepts")
async def question_concepts(
    class_name: str | None = Query(None),
    days: int = Query(30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await dual_role_service.question_concepts_analytics(
        db, class_name=class_name, days=days
    )


@teacher_only.get("/analytics/wrong-questions")
async def class_wrong(
    class_name: str | None = Query(None),
    days: int = Query(30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await dual_role_service.class_wrong_questions(
        db, class_name=class_name, days=days
    )


@teacher_only.get("/analytics/weak-alerts")
async def weak_alerts(
    class_name: str | None = Query(None),
    days: int = Query(30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await dual_role_service.weak_alerts(db, class_name=class_name, days=days)


# ── T1 本体治理 · T-Box 扩展（A3）────────────────────────────────────────


@teacher_only.get("/tbox-extensions")
async def list_tbox(
    status: str | None = Query(None, pattern="^(pending|approved|rejected)$"),
    kind: str | None = Query(None, pattern="^(class|relation)$"),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await tbox_service.list_extensions(db, status=status, kind=kind)


@teacher_only.post("/tbox-extensions/impact-preview")
async def preview_tbox_impact(
    body: TboxPropose,
    current_user: User = Depends(require_teacher),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await tbox_service.preview_impact(
        db,
        kind=body.kind,
        code_name=body.code_name,
        parent_class=body.parent_class,
        domain_class=body.domain_class,
        range_class=body.range_class,
        axioms=body.axioms,
    )


@teacher_only.post("/tbox-extensions")
async def propose_tbox(
    body: TboxPropose, current_user: User = Depends(require_teacher), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    try:
        return await netqa_actions.propose_and_approve_tbox_action(
            db,
            actor=current_user,
            kind=body.kind,
            code_name=body.code_name,
            display_name=body.display_name,
            reason=body.reason,
            parent_class=body.parent_class,
            domain_class=body.domain_class,
            range_class=body.range_class,
            axioms=body.axioms,
            auto_approve=body.auto_approve,
        )
    except netqa_actions.ActionError as exc:
        raise HTTPException(status_code=422, detail=exc.message) from exc


@teacher_only.patch("/tbox-extensions/{ext_id}/review")
async def review_tbox(
    ext_id: str,
    body: TboxReview,
    current_user: User = Depends(require_teacher),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await tbox_service.review_extension(
        db, ext_id, action=body.action, reviewer_id=current_user.id
    )
    if not res.get("ok"):
        raise HTTPException(status_code=404, detail="扩展不存在")
    await netqa_actions.write_audit(
        db,
        actor=current_user,
        action_type="ProposeAndApproveTBoxAction",
        target_type="tbox_extension",
        target_id=ext_id,
        payload={"review_action": body.action},
        validation_passed=True,
    )
    return res


# ── T1 关系审核（A1）────────────────────────────────────────────────────


@router.patch("/relations/{relation_id}/review")
async def review_relation(
    relation_id: str,
    body: RelationReview,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if not settings.ontology_object_policy_enabled:
        await require_teacher(current_user)
    try:
        result = await netqa_actions.review_relation_action(
            db,
            actor=current_user,
            relation_id=relation_id,
            action=body.action,
            note=body.note,
        )
    except netqa_actions.ActionError as exc:
        raise HTTPException(
            status_code=403 if exc.reason == "policy_denied" else 422,
            detail=exc.message,
        ) from exc
    if not result.get("ok"):
        raise HTTPException(status_code=404, detail="关系不存在")
    return result


# ── T1 概念治理（A2）────────────────────────────────────────────────────


@teacher_only.patch("/concepts/{concept_id}")
async def curate_concept(
    concept_id: str,
    body: ConceptCurate,
    current_user: User = Depends(require_teacher),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        res = await netqa_actions.curate_concept_action(
            db,
            actor=current_user,
            concept_id=concept_id,
            concept_type=body.concept_type,
            aliases=body.aliases,
            status=body.status,
        )
    except netqa_actions.ActionError as exc:
        raise HTTPException(status_code=422, detail=exc.message) from exc
    if not res.get("ok"):
        raise HTTPException(status_code=404, detail="概念不存在")
    return res


# ── 审计时间线 + 发布本体（A4）──────────────────────────────────────────


@teacher_only.get("/actions")
async def list_actions(
    action_type: str | None = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await netqa_actions.list_action_logs(
        db, action_type=action_type, limit=limit, offset=offset
    )


@teacher_only.post("/ontology/publish")
async def publish_ontology(
    current_user: User = Depends(require_teacher), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    try:
        return await netqa_actions.publish_ontology_action(db, actor=current_user)
    except netqa_actions.ActionError as exc:
        raise HTTPException(status_code=422, detail=exc.message) from exc


# ── T5 测验发布与统计 ───────────────────────────────────────────────────


@teacher_only.post("/quizzes/assign")
async def assign_quizzes(
    body: QuizAssign,
    current_user: User = Depends(require_teacher),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await dual_role_service.assign_quizzes(
        db, quiz_ids=body.quiz_ids, assigned_class=body.assigned_class, teacher_id=current_user.id
    )


@teacher_only.get("/quizzes/stats")
async def quiz_stats(
    class_name: str | None = Query(None), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    return await dual_role_service.quiz_stats(db, class_name=class_name)


# ── 课程桥接：查询某课程绑定的本体引擎 ─────────────────────────────────


@teacher_only.get("/courses/{course_id}/ontology-engine")
async def course_engine(course_id: str, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    course = await db.get(CourseSpace, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="课程不存在")
    return {
        "ok": True,
        "course_id": course.id,
        "name": course.name,
        "owner_id": course.user_id,
        "ontology_engine": getattr(course, "ontology_engine", "standard"),
        "is_public_course": getattr(course, "is_public_course", False),
    }

# ── T4 五源语料上传与增量入库（POST /api/teacher/ingest）────────────────


@teacher_only.get("/ingest/meta")
async def ingest_meta() -> dict[str, Any]:
    """五源上传弹窗的元数据：支持的 source_type / 扩展名。"""
    return {"ok": True, **ingest_service.ingest_supported_meta()}


@teacher_only.post("/ingest")
async def ingest_upload(
    file: UploadFile = File(...),
    source_type: str = Query(..., pattern="^(syllabus|textbook|online|slides)$"),
    corpus_version: str = Query("netqa_v2_ed8"),
    profile: str | None = Query(None, pattern="^ed8$", description="ed8=第8版页过滤+QA隔离+版本升级"),
    page_offset: int = Query(0, ge=-50, le=50, description="书页 = PDF物理页 - page_offset（profile=ed8 用）"),
    qa_isolation: bool = Query(False, description="释疑/习题：题干入 content、解答隔离入 answer"),
    current_user: User = Depends(require_teacher),
) -> dict[str, Any]:
    """教师在五源库 Tab 上传资料并触发增量解析入库。

    采用与 scripts/netqa_ingest.py 完全一致的解析→切块→embedding→落库管线，
    幂等（同内容 doc_id 稳定，重复上传会覆盖）。解析 + 向量化属 CPU 密集，
    单文件同步执行、通常数秒内返回；超大文件建议走 CLI 批处理。
    profile=ed8 时按 ed8_ingest_config 跳过前置页/附录A答案/附录B/尾页，并自动升级语料版本。
    """
    content = await file.read()
    try:
        res = await ingest_service.ingest_upload(
            filename=file.filename or "upload.bin",
            content=content,
            source_type=source_type,
            corpus_version=corpus_version,
            profile=profile,
            page_offset=page_offset,
            qa_isolation=qa_isolation,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - 解析/embedding 失败统一 502
        raise HTTPException(status_code=502, detail=f"入库失败：{exc}") from exc

    # 独立短生命周期 session 写审计，避免复用请求 session 的生命周期纠缠
    from app.db.database import AsyncSessionLocal

    async with AsyncSessionLocal() as audit_db:
        await netqa_actions.write_audit(
            audit_db,
            actor=current_user,
            action_type="IngestCorpusAction",
            target_type="corpus",
            target_id=(res.get("document_ids") or [None])[0],
            payload={
                "filename": res.get("filename"),
                "source_type": source_type,
                "profile": res.get("profile"),
                "qa_isolation": res.get("qa_isolation"),
                "chunks": res.get("chunks"),
            },
            validation_passed=True,
        )
    return res


router.include_router(teacher_only)

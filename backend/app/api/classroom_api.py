"""
Classroom integration — AI 互动课堂 REST 接口。

Routes:
  POST /api/classroom/generate  — 发起课堂生成
  GET  /api/classroom/list      — 列出已生成课堂
  GET  /api/classroom/{job_id}/status — 查询生成任务状态
  POST /api/classroom/webhook   — 课堂引擎回调端点
"""

import json
import logging
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import get_current_user
from app.config import settings
from app.db import AsyncTask, CourseSpace, Document, User, get_db
from app.services import classroom_service

router = APIRouter(tags=["AI 互动课堂"])
logger = logging.getLogger(__name__)


def _classroom_uuid(value: str) -> str:
    try:
        return str(UUID(value))
    except (ValueError, AttributeError, TypeError) as exc:
        raise HTTPException(status_code=422, detail="无效的课堂 ID") from exc


async def _owns_classroom_job(db: AsyncSession, user_id: str, job_id: str) -> bool:
    escaped = job_id.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    courses = await db.execute(
        select(CourseSpace).where(
            CourseSpace.user_id == user_id,
            CourseSpace.description.like(f"%{escaped}%"),
        )
    )
    for course in courses.scalars():
        try:
            metadata = json.loads(course.description or "{}")
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(metadata, dict) and metadata.get("job_id") == job_id:
            return True

    tasks = await db.execute(
        select(AsyncTask).where(
            AsyncTask.user_id == user_id,
            AsyncTask.task_type == "classroom_generate",
            AsyncTask.result.like(f"%{escaped}%"),
        )
    )
    for task in tasks.scalars():
        try:
            metadata = json.loads(task.result or "{}")
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(metadata, dict) and metadata.get("job_id") == job_id:
            return True
    return False


# ══ Schemas ═══════════════════════════════════════════════════════════════════


class ClassroomCreateRequest(BaseModel):
    doc_ids: list[str] = Field(..., max_length=5, description="文档 ID 列表（最多 5 篇）")
    requirement: str = Field(default="", max_length=500, description="课程主题/要求")
    enable_web_search: bool = Field(default=False)
    enable_tts: bool = Field(default=True)
    enable_image_generation: bool = Field(default=False)
    agent_mode: str = Field(default="default", pattern=r"^(default|generate)$")


class ClassroomResponse(BaseModel):
    class_id: str
    job_id: str
    task_id: str | None = None
    status: str
    poll_url: str
    course_id: str | None = None
    url: str | None = None
    message: str


class ClassroomListResponse(BaseModel):
    classrooms: list[dict]
    total: int


class WebhookPayload(BaseModel):
    event: str
    classroom_id: str
    title: str = ""
    description: str = ""
    url: str = ""
    quiz_results: list[dict] = []


# ══ Endpoints ════════════════════════════════════════════════════════════════


@router.post("/classroom/generate", response_model=ClassroomResponse)
@router.post("/classroom", response_model=ClassroomResponse)
async def create_classroom(
    req: ClassroomCreateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """选择文档 + 主题 → 发起 AI 互动课堂生成。"""
    if not settings.classroom_enabled:
        raise HTTPException(status_code=403, detail="AI 互动课堂功能未启用")

    if not req.doc_ids:
        raise HTTPException(status_code=422, detail="至少选择一篇文档")

    try:
        payload = await classroom_service.build_classroom_request(
            db,
            current_user,
            doc_ids=req.doc_ids,
            requirement=req.requirement,
            enable_web_search=req.enable_web_search,
            enable_tts=req.enable_tts,
            enable_image_generation=req.enable_image_generation,
            agent_mode=req.agent_mode,
        )
        result = await classroom_service.submit_classroom_generation(
            payload,
            db=db,
            user=current_user,
        )
    except RuntimeError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except Exception as e:  # noqa: BLE001
        logger.error("Classroom generation failed: %s", e, exc_info=True)
        raise HTTPException(status_code=502, detail=f"课堂生成请求失败: {e}")

    class_id = result.get("id", "") or result.get("jobId", "")
    job_id = result.get("jobId", class_id)
    course_id = result.get("course_id")
    url = result.get("url")

    # 如果非本地已建课，提交即落 pending 占位课（description 嵌 class_id 并关联文档）
    if class_id and not course_id:
        try:
            from app.services.course_service import add_document_to_course, create_course_space

            placeholder = await create_course_space(
                db,
                current_user,
                name=req.requirement.strip()[:60] or "AI 互动课堂（生成中）",
                description=json.dumps(
                    {
                        "classroom_pending": True,
                        "classroom_id": class_id,
                        "job_id": job_id,
                        "requirement": req.requirement.strip(),
                        "event": "classroom_submitted",
                        "source_doc_ids": req.doc_ids,
                    },
                    ensure_ascii=False,
                ),
                color="#409EFF",
            )
            # 关联参考文档至课程空间
            for d_id in req.doc_ids:
                try:
                    await add_document_to_course(db, current_user, placeholder.id, d_id)
                except Exception as add_err:
                    logger.warning(
                        "Failed to link doc %s to placeholder %s: %s", d_id, placeholder.id, add_err
                    )

            await db.commit()
            course_id = placeholder.id
            logger.info(
                "Classroom placeholder course: %s -> %s (docs=%d)",
                class_id,
                course_id,
                len(req.doc_ids),
            )
        except Exception as e:  # noqa: BLE001
            logger.warning("Placeholder course creation failed: %s", e)

    # 创建异步后台任务，使之在“后台任务控制台”中实时呈现进度与状态
    task_id = None
    try:
        from app.core import task_worker
        from app.services import task_service

        doc_titles = []
        for d_id in req.doc_ids:
            doc_obj = await db.get(Document, d_id)
            if doc_obj and doc_obj.filename:
                doc_titles.append(doc_obj.filename)

        task_title = req.requirement.strip()[:40] or (doc_titles[0] if doc_titles else "AI 互动课堂")
        task_metadata = {
            "title": task_title,
            "course_id": course_id,
            "job_id": job_id,
            "classroom_id": class_id,
            "document_ids": req.doc_ids,
            "document_names": doc_titles,
            "message": "课堂生成已提交排队",
        }
        task = await task_service.create_task(
            db,
            user_id=current_user.id,
            task_type="classroom_generate",
            metadata=task_metadata,
        )
        task_id = task.id
        try:
            await task_worker.enqueue(task.id, current_user.id, "classroom_generate", task_metadata)
        except RuntimeError:
            pass  # Worker 未在当前进程运行（或测试环境），已落库 pending，由 worker 轮询认领
        logger.info("Classroom async task created: %s", task.id)
    except Exception as task_err:
        logger.warning("Failed to create async task for classroom: %s", task_err)

    return ClassroomResponse(
        class_id=class_id,
        job_id=job_id,
        task_id=task_id,
        status=result.get("status", "queued"),
        poll_url=result.get("pollUrl", ""),
        course_id=course_id,
        url=url,
        message=result.get("message", "课堂生成已排队"),
    )


@router.get("/classroom/{job_id}/status")
async def get_classroom_status(
    job_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """查询 AI 互动课堂生成任务状态并实现双通道自愈。"""
    if not settings.classroom_enabled:
        raise HTTPException(status_code=403, detail="AI 互动课堂功能未启用")

    job_id = _classroom_uuid(job_id)
    if not await _owns_classroom_job(db, current_user.id, job_id):
        raise HTTPException(status_code=404, detail="课堂任务不存在或无权访问")

    try:
        data = await classroom_service.poll_generation_status(job_id)
    except Exception as e:
        logger.warning("Failed to poll classroom job status for %s: %s", job_id, e)
        raise HTTPException(status_code=502, detail=f"查询课堂任务状态失败: {e}")

    # 尝试自动就地同步
    sync_result = None
    try:
        sync_result = await classroom_service.sync_completed_classroom_job(
            db, current_user, job_id, data
        )
    except Exception as sync_err:
        logger.warning("Auto sync completed classroom failed for job %s: %s", job_id, sync_err)

    status_str = data.get("status", "unknown")
    is_done = data.get("done") is True or status_str in ("succeeded", "completed")

    return {
        "job_id": job_id,
        "status": status_str,
        "step": data.get("step", ""),
        "progress": data.get("progress", 100 if is_done else 0),
        "message": data.get("message", ""),
        "scenes_generated": data.get("scenes_generated", 0),
        "total_scenes": data.get("total_scenes", 0),
        "done": is_done,
        "result": data.get("result"),
        "sync_result": sync_result,
    }


@router.get("/classroom/list", response_model=ClassroomListResponse)
@router.get("/classroom/classrooms", response_model=ClassroomListResponse)
async def list_classrooms(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """列出当前用户的所有 AI 互动课堂。"""
    if not settings.classroom_enabled:
        raise HTTPException(status_code=403, detail="AI 互动课堂功能未启用")

    # 兼容 classroom_url 与历史数据
    result = await db.execute(
        select(CourseSpace)
        .where(
            CourseSpace.user_id == current_user.id,
            CourseSpace.description.like("%classroom_id%"),
        )
        .order_by(CourseSpace.created_at.desc())
    )
    courses = result.scalars().all()

    classrooms = []
    for c in courses:
        url = ""
        try:
            desc = json.loads(c.description or "{}")
            url = desc.get("classroom_url", "")
        except (json.JSONDecodeError, TypeError):
            pass

        classrooms.append(
            {
                "course_id": c.id,
                "title": c.name,
                "url": url,
                "created_at": c.created_at.isoformat() if c.created_at else "",
            }
        )

    return ClassroomListResponse(
        classrooms=classrooms,
        total=len(classrooms),
    )


@router.post("/classroom/webhook")
async def classroom_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """课堂引擎回调端点。"""
    body = await request.body()
    signature = request.headers.get("x-classroom-signature")

    if not classroom_service.verify_webhook_signature(body, signature):
        raise HTTPException(status_code=401, detail="签名校验失败")

    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="无效 JSON")

    classroom_id = payload.get("classroom_id")
    if not classroom_id:
        raise HTTPException(status_code=422, detail="缺少 classroom_id")

    escaped = classroom_id.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    matched = await db.execute(
        select(CourseSpace)
        .where(CourseSpace.description.like(f"%{escaped}%"))
        .order_by(CourseSpace.created_at.desc())
        .limit(1)
    )
    course_row = matched.scalar_one_or_none()

    user: User | None = None
    if course_row:
        user_res = await db.execute(select(User).where(User.id == course_row.user_id))
        user = user_res.scalar_one_or_none()

    if not user:
        # Never attach webhook results to an arbitrary first user (multi-tenant IDOR).
        raise HTTPException(status_code=404, detail="未找到该课堂对应的用户归属")

    result = await classroom_service.handle_webhook_callback(
        db, user, payload, matched_course=course_row
    )
    return {"status": "ok", "result": result}


async def _fetch_classroom_payload(
    target_id: str,
    db: AsyncSession,
    user: User,
) -> dict[str, Any]:
    if not settings.classroom_enabled:
        raise HTTPException(status_code=403, detail="AI 互动课堂功能未启用")

    target_id = _classroom_uuid(target_id)
    course = await db.get(CourseSpace, target_id)
    if course is not None and course.user_id != user.id:
        course = None
    if course is None:
        escaped = target_id.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        result = await db.execute(
            select(CourseSpace).where(
                CourseSpace.user_id == user.id,
                CourseSpace.description.like(f"%{escaped}%"),
            )
        )
        for candidate in result.scalars():
            try:
                metadata = json.loads(candidate.description or "{}")
            except (json.JSONDecodeError, TypeError):
                continue
            if isinstance(metadata, dict) and target_id in (
                metadata.get("classroom_id"), metadata.get("job_id")
            ):
                course = candidate
                break
    if course is None:
        raise HTTPException(status_code=404, detail="课堂不存在或已被删除")

    classroom_data = None
    if course and course.description:
        try:
            desc_obj = json.loads(course.description or "{}")
            classroom_data = desc_obj.get("classroom_data")
        except Exception as e:
            logger.warning("Failed to parse classroom data from course %s: %s", course.id, e)

    # 只有已确认归属的课程才允许回退到磁盘；解析后仍须位于 classrooms 内。
    if not classroom_data:
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent.parent.parent
        classrooms_dir = (root / "classroom" / "data" / "classrooms").resolve()
        file_path = (classrooms_dir / f"{target_id}.json").resolve()
        if not file_path.is_relative_to(classrooms_dir):
            raise HTTPException(status_code=404, detail="课堂不存在或已被删除")
        if file_path.exists():
            try:
                with open(file_path, encoding="utf-8") as f:
                    classroom_data = json.load(f)
            except Exception as fe:
                logger.warning("Failed to read classroom DSL from disk for %s: %s", target_id, fe)

    if not classroom_data:
        raise HTTPException(status_code=404, detail="课堂不存在或已被删除")

    # 丰富课件元数据：挂载当前课堂所引用的参考文档列表
    if course and isinstance(classroom_data, dict):
        try:
            from app.services.course_service import get_course_documents

            c_docs = await get_course_documents(db, user, course.id)
            doc_items = [
                {"id": d.id, "filename": d.filename, "file_size": d.file_size} for d in c_docs
            ]
            classroom_data["sourceDocuments"] = doc_items
            if "stage" in classroom_data and isinstance(classroom_data["stage"], dict):
                classroom_data["stage"]["sourceDocuments"] = doc_items
        except Exception as de:
            logger.warning("Failed to append source documents to classroom: %s", de)

    return {
        "success": True,
        "classroom": classroom_data,
    }


@router.get("/classroom/health")
async def classroom_health(current_user: User = Depends(get_current_user)) -> dict:
    """课堂链路体检：引擎是否可达、Webhook 是否已配（生产 fail-closed）。

    注意：本路由必须注册在 /classroom/{classroom_id} 之前，否则会被路径参数吞掉。
    """
    import httpx

    enabled = bool(settings.classroom_enabled)
    base_url = (settings.classroom_base_url or "").rstrip("/")
    reachable = False
    error = ""
    if enabled and base_url:
        # 轻量 TCP/HTTP 探测；引擎提供 /api/server-providers 或任意可响应路径
        probe = f"{base_url}/api/server-providers"
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(probe)
                reachable = resp.status_code < 500
                if not reachable:
                    error = f"引擎返回 HTTP {resp.status_code}"
        except Exception as exc:  # noqa: BLE001 - 健康检查不抛
            error = f"{type(exc).__name__}: {exc}"
    elif enabled and not base_url:
        error = "未配置 CLASSROOM_BASE_URL"

    return {
        "enabled": enabled,
        "base_url": base_url or None,
        "engine_reachable": reachable,
        "engine_error": error or None,
        "webhook_configured": bool((settings.classroom_webhook_secret or "").strip()),
        # 生产 DEBUG=false 时 webhook 无密钥会 fail-closed 拒收回调
        "webhook_required_in_production": not settings.debug,
        "ready": enabled and reachable and bool((settings.classroom_webhook_secret or "").strip()),
    }


@router.get("/classroom/{classroom_id}")
async def get_classroom_detail_by_path(
    classroom_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取完整的 AI 互动课堂 DSL 课件数据 (PersistedClassroomData)。"""
    return await _fetch_classroom_payload(classroom_id, db, current_user)


@router.get("/classroom")
async def get_classroom_detail_by_query(
    id: str | None = None,
    classroom_id: str | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """通过查询参数获取完整的 AI 互动课堂 DSL 课件数据（对齐 OpenMAIC /api/classroom?id=... 规范）。"""
    target_id = id or classroom_id
    if not target_id:
        raise HTTPException(status_code=400, detail="缺少课堂 ID (id 或 classroom_id)")
    return await _fetch_classroom_payload(target_id, db, current_user)

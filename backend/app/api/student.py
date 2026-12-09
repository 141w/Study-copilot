"""学生端聚合路由（S3 班级待办 / S4 提问知识点档案 / 课程查询）。

仅登录学生可使用（require_student 守卫）。学生端所有数据严格 user_id 隔离。
课程列表额外提供「公共课程」只读可见（is_public_course=TRUE），供学生浏览
教师发布的《计算机网络（第8版）》权威资源。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import require_student
from app.db import User, get_db
from app.db.database import CourseSpace
from app.services import dual_role_service

router = APIRouter(prefix="/student", tags=["学生端"])


class QuizSubmitAction(BaseModel):
    quiz_id: str
    user_answer: str


@router.get("/assignments")
async def list_assignments(
    current_user: User = Depends(require_student), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """学生「班级待办测验」。"""
    return await dual_role_service.list_assignments(db, current_user)


@router.get("/qa-archive")
async def qa_archive(
    current_user: User = Depends(require_student), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """学生个人提问知识点档案（按本体章节归类）。"""
    return await dual_role_service.student_qa_archive(db, current_user)


@router.post("/quizzes/submit")
async def submit_quiz(
    body: QuizSubmitAction,
    current_user: User = Depends(require_student),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """学生提交测验（A6：写 quiz_results + 审计留痕）。"""
    from app.experimental.netqa import actions as netqa_actions

    try:
        return await netqa_actions.submit_quiz_and_track_action(
            db, actor=current_user, quiz_id=body.quiz_id, user_answer=body.user_answer
        )
    except Exception as exc:  # NotFoundError 等
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/public-courses")
async def public_courses(
    current_user: User = Depends(require_student), db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """学生可见的公共课程（教师维护的权威资源，只读）。"""
    rows = (
        await db.execute(
            select(CourseSpace).where(CourseSpace.is_public_course == True)  # noqa: E712
        )
    ).scalars().all()
    return {
        "ok": True,
        "items": [
            {
                "id": c.id,
                "name": c.name,
                "description": c.description,
                "color": c.color,
                "ontology_engine": getattr(c, "ontology_engine", "standard"),
                "is_public_course": True,
                "owner_id": c.user_id,
            }
            for c in rows
        ],
    }

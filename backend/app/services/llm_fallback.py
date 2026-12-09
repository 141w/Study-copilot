"""双端模型配置回退链（学生端无需自配 API Key 也能问答）。

18 号计划 §3.1(2) BYOK 硬边界：
    教师配置后可设为「课程默认共享配置」；学生有自有配置优先用自有，
    无配置自动回退教师/系统默认配置。

本模块把这条链收敛成一个函数，/netqa/ask 与 teacher/student 聚合路由共用：

    1. 学生自有配置（user_llm_configs，api_key 非空）
    2. 课程归属教师配置（course_space.user_id 指向的 teacher 账号）
    3. 部署级系统默认（settings.openai_api_key）
    4. 都没有 → 返回 api_key=None，由 LLM.from_config 给出「尚未配置」引导

返回 dict 与 get_llm_config_with_secret 同构（api_key/base_url/model_name/
temperature），额外附 source 字段（user|teacher|system|none）便于前端提示。
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.database import CourseSpace, User
from app.services.config_service import get_llm_config_with_secret

logger = logging.getLogger(__name__)


def _configured(cfg: dict[str, Any] | None) -> bool:
    return bool(cfg and cfg.get("api_key"))


async def resolve_netqa_llm_config(
    db: AsyncSession,
    user: User,
    course_space_id: str | None = None,
) -> dict[str, Any]:
    # 1) 自有配置优先
    own = await get_llm_config_with_secret(db, user)
    if _configured(own):
        return {**own, "source": "user"}

    # 2) 课程归属教师（仅当该课程绑定公共课程 / netqa 引擎时才有意义）
    owner_id: str | None = None
    if course_space_id:
        course = await db.get(CourseSpace, course_space_id)
        if course is not None:
            owner_id = course.user_id
    if owner_id and owner_id != user.id:
        owner = await db.get(User, owner_id)
        if owner is not None and getattr(owner, "role", "student") == "teacher":
            teacher_cfg = await get_llm_config_with_secret(db, owner)
            if _configured(teacher_cfg):
                return {**teacher_cfg, "source": "teacher"}

    # 3) 部署级系统默认
    if settings.openai_api_key:
        return {
            "api_key": settings.openai_api_key,
            "base_url": settings.openai_base_url,
            "model_name": settings.openai_model,
            "temperature": 0.3,
            "source": "system",
        }

    # 4) 无可用配置：保留自有 cfg 结构（api_key=None），让下游给可操作提示
    return {**own, "source": "none"}

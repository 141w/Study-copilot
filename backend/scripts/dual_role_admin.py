#!/usr/bin/env python
"""双端管理 CLI：教师账号提权 + 公共《计算机网络（第 8 版）》课程空间初始化。

用法（在 backend/ 目录下运行，需已配置 .env 的 DATABASE_URL）：

    # 1) 把一个已注册账号提权为教师
    python scripts/dual_role_admin.py promote-teacher --username teacher01

    # 2) 初始化/确保该教师名下存在公共《计算机网络（第8版）》课程空间
    python scripts/dual_role_admin.py seed-course --teacher-username teacher01 \
        --name "计算机网络（第8版）" --class-name "23计科1班"

设计要点：
* 教师账号不经注册接口创建（防自助提权），一律由本脚本在服务器侧执行；
* seed-course 幂等：同一教师+课程名已存在则复用，仅确保 ontology_engine /
  is_public_course 字段正确，不会重复建课；
* 全程走 AsyncSessionLocal，与线上请求同一套 ORM，避免裸 SQL 漂移。
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import uuid
from pathlib import Path

# 允许从任意 CWD 运行：把 backend/ 加入 sys.path
_BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

from app.db.database import AsyncSessionLocal  # noqa: E402
from app.db.database import CourseSpace, User  # noqa: E402

NETQA_ENGINE = "netqa_v2_ed8"


async def promote_teacher(username: str, class_name: str | None) -> int:
    async with AsyncSessionLocal() as db:
        user = (
            await db.execute(select(User).where(User.username == username))
        ).scalar_one_or_none()
        if user is None:
            print(f"[ERR] 用户不存在：{username}（请先注册该账号）")
            return 1
        user.role = "teacher"
        if class_name:
            user.class_name = class_name
        await db.commit()
        print(f"[OK] 已提权为教师：{user.username} (id={user.id}, role=teacher)")
        return 0


async def seed_course(
    teacher_username: str,
    name: str,
    class_name: str | None,
    description: str | None,
) -> int:
    async with AsyncSessionLocal() as db:
        teacher = (
            await db.execute(select(User).where(User.username == teacher_username))
        ).scalar_one_or_none()
        if teacher is None:
            print(f"[ERR] 教师账号不存在：{teacher_username}，请先 promote-teacher")
            return 1
        if getattr(teacher, "role", "student") != "teacher":
            print(f"[ERR] {teacher_username} 不是教师，请先 promote-teacher")
            return 1

        existing = (
            await db.execute(
                select(CourseSpace).where(
                    CourseSpace.user_id == teacher.id,
                    CourseSpace.name == name,
                )
            )
        ).scalar_one_or_none()

        if existing is not None:
            existing.ontology_engine = NETQA_ENGINE
            existing.is_public_course = True
            if description:
                existing.description = description
            await db.commit()
            print(
                f"[OK] 复用既有课程空间：{name} (id={existing.id}) "
                f"→ ontology_engine={NETQA_ENGINE}, is_public_course=True"
            )
            return 0

        course = CourseSpace(
            id=str(uuid.uuid4()),
            user_id=teacher.id,
            name=name,
            description=description or "谢希仁《计算机网络（第 8 版）》公共课程（本体增强问答底座）",
            color="#0ea5e9",
            ontology_engine=NETQA_ENGINE,
            is_public_course=True,
        )
        db.add(course)
        await db.commit()
        print(
            f"[OK] 已创建公共课程空间：{name} (id={course.id}, "
            f"owner={teacher.username}, ontology_engine={NETQA_ENGINE})"
        )
        if class_name:
            print(f"     提示：该课程默认面向班级 {class_name}（学生注册时填相同 class_name 即可聚合）")
        return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="双端管理 CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("promote-teacher", help="把账号提权为教师")
    p1.add_argument("--username", required=True)
    p1.add_argument("--class-name", default=None)

    p2 = sub.add_parser("seed-course", help="初始化公共《计算机网络（第8版）》课程空间")
    p2.add_argument("--teacher-username", required=True)
    p2.add_argument("--name", default="计算机网络（第8版）")
    p2.add_argument("--class-name", default=None)
    p2.add_argument("--description", default=None)

    args = parser.parse_args()
    if args.cmd == "promote-teacher":
        return asyncio.run(promote_teacher(args.username, args.class_name))
    if args.cmd == "seed-course":
        return asyncio.run(
            seed_course(args.teacher_username, args.name, args.class_name, args.description)
        )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

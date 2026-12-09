"""把实验通道（exp_netqa_*）语料镜像为课程文档行，供课程卡/文档列表展示。

背景
    实验通道的切片存放在 exp_netqa_chunks，主产品 documents / document_chunks 里没有对应行。
    为了让公共课的文档列表能看到教材与在线资源，曾手工向 documents 写过 8 行「镜像行」
    （chunk_count 抄自实验表），没有任何标记，导致：
      1. /health 的切片数不变量哨兵把它们当成「丢切片的事故文档」，长期 degraded；
      2. file_path 指向语料原文件，界面删除后走「彻底清除」会 os.remove 掉教材原件。

规则（本脚本为唯一的镜像行写入口，可重跑、幂等）
    id                = uuid5(NAMESPACE_URL, 'netqa:mirror:<corpus_version>:<exp_doc_id>')
    vectorstore_path  = 'exp_netqa:<exp_doc_id>'        ← 镜像标记，/health 据此按实验表校验
    file_path         = 'exp_netqa://<corpus_version>/<exp_doc_id>'  ← 不可解析，防误删原文件
    chunk_count       = exp_netqa_chunks 中该文档的实际行数

用法：
  python scripts/link_course_exp_documents.py --dry-run                 # 只看不写
  python scripts/link_course_exp_documents.py --teacher admin          # 写入/校正（默认 corpus_version=netqa_v2_ed8）
  python scripts/link_course_exp_documents.py --teacher admin --corpus-version netqa_v2_ed8
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import uuid
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from sqlalchemy import func, select  # noqa: E402

from app.db.database import AsyncSessionLocal, CourseSpace, Document, User  # noqa: E402
from app.experimental.netqa.models import ExpNetqaChunk, ExpNetqaDocument  # noqa: E402

MIRROR_PREFIX = "exp_netqa:"


def mirror_id(corpus_version: str, exp_doc_id: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"netqa:mirror:{corpus_version}:{exp_doc_id}"))


def mirror_file_path(corpus_version: str, exp_doc_id: str) -> str:
    return f"exp_netqa://{corpus_version}/{exp_doc_id}"


async def main() -> None:
    ap = argparse.ArgumentParser(description="镜像实验通道语料为课程文档行")
    ap.add_argument("--teacher", default="admin", help="文档归属的教师用户名")
    ap.add_argument("--course-id", default=None, help="目标课程；缺省取该教师的公共课")
    ap.add_argument("--corpus-version", default="netqa_v2_ed8")
    ap.add_argument("--dry-run", action="store_true", help="只打印将发生的变更，不写库")
    args = ap.parse_args()

    async with AsyncSessionLocal() as db:
        teacher = (await db.execute(select(User).where(User.username == args.teacher))).scalar_one_or_none()
        if teacher is None:
            raise SystemExit(f"教师不存在：{args.teacher}")
        if args.course_id:
            course = await db.get(CourseSpace, args.course_id)
        else:
            course = (await db.execute(
                select(CourseSpace).where(
                    CourseSpace.user_id == teacher.id, CourseSpace.is_public_course.is_(True),
                ).order_by(CourseSpace.created_at)
            )).scalars().first()
        if course is None:
            raise SystemExit("找不到目标课程：请用 --course-id 指定，或先创建教师的公共课")

        counts = dict((await db.execute(
            select(ExpNetqaChunk.document_id, func.count())
            .join(ExpNetqaDocument, ExpNetqaDocument.id == ExpNetqaChunk.document_id)
            .where(ExpNetqaDocument.corpus_version == args.corpus_version)
            .group_by(ExpNetqaChunk.document_id)
        )).all())
        exp_docs = (await db.execute(
            select(ExpNetqaDocument).where(ExpNetqaDocument.corpus_version == args.corpus_version)
            .order_by(ExpNetqaDocument.source_type, ExpNetqaDocument.filename)
        )).scalars().all()
        if not exp_docs:
            raise SystemExit(f"实验表里没有 corpus_version={args.corpus_version} 的文档")

        print(f"课程：{course.name}（{course.id}）；语料版本：{args.corpus_version}；实验文档 {len(exp_docs)} 篇")
        created = updated = 0
        for exp in exp_docs:
            n_chunks = int(counts.get(exp.id, 0))
            did = mirror_id(args.corpus_version, exp.id)
            doc = await db.get(Document, did)
            if doc is None:
                # 兼容历史手工写入的行：同课程、同文件名、未删除
                doc = (await db.execute(
                    select(Document).where(
                        Document.course_space_id == course.id,
                        Document.filename == exp.filename,
                        Document.deleted_at.is_(None),
                    )
                )).scalars().first()
            if doc is None:
                doc = Document(id=did, user_id=teacher.id, course_space_id=course.id, filename=exp.filename)
                db.add(doc)
                created += 1
                action = "新建"
            elif doc.deleted_at is not None:
                # 用户在界面上删过这份镜像：尊重回收站，不擅自复活
                print(f"  跳过  在回收站中：{exp.filename}")
                continue
            else:
                action = "校正"
            changed = (doc.vectorstore_path != f"{MIRROR_PREFIX}{exp.id}" or doc.chunk_count != n_chunks
                       or doc.file_path != mirror_file_path(args.corpus_version, exp.id)
                       or doc.status != "ready")
            if action == "校正" and not changed:
                continue
            doc.filename = exp.filename
            doc.file_path = mirror_file_path(args.corpus_version, exp.id)
            doc.vectorstore_path = f"{MIRROR_PREFIX}{exp.id}"
            doc.chunk_count = n_chunks
            doc.file_size = None  # 镜像行背后没有独立文件，不冒用原文件体积
            doc.status = "ready"
            doc.user_id = teacher.id
            doc.course_space_id = course.id
            if action == "校正":
                updated += 1
            print(f"  {action:<4} {exp.source_type:<9} chunks={n_chunks:<5} {exp.filename}")

        if args.dry_run:
            print("dry-run：未写库")
            return
        await db.commit()
        print(f"完成：新建 {created}，校正 {updated}")


if __name__ == "__main__":
    asyncio.run(main())

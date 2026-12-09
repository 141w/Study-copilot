"""
Course space service — CRUD operations for course spaces and document associations.
"""

import json
import logging
import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import CourseSpace, Document, Note, User
from app.exceptions import NotFoundError

logger = logging.getLogger(__name__)


async def create_course_space(
    db: AsyncSession,
    user: User,
    name: str,
    description: str | None = None,
    color: str | None = None,
) -> CourseSpace:
    """Create a new course space."""
    course = CourseSpace(
        id=str(uuid.uuid4()),
        user_id=user.id,
        name=name,
        description=description,
        color=color or "#6366f1",
    )
    db.add(course)
    await db.commit()
    await db.refresh(course)
    logger.info("Created course space %s for user %s", course.id, user.id)
    return course


async def list_course_spaces(
    db: AsyncSession,
    user: User,
) -> list[CourseSpace]:
    """Return all course spaces owned by user, newest first."""
    result = await db.execute(
        select(CourseSpace)
        .where(CourseSpace.user_id == user.id)
        .order_by(CourseSpace.created_at.desc())
    )
    return list(result.scalars().all())


async def get_course_space(
    db: AsyncSession,
    user: User,
    course_id: str,
) -> CourseSpace:
    """Get a single course space. Raises NotFoundError if missing."""
    result = await db.execute(
        select(CourseSpace).where(
            CourseSpace.id == course_id,
            CourseSpace.user_id == user.id,
        )
    )
    course = result.scalar_one_or_none()
    if not course:
        raise NotFoundError("课程空间不存在")
    return course


async def update_course_space(
    db: AsyncSession,
    user: User,
    course_id: str,
    name: str | None = None,
    description: str | None = None,
    color: str | None = None,
) -> CourseSpace:
    """Update a course space. Raises NotFoundError if missing."""
    course = await get_course_space(db, user, course_id)
    if name is not None:
        course.name = name
    if description is not None:
        course.description = description
    if color is not None:
        course.color = color
    await db.commit()
    await db.refresh(course)
    logger.info("Updated course space %s", course_id)
    return course


async def delete_course_space(
    db: AsyncSession,
    user: User,
    course_id: str,
) -> None:
    """Delete a course space and its linked notes. Raises NotFoundError if missing."""
    course = await get_course_space(db, user, course_id)

    # Unlink documents associated with this course
    result = await db.execute(
        select(Document).where(
            Document.course_space_id == course_id,
            Document.user_id == user.id,
        )
    )
    for doc in result.scalars().all():
        doc.course_space_id = None

    await db.delete(course)
    await db.commit()
    logger.info("Deleted course space %s", course_id)


# ── Course-Document associations ────────────────────────────────────────


async def get_course_documents(
    db: AsyncSession,
    user: User,
    course_id: str,
) -> list[Document]:
    """Get documents in a course space (checks both Document.course_space_id and source_doc_ids in course description).

    双端：本人课程返回其私有 documents；公共非本人课程的学生阅读走 netqa 只读接口
    （exp_netqa_documents），此处标准 documents 表不暴露教师私有资料，返回空列表。
    """
    # Verify course is visible (owned OR public) to caller
    course = await get_accessible_course(db, user, course_id)
    if course.user_id != user.id:
        return []

    # 提取课程大纲/剧本元数据中记录的 source_doc_ids
    extra_doc_ids: list[str] = []
    if course.description:
        try:
            desc_obj = json.loads(course.description)
            if isinstance(desc_obj, dict):
                ids = desc_obj.get("source_doc_ids") or desc_obj.get("doc_ids") or []
                if isinstance(ids, list):
                    extra_doc_ids = [str(i) for i in ids if i]
        except Exception:
            pass

    conditions = [Document.course_space_id == course_id]
    if extra_doc_ids:
        conditions.append(Document.id.in_(extra_doc_ids))

    result = await db.execute(
        select(Document)
        .where(
            Document.user_id == user.id,
            Document.deleted_at.is_(None),
            or_(*conditions),
        )
        .order_by(Document.created_at.desc())
    )
    # 按 ID 去重并保持顺序
    seen: set[str] = set()
    unique_docs: list[Document] = []
    for doc in result.scalars().all():
        if doc.id not in seen:
            seen.add(doc.id)
            unique_docs.append(doc)
    return unique_docs


async def get_courses_counts(
    db: AsyncSession,
    user: User,
    courses: list[CourseSpace],
) -> dict[str, dict[str, int]]:
    """Return {course_id: {'document_count': X, 'note_count': Y}} for given courses."""
    if not courses:
        return {}

    course_ids = [c.id for c in courses]
    counts: dict[str, dict[str, int]] = {
        cid: {"document_count": 0, "note_count": 0} for cid in course_ids
    }

    # 1. 统计 notes
    note_stmt = (
        select(Note.course_space_id, func.count(Note.id))
        .where(
            Note.user_id == user.id,
            Note.course_space_id.in_(course_ids),
        )
        .group_by(Note.course_space_id)
    )
    note_rows = (await db.execute(note_stmt)).all()
    for cid, n_count in note_rows:
        if cid in counts:
            counts[cid]["note_count"] = n_count

    # 2. 统计 documents (兼容直接归属与多文档引用)
    for c in courses:
        docs = await get_course_documents(db, user, c.id)
        counts[c.id]["document_count"] = len(docs)

    return counts


async def add_document_to_course(
    db: AsyncSession,
    user: User,
    course_id: str,
    document_id: str,
) -> None:
    """Add a document to a course space."""
    # Verify course exists and belongs to user
    await get_course_space(db, user, course_id)

    result = await db.execute(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == user.id,
        )
    )
    doc = result.scalar_one_or_none()
    if not doc:
        raise NotFoundError("文档不存在")

    doc.course_space_id = course_id
    await db.commit()
    logger.info("Added document %s to course %s", document_id, course_id)


async def remove_document_from_course(
    db: AsyncSession,
    user: User,
    course_id: str,
    document_id: str,
) -> None:
    """Remove document from course space."""
    result = await db.execute(
        select(Document).where(
            Document.id == document_id,
            Document.course_space_id == course_id,
            Document.user_id == user.id,
        )
    )
    doc = result.scalar_one_or_none()
    if not doc:
        raise NotFoundError("文档不存在")

    doc.course_space_id = None
    await db.commit()
    logger.info("Removed document %s from course %s", document_id, course_id)

# ── 双端：公共课程只读访问（学生可读 is_public_course=true 的课程）───────────


async def list_accessible_courses(db: AsyncSession, user: User) -> list[CourseSpace]:
    """学生/教师可见课程 = 本人拥有 ∪ 公共课程（is_public_course=true）。

    教学主轴《计算机网络（第 8 版）》作为公共课程由教师维护，全班学生只读可见。
    """
    result = await db.execute(
        select(CourseSpace)
        .where(
            or_(
                CourseSpace.user_id == user.id,
                CourseSpace.is_public_course == True,  # noqa: E712
            )
        )
        .order_by(CourseSpace.created_at.desc())
    )
    return list(result.scalars().all())


async def get_accessible_course(db: AsyncSession, user: User, course_id: str) -> CourseSpace:
    """读取单个课程：本人拥有 OR 公共课程；否则 404（与既有语义一致，不泄露存在性）。"""
    course = await db.get(CourseSpace, course_id)
    if course is None:
        raise NotFoundError("课程空间不存在")
    if course.user_id != user.id and not getattr(course, "is_public_course", False):
        raise NotFoundError("课程空间不存在")
    return course


async def get_accessible_counts(
    db: AsyncSession,
    user: User,
    courses: list[CourseSpace],
) -> dict[str, dict[str, int]]:
    """可见课程的 document_count / note_count。

    * note_count：仅本人拥有的课程统计（学生不可见教师笔记，隐私红线）。
    * document_count：本人课程走既有逻辑；公共非本人课程按 course_space_id 统计
      documents 表（只读计数，不暴露文档内容）。
    """
    if not courses:
        return {}
    counts: dict[str, dict[str, int]] = {
        c.id: {"document_count": 0, "note_count": 0} for c in courses
    }
    owned_ids = [c.id for c in courses if c.user_id == user.id]
    if owned_ids:
        note_stmt = (
            select(Note.course_space_id, func.count(Note.id))
            .where(Note.user_id == user.id, Note.course_space_id.in_(owned_ids))
            .group_by(Note.course_space_id)
        )
        for cid, n_count in (await db.execute(note_stmt)).all():
            if cid in counts:
                counts[cid]["note_count"] = n_count

    for c in courses:
        if c.user_id == user.id:
            docs = await get_course_documents(db, user, c.id)
            counts[c.id]["document_count"] = len(docs)
        else:
            # 公共非本人课程：不暴露教师私有标准 documents 数量（与
            # get_course_documents 返回空列表保持一致）；权威五源统计由前端
            # 改读 GET /api/experimental/netqa/documents。
            counts[c.id]["document_count"] = 0
    return counts

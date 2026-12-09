"""课程知识图谱构建编排（S2）测试。

覆盖评审 P0 的四条修正：

* 取数复用 get_course_documents 双源（course_space_id + description.source_doc_ids）；
* 排除 is_parent 与 index_status != ready 的切片；
* 概念集限定为至少命中一个切片，非网络课程不会灌入 523 概念 + 582 条无关边；
* 失败不破坏上一次成功的图谱（换图只在成功事务里发生）；
* worker 复核课程归属（跨租户 payload 被拒）。
"""

import json
import uuid

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.task_worker import _run_course_ontology_build
from app.db import (
    CourseSpace,
    Document,
    DocumentChunk,
    OntologyBuild,
    OntologyChunkConcept,
    OntologyConcept,
    OntologyRelation,
    User,
)
from app.exceptions import ConflictError, ValidationError
from app.services import course_ontology_service

NETWORK_TEXT = (
    "TCP 协议通过三次握手建立连接，并使用滑动窗口进行流量控制。"
    "以太网使用 CSMA/CD 介质访问控制，IP 协议负责分组转发。"
)
OFFTOPIC_TEXT = "苹果香蕉橘子梨子。"


@pytest.fixture
async def user(db_session: AsyncSession) -> User:
    u = User(
        id="kg-user",
        username="kg_user",
        email="kg@t.com",
        password_hash="x" * 60,
    )
    db_session.add(u)
    await db_session.commit()
    return u


def _course(user_id: str, description: str | None = "desc") -> CourseSpace:
    return CourseSpace(
        id=str(uuid.uuid4()),
        user_id=user_id,
        name="计算机网络",
        description=description,
    )


def _doc(user_id: str, course_space_id: str | None) -> Document:
    return Document(
        id=str(uuid.uuid4()),
        user_id=user_id,
        course_space_id=course_space_id,
        filename=f"{uuid.uuid4().hex[:6]}.pdf",
        file_path=f"/tmp/{uuid.uuid4()}.pdf",
        status="ready",
        chunk_count=1,
    )


def _chunk(doc_id: str, content: str, *, index: int = 0, is_parent: bool = False,
           index_status: str = "ready", header: str | None = None) -> DocumentChunk:
    return DocumentChunk(
        id=str(uuid.uuid4()),
        document_id=doc_id,
        content=content,
        chunk_index=index,
        chunk_metadata={"heading_chain": "第 3 章 > 传输层"},
        context_header=header or "第 3 章 > 传输层 > 3.2 TCP",
        is_parent=is_parent,
        index_status=index_status,
    )


async def _seed_course(
    db: AsyncSession,
    user: User,
    *,
    content: str = NETWORK_TEXT,
    chunks: int = 2,
    via_description: bool = False,
    header: str = "第 3 章 > 传输层 > 3.2 TCP",
    heading_chain: str = "第 3 章 > 传输层",
) -> tuple[CourseSpace, list[Document]]:
    """建课程 + 文档 + 切片。via_description=True 时文档不带 course_space_id（自动建课路径）。"""
    docs_holder: list[Document] = []
    course = _course(user.id)
    if via_description:
        doc = _doc(user.id, None)
        docs_holder.append(doc)
        course.description = json.dumps({"source_doc_ids": [doc.id]})
        db.add(course)
        db.add(doc)
    else:
        db.add(course)
        await db.flush()
        doc = _doc(user.id, course.id)
        docs_holder.append(doc)
        db.add(doc)
    await db.flush()
    for i in range(chunks):
        chunk = _chunk(doc.id, content, index=i, header=header)
        chunk.chunk_metadata = {"heading_chain": heading_chain}
        db.add(chunk)
    await db.commit()
    return course, docs_holder


async def _count(db: AsyncSession, model, course_id: str) -> int:
    rows = await db.execute(
        select(func.count()).select_from(model).where(model.course_space_id == course_id)
    )
    return int(rows.scalar_one())


# ── 取数口径（P0 #2 / #3） ─────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_build_finds_docs_referenced_by_source_doc_ids(
    db_session: AsyncSession, user: User
):
    """自动生成的课程只把 doc_ids 写进 description，取数必须走双源。"""
    course, docs = await _seed_course(db_session, user, via_description=True)
    assert docs[0].course_space_id is None

    chunks, doc_count = await course_ontology_service.list_course_chunks(
        db_session, user, course
    )
    assert doc_count == 1
    assert len(chunks) == 2


@pytest.mark.asyncio
async def test_parent_and_unready_chunks_are_excluded(
    db_session: AsyncSession, user: User
):
    course, docs = await _seed_course(db_session, user, chunks=1)
    db_session.add(_chunk(docs[0].id, NETWORK_TEXT, index=1, is_parent=True))
    db_session.add(_chunk(docs[0].id, NETWORK_TEXT, index=2, index_status="pending"))
    await db_session.commit()

    chunks, _ = await course_ontology_service.list_course_chunks(db_session, user, course)
    assert len(chunks) == 1


# ── 概念集收敛（P0：非网络课程不得灌入无关图谱） ──────────────────────────


@pytest.mark.asyncio
async def test_build_produces_concepts_for_network_course(
    db_session: AsyncSession, user: User
):
    course, _ = await _seed_course(db_session, user)
    build = await course_ontology_service.create_build(db_session, user, course)
    result = await course_ontology_service.build_course_graph(
        db_session, user=user, course=course, build=build
    )

    assert result["chunk_count"] == 2
    assert result["annotated_chunk_count"] == 2
    assert result["coverage"] == 1.0
    assert result["concept_count"] > 0
    assert result["relation_count"] > 0
    assert await _count(db_session, OntologyConcept, course.id) == result["concept_count"]
    assert await _count(db_session, OntologyRelation, course.id) == result["relation_count"]


@pytest.mark.asyncio
async def test_offtopic_course_yields_empty_graph_not_the_whole_lexicon(
    db_session: AsyncSession, user: User
):
    """非网络课程：0 概念 / 0 关系（照搬实验脚本会是 523 概念 + 582 条边）。"""
    course, _ = await _seed_course(
        db_session,
        user,
        content=OFFTOPIC_TEXT,
        header="第 1 章 > 绪论",
        heading_chain="第 1 章 > 绪论",
    )
    build = await course_ontology_service.create_build(db_session, user, course)
    result = await course_ontology_service.build_course_graph(
        db_session, user=user, course=course, build=build
    )

    assert result["concept_count"] == 0
    assert result["relation_count"] == 0
    assert result["coverage"] == 0.0
    assert await _count(db_session, OntologyConcept, course.id) == 0
    assert await _count(db_session, OntologyRelation, course.id) == 0


# ── 幂等 / 失败保留上一版（P0 #3） ────────────────────────────────────────


@pytest.mark.asyncio
async def test_rebuild_is_idempotent(db_session: AsyncSession, user: User):
    course, _ = await _seed_course(db_session, user)
    snapshots = []
    for _ in range(2):
        build = await course_ontology_service.create_build(db_session, user, course)
        result = await course_ontology_service.build_course_graph(
            db_session, user=user, course=course, build=build
        )
        snapshots.append((result["concept_count"], result["relation_count"]))
    assert snapshots[0] == snapshots[1]
    # 重建不产生重复行：主键约束 + 换图前的 DELETE 共同保证
    assert await _count(db_session, OntologyConcept, course.id) == snapshots[1][0]
    assert await _count(db_session, OntologyRelation, course.id) == snapshots[1][1]
    annotations = await _count(db_session, OntologyChunkConcept, course.id)
    assert annotations >= snapshots[1][0]


@pytest.mark.asyncio
async def test_failed_build_keeps_previous_graph(
    db_session: AsyncSession, user: User
):
    course, docs = await _seed_course(db_session, user)
    build = await course_ontology_service.create_build(db_session, user, course)
    ok = await course_ontology_service.build_course_graph(
        db_session, user=user, course=course, build=build
    )
    assert ok["concept_count"] > 0

    # 文档全部解除关联后再构建：应在换图之前失败，旧图谱原样保留
    for doc in docs:
        doc.course_space_id = None
    await db_session.commit()
    second = await course_ontology_service.create_build(db_session, user, course)
    with pytest.raises(ValidationError):
        await course_ontology_service.build_course_graph(
            db_session, user=user, course=course, build=second
        )
    assert await _count(db_session, OntologyConcept, course.id) == ok["concept_count"]


@pytest.mark.asyncio
async def test_open_build_blocks_second_build(db_session: AsyncSession, user: User):
    course, _ = await _seed_course(db_session, user)
    await course_ontology_service.create_build(db_session, user, course)
    with pytest.raises(ConflictError):
        await course_ontology_service.create_build(db_session, user, course)


# ── worker 归属复核（P0 #4） ───────────────────────────────────────────────


class _FakeJob:
    def __init__(self, user_id: str, payload: dict, task_id: str = "task-x"):
        self.task_id = task_id
        self.user_id = user_id
        self.task_type = "course_ontology_build"
        self.payload = payload


@pytest.mark.asyncio
async def test_worker_rejects_foreign_course_payload(
    db_session: AsyncSession, user: User
):
    """任意登录用户都能往 /api/tasks 传别人的 course_space_id，worker 必须自己挡。"""
    course, _ = await _seed_course(db_session, user)
    attacker = User(
        id="kg-attacker",
        username="kg_attacker",
        email="attacker@t.com",
        password_hash="x" * 60,
    )
    db_session.add(attacker)
    await db_session.commit()
    foreign = _FakeJob(attacker.id, {"course_space_id": course.id})
    with pytest.raises(ValueError, match="无权访问"):
        await _run_course_ontology_build(foreign, db_session)
    # 没有产生任何构建记录或图谱行
    assert await _count(db_session, OntologyConcept, course.id) == 0
    rows = await db_session.execute(
        select(OntologyBuild).where(OntologyBuild.course_space_id == course.id)
    )
    assert rows.scalars().first() is None


@pytest.mark.asyncio
async def test_worker_runs_build_end_to_end(db_session: AsyncSession, user: User):
    """S2→S3 闭环：API 建好 build + task 后，worker 跑完写图并置 succeeded。"""
    from app.services import task_service

    course, _ = await _seed_course(db_session, user)
    build = await course_ontology_service.create_build(db_session, user, course)
    payload = {"course_space_id": course.id, "build_id": build.id}
    task = await task_service.create_task(
        db_session, user.id, "course_ontology_build", payload
    )
    job = _FakeJob(user.id, payload, task_id=task.id)

    result = await _run_course_ontology_build(job, db_session)

    assert result["concept_count"] > 0
    refreshed = await db_session.get(OntologyBuild, build.id)
    assert refreshed is not None
    assert refreshed.status == "succeeded"
    assert refreshed.cq_total > 0
    updated_task = await task_service.get_task(db_session, task.id, user.id)
    assert updated_task.progress == 1.0


@pytest.mark.asyncio
async def test_failed_build_releases_concurrency_gate(db_session: AsyncSession, user: User):
    """超时/异常必须释放闸门，否则 running 行会永久占住唯一索引、该课程再也无法重建。"""
    from app.core.task_worker import _fail_course_ontology_build

    course, _ = await _seed_course(db_session, user)
    build = await course_ontology_service.create_build(db_session, user, course)
    job = _FakeJob(user.id, {"course_space_id": course.id, "build_id": build.id})

    await _fail_course_ontology_build(job, db_session, "看门狗超时")

    refreshed = await db_session.get(OntologyBuild, build.id)
    assert refreshed is not None
    assert refreshed.status == "failed"
    assert "看门狗" in (refreshed.error or "")
    # 闸门已释放：同一课程可以再次发起构建
    again = await course_ontology_service.create_build(db_session, user, course)
    assert again.id != build.id


# ── 字段映射（plan §4.2） ──────────────────────────────────────────────────


def test_chunk_payload_maps_breadcrumb_and_heading_chain():
    chunk = _chunk("doc-1", "内容", index=7)
    payload = course_ontology_service.chunk_payload(chunk)
    assert payload["id"] == chunk.id
    assert payload["unit_title"] == "3.2 TCP"
    assert payload["section_path"] == "第 3 章 > 传输层"
    assert payload["unit_ordinal"] == 7


def test_chunk_payload_falls_back_to_context_header():
    chunk = _chunk("doc-1", "内容", header="第 2 章 > 物理层")
    chunk.chunk_metadata = {}
    payload = course_ontology_service.chunk_payload(chunk)
    assert payload["unit_title"] == "物理层"
    assert payload["section_path"] == "第 2 章 > 物理层"


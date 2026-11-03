"""课程知识图谱 API（S3）测试。

覆盖：未构建时 200 + built=false（不 404）、触发构建与并发 409、越权 404、
概念/关系列表过滤与分页、子图 BFS 与种子解析。
"""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import CourseSpace, Document, DocumentChunk, User
from app.services import course_ontology_service
from app.services.auth_service import create_access_token, get_password_hash

TEXT = (
    "TCP 协议通过三次握手建立连接，并使用滑动窗口进行流量控制。"
    "以太网使用 CSMA/CD 介质访问控制，IP 协议负责分组转发。"
)


async def _user(db: AsyncSession, name: str = "kg_api") -> User:
    user = User(
        id=f"kgapi-{uuid.uuid4().hex[:8]}",
        username=f"{name}_{uuid.uuid4().hex[:6]}",
        email=f"{uuid.uuid4().hex[:8]}@t.com",
        password_hash=get_password_hash("password123"),
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


def _auth(user: User) -> dict[str, str]:
    token = create_access_token({"sub": user.id, "username": user.username})
    return {"Authorization": f"Bearer {token}"}


async def _course_with_chunks(db: AsyncSession, user: User, *, text: str = TEXT) -> CourseSpace:
    course = CourseSpace(id=str(uuid.uuid4()), user_id=user.id, name="计算机网络")
    db.add(course)
    await db.flush()
    doc = Document(
        id=str(uuid.uuid4()),
        user_id=user.id,
        course_space_id=course.id,
        filename="net.pdf",
        file_path="/tmp/net.pdf",
        status="ready",
        chunk_count=2,
    )
    db.add(doc)
    await db.flush()
    for i in range(2):
        db.add(
            DocumentChunk(
                id=str(uuid.uuid4()),
                document_id=doc.id,
                content=text,
                chunk_index=i,
                chunk_metadata={"heading_chain": "第 3 章 > 传输层"},
                context_header="第 3 章 > 传输层 > TCP",
                is_parent=False,
                index_status="ready",
            )
        )
    await db.commit()
    return course


async def _build(db: AsyncSession, user: User, course: CourseSpace) -> dict:
    build = await course_ontology_service.create_build(db, user, course)
    return await course_ontology_service.build_course_graph(
        db, user=user, course=course, build=build
    )


# ── 总览 ──────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_overview_before_build_is_200_not_404(
    client: AsyncClient, db_session: AsyncSession
):
    user = await _user(db_session)
    course = await _course_with_chunks(db_session, user)

    resp = await client.get(
        f"/api/courses/{course.id}/ontology", headers=_auth(user)
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["built"] is False
    assert body["chunk_count"] == 2
    assert body["seed_concept_count"] > 0


# ── 触发构建 ──────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_build_creates_task_and_second_click_conflicts(
    client: AsyncClient, db_session: AsyncSession
):
    user = await _user(db_session)
    course = await _course_with_chunks(db_session, user)
    headers = _auth(user)

    first = await client.post(
        f"/api/courses/{course.id}/ontology/build", headers=headers
    )
    assert first.status_code == 202
    body = first.json()
    assert body["task_id"]
    assert body["build_id"]

    # 未终态构建期间重复点击 → 并发闸门 409
    second = await client.post(
        f"/api/courses/{course.id}/ontology/build", headers=headers
    )
    assert second.status_code == 409


# ── 越权 404 ──────────────────────────────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "suffix",
    ["", "/concepts", "/relations", "/subgraph?concepts=NET_ALG_TCP"],
)
async def test_foreign_course_is_404(
    client: AsyncClient, db_session: AsyncSession, suffix: str
):
    owner = await _user(db_session, "kg_owner")
    intruder = await _user(db_session, "kg_intruder")
    course = await _course_with_chunks(db_session, owner)

    resp = await client.get(
        f"/api/courses/{course.id}/ontology{suffix}", headers=_auth(intruder)
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_foreign_course_cannot_build(
    client: AsyncClient, db_session: AsyncSession
):
    owner = await _user(db_session, "kg_owner2")
    intruder = await _user(db_session, "kg_intruder2")
    course = await _course_with_chunks(db_session, owner)

    resp = await client.post(
        f"/api/courses/{course.id}/ontology/build", headers=_auth(intruder)
    )
    assert resp.status_code == 404


# ── 列表与子图 ────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_concepts_and_relations_lists(
    client: AsyncClient, db_session: AsyncSession
):
    user = await _user(db_session, "kg_list")
    course = await _course_with_chunks(db_session, user)
    await _build(db_session, user, course)
    headers = _auth(user)

    concepts = await client.get(
        f"/api/courses/{course.id}/ontology/concepts", headers=headers
    )
    assert concepts.status_code == 200
    cbody = concepts.json()
    assert cbody["total"] > 0
    assert cbody["items"]
    assert cbody["items"][0]["chunk_count"] >= 0

    # 分页切片稳定
    page = await client.get(
        f"/api/courses/{course.id}/ontology/concepts?limit=1&offset=1", headers=headers
    )
    assert len(page.json()["items"]) <= 1

    relations = await client.get(
        f"/api/courses/{course.id}/ontology/relations?status=active", headers=headers
    )
    assert relations.status_code == 200
    rbody = relations.json()
    assert all(item["status"] == "active" for item in rbody["items"])

    # 非法的 status 值被 Query 约束挡掉
    bad = await client.get(
        f"/api/courses/{course.id}/ontology/relations?status=bogus", headers=headers
    )
    assert bad.status_code == 422


@pytest.mark.asyncio
async def test_overview_reports_running_status_during_rebuild(
    client: AsyncClient, db_session: AsyncSession
):
    """重建期间 status 必须是未终态构建的状态，否则前端会立刻停止轮询。"""
    user = await _user(db_session, "kg_rebuild")
    course = await _course_with_chunks(db_session, user)
    await _build(db_session, user, course)
    headers = _auth(user)

    before = (await client.get(f"/api/courses/{course.id}/ontology", headers=headers)).json()
    assert before["built"] is True
    assert before["status"] == "succeeded"

    # 登记一次新构建（pending），但还不跑
    await course_ontology_service.create_build(db_session, user, course)

    during = (await client.get(f"/api/courses/{course.id}/ontology", headers=headers)).json()
    assert during["built"] is True  # 上一版图谱仍可用
    assert during["status"] == "pending"  # 但状态要告诉前端「还在跑」


@pytest.mark.asyncio
async def test_subgraph_by_concept_id_and_by_name(
    client: AsyncClient, db_session: AsyncSession
):
    user = await _user(db_session, "kg_sub")
    course = await _course_with_chunks(db_session, user)
    await _build(db_session, user, course)
    headers = _auth(user)

    concepts = (
        await client.get(
            f"/api/courses/{course.id}/ontology/concepts", headers=headers
        )
    ).json()["items"]
    seed = concepts[0]
    seed_id = seed["lexicon_id"]
    seed_name = seed["name"]

    by_id = await client.get(
        f"/api/courses/{course.id}/ontology/subgraph?concepts={seed_id}&hops=2",
        headers=headers,
    )
    assert by_id.status_code == 200
    body = by_id.json()
    assert seed_id in body["seeds"]
    assert body["nodes"][0]["role"] == "seed"

    by_name = await client.get(
        f"/api/courses/{course.id}/ontology/subgraph?query={seed_name}",
        headers=headers,
    )
    assert by_name.status_code == 200
    assert by_name.json()["nodes"]


@pytest.mark.asyncio
async def test_subgraph_without_seed_is_validation_error(
    client: AsyncClient, db_session: AsyncSession
):
    user = await _user(db_session, "kg_noseed")
    course = await _course_with_chunks(db_session, user)
    resp = await client.get(
        f"/api/courses/{course.id}/ontology/subgraph", headers=_auth(user)
    )
    assert resp.status_code == 422

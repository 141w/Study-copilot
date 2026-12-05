import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_health_check(client: AsyncClient):
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"


@pytest.mark.asyncio
async def test_root(client: AsyncClient):
    response = await client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert "name" in data
    assert "version" in data


@pytest.mark.asyncio
async def test_health_chunk_count_mismatch_degrades(client, db_session):
    """§13.3-6：ready 文档行数 != chunk_count 时 /health 必须 degraded。"""
    from app.db import Document, DocumentChunk, User

    user = User(id="health-user", username="healthu", email="h@t.com", password_hash="x" * 60)
    doc = Document(
        id="health-doc-mismatch",
        user_id=user.id,
        filename="mismatch.pdf",
        file_path="/tmp/mismatch.pdf",
        status="ready",
        chunk_count=5,  # 声称 5 段
    )
    db_session.add_all(
        [
            user,
            doc,
            DocumentChunk(
                id="health-chunk-1",
                document_id=doc.id,
                content="only one",
                chunk_index=0,
                chunk_metadata={},
            ),
        ]
    )
    await db_session.commit()

    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "degraded"
    assert data["checks"]["chunk_count_sync"].startswith("mismatch")


@pytest.mark.asyncio
async def test_health_chunk_count_match_stays_healthy(client, db_session):
    from app.db import Document, DocumentChunk, User

    user = User(id="health-user-ok", username="healthok", email="ho@t.com", password_hash="x" * 60)
    doc = Document(
        id="health-doc-ok",
        user_id=user.id,
        filename="ok.pdf",
        file_path="/tmp/ok.pdf",
        status="ready",
        chunk_count=1,
    )
    db_session.add_all(
        [
            user,
            doc,
            DocumentChunk(
                id="health-chunk-ok",
                document_id=doc.id,
                content="one",
                chunk_index=0,
                chunk_metadata={},
            ),
        ]
    )
    await db_session.commit()

    response = await client.get("/health")
    data = response.json()
    assert data["status"] == "healthy"
    assert data["checks"]["chunk_count_sync"] == "ok"


@pytest.mark.asyncio
async def test_health_mirror_rows_verified_against_exp_chunks(client, db_session):
    """镜像行（vectorstore_path='exp_netqa:<id>'）按 exp_netqa_chunks 校验，而非 document_chunks。

    镜像行本身在 document_chunks 里没有行，不应被判为丢切片；但实验表行数对不上时仍须报警。
    """
    from sqlalchemy import text as sa_text

    from app.db import Document, User
    from app.experimental.netqa.models import ExpNetqaChunk

    user = User(id="health-user-mirror", username="healthmirror", email="hm@t.com", password_hash="x" * 60)
    doc = Document(
        id="health-doc-mirror",
        user_id=user.id,
        filename="mirror.pdf",
        file_path="exp_netqa://netqa_v2_ed8/exp-mirror",
        status="ready",
        chunk_count=2,
        vectorstore_path="exp_netqa:exp-mirror",
    )
    chunks = [
        ExpNetqaChunk(
            id=f"mirror-c{i}", document_id="exp-mirror", unit_type="slide", unit_ordinal=i + 1, seq=0,
            content="c", token_count=1, unit_char_start=0, unit_char_end=1,
            content_hash=f"mirror-h{i}", chunking_policy="page_aware", metadata_={},
        )
        for i in range(2)
    ]
    db_session.add_all([user, doc, *chunks])
    await db_session.commit()

    data = (await client.get("/health")).json()
    assert data["status"] == "healthy"
    assert data["checks"]["chunk_count_sync"] == "ok"

    await db_session.execute(sa_text("UPDATE documents SET chunk_count = 3 WHERE id = 'health-doc-mirror'"))
    await db_session.commit()
    data = (await client.get("/health")).json()
    assert data["status"] == "degraded"
    assert data["checks"]["chunk_count_sync"] == "mismatch:1 (mirror:1)"

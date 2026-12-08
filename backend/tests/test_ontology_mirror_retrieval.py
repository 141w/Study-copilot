"""Product retrieval bridge for NetQA mirror documents."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rag_engine import rag_engine
from app.db import Document, User


async def _seed(db: AsyncSession) -> tuple[str, str]:
    user = User(
        id="mirror-user", username="mirror-user", email="mirror@test.local", password_hash="x" * 60
    )
    db.add(user)
    await db.commit()
    product = Document(
        id="product-doc",
        user_id=user.id,
        filename="product.pdf",
        file_path="/tmp/product.pdf",
        status="ready",
        vectorstore_path=None,
    )
    mirror = Document(
        id="mirror-doc",
        user_id=user.id,
        filename="network.pdf",
        file_path="exp_netqa://netqa_v2_ed8/exp-doc",
        status="ready",
        vectorstore_path="exp_netqa:exp-doc",
    )
    db.add_all([product, mirror])
    await db.commit()
    return product.id, mirror.id


async def test_retrieve_combines_product_and_scoped_mirror_hits(db_session: AsyncSession) -> None:
    product_id, mirror_id = await _seed(db_session)
    store = SimpleNamespace(
        search=AsyncMock(
            return_value=[
                {
                    "chunk": {"id": "p1", "document_id": product_id, "text": "product"},
                    "relevance": 0.8,
                }
            ]
        )
    )
    mirror_search = AsyncMock(
        return_value={
            "hits": [
                {
                    "id": "m1",
                    "document_id": "exp-doc",
                    "content": "mirror",
                    "score": 0.4,
                    "locator": {"page": "3"},
                }
            ]
        }
    )
    with (
        patch("app.db.database.AsyncSessionLocal", return_value=db_session),
        patch.object(rag_engine, "_get_pg_vector_store", return_value=store),
        patch.object(rag_engine, "_ensure_reranker", return_value=None),
        patch("app.experimental.netqa.retrieval.search", new=mirror_search),
    ):
        results = await rag_engine.retrieve([product_id, mirror_id], "TCP", top_k=5)
    assert {row["chunk"]["id"] for row in results} == {"p1", "m1"}
    mirror = next(row for row in results if row["chunk"]["id"] == "m1")
    assert mirror["chunk"]["document_id"] == mirror_id
    assert mirror["retrieval_type"] == "netqa_mirror"
    assert mirror_search.await_args.kwargs["document_ids"] == ["exp-doc"]


async def test_retrieve_skips_mirror_search_for_normal_documents(db_session: AsyncSession) -> None:
    product_id, _ = await _seed(db_session)
    store = SimpleNamespace(search=AsyncMock(return_value=[]))
    with (
        patch("app.db.database.AsyncSessionLocal", return_value=db_session),
        patch.object(rag_engine, "_get_pg_vector_store", return_value=store),
        patch("app.experimental.netqa.retrieval.search", new=AsyncMock()) as mirror_search,
    ):
        await rag_engine.retrieve([product_id], "TCP", top_k=5)
    mirror_search.assert_not_awaited()

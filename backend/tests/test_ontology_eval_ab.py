"""Ontology A/B evaluation reuses the scaffold engine and reports hit metrics."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from sqlalchemy.ext.asyncio import AsyncSession

from app.db import Document, User
from app.ontology.scaffold_engine import ScaffoldResult
from app.services import eval_service


async def test_eval_full_mode_reports_scaffold_metrics(db_session: AsyncSession) -> None:
    user = User(
        id="eval-user", username="eval-user", email="eval@test.local", password_hash="x" * 60
    )
    doc = Document(
        id="eval-doc", user_id=user.id, filename="a.pdf", file_path="/tmp/a.pdf", status="ready"
    )
    db_session.add_all([user, doc])
    await db_session.commit()
    profile = SimpleNamespace(profile="product_course", scope_id="course-1")
    scaffold = ScaffoldResult(
        core_chunks=[],
        ordered_chunks=[
            {
                "chunk": {"id": "expected-chunk", "document_id": doc.id, "text": "hit"},
                "relevance": 0.9,
            }
        ],
        context_text="context",
        meta={"scaffold_hit": True, "scaffold_concepts": ["PRE"], "matched_concept_coverage": 1.0},
    )
    with (
        patch("app.core.rag_engine.rag_engine.retrieve", new=AsyncMock(return_value=[])),
        patch("app.ontology.profiles.resolve_for_chat", new=AsyncMock(return_value=profile)),
        patch("app.ontology.scaffold_engine.enrich_context", new=AsyncMock(return_value=scaffold)),
    ):
        result = await eval_service.run_retrieval_eval(
            db_session,
            user,
            [doc.id],
            ["问题"],
            expected=[["expected-chunk"]],
            course_space_id="course-1",
            ontology_mode="full",
        )
    assert result["meta"]["hit_rate@5"] == 1.0
    assert result["meta"]["scaffold_hit_rate"] == 1.0
    assert result["meta"]["matched_concept_coverage"] == 1.0
    assert result["results"][0]["scaffold_concepts"] == ["PRE"]


async def test_eval_separates_strict_top5_from_full_context(db_session: AsyncSession) -> None:
    user = User(
        id="eval-strict-user",
        username="eval-strict-user",
        email="eval-strict@test.local",
        password_hash="x" * 60,
    )
    doc = Document(
        id="eval-strict-doc",
        user_id=user.id,
        filename="strict.pdf",
        file_path="/tmp/strict.pdf",
        status="ready",
    )
    db_session.add_all([user, doc])
    await db_session.commit()
    profile = SimpleNamespace(
        profile="product_course", scope_id="course-1", inferred_scope_id="course-1"
    )
    ordered = [
        {"chunk": {"id": f"miss-{index}", "document_id": doc.id, "text": "miss"}}
        for index in range(5)
    ]
    ordered.append(
        {"chunk": {"id": "expected-chunk", "document_id": doc.id, "text": "hit"}}
    )
    scaffold = ScaffoldResult(
        core_chunks=[],
        ordered_chunks=ordered,
        context_text="context",
        meta={"scaffold_hit": True, "matched_concept_coverage": 1.0},
    )
    with (
        patch("app.core.rag_engine.rag_engine.retrieve", new=AsyncMock(return_value=[])),
        patch("app.ontology.profiles.resolve_for_chat", new=AsyncMock(return_value=profile)),
        patch("app.ontology.scaffold_engine.enrich_context", new=AsyncMock(return_value=scaffold)),
    ):
        result = await eval_service.run_retrieval_eval(
            db_session,
            user,
            [doc.id],
            ["问题"],
            expected=[["expected-chunk"]],
            course_space_id="course-1",
            ontology_mode="full",
        )

    row = result["results"][0]
    assert row["hit@5"] is False
    assert row["context_hit@5"] is True
    assert row["context_recall@5"] == 1.0
    assert len(row["strict_top"]) == 5
    assert row["context_chunk_count"] == 6
    assert result["meta"]["context_hit_rate@5"] == 1.0

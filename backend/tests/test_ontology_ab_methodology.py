"""Methodology regressions: context naming, budget control, concept gold isolation."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import Document, User
from app.ontology.scaffold_engine import ScaffoldResult
from app.services import eval_service
from scripts.run_ontology_ab import NUMERIC_METRICS, PAIR_RECALL5, _subset_metrics
from scripts.snapshot_ontology_baseline import (
    Question,
    _concept_eval_inputs,
    _derive_expected,
    _experimental_eval,
)


@pytest.mark.asyncio
async def test_context_names_and_concept_coverage_accept_non_representative_chunk(
    db_session: AsyncSession,
) -> None:
    user = User(id="method-user", username="method-user", email="method@test.local", password_hash="x" * 60)
    doc = Document(
        id="method-doc", user_id=user.id, filename="method.pdf", file_path="/tmp/method.pdf", status="ready"
    )
    db_session.add_all([user, doc])
    await db_session.commit()
    profile = SimpleNamespace(profile="product_course", scope_id="course", inferred_scope_id="course")
    ordered = [
        {"chunk": {"id": f"miss-{i}", "document_id": doc.id, "text": "miss"}}
        for i in range(5)
    ] + [{"chunk": {"id": "alternate", "document_id": doc.id, "text": "hit"}}]
    scaffold = ScaffoldResult(
        core_chunks=[], ordered_chunks=ordered, context_text="context",
        meta={"scaffold_hit": True, "matched_concept_coverage": 1.0},
    )
    with (
        patch("app.core.rag_engine.rag_engine.retrieve", new=AsyncMock(return_value=[])),
        patch("app.ontology.profiles.resolve_for_chat", new=AsyncMock(return_value=profile)),
        patch("app.ontology.scaffold_engine.enrich_context", new=AsyncMock(return_value=scaffold)),
    ):
        result = await eval_service.run_retrieval_eval(
            db_session, user, [doc.id], ["question"], expected=[["representative"]],
            course_space_id="course", ontology_mode="full",
            expected_concepts=[["C1"]], chunk_concepts={"alternate": {"C1"}},
        )
    row = result["results"][0]
    assert row["hit@5"] is False
    assert row["context_hit"] is False
    assert row["concept_coverage@5"] == 0.0
    assert row["context_concept_coverage"] == 1.0
    assert result["meta"]["context_hit"] == 0.0
    assert result["meta"]["context_concept_coverage"] == 1.0
    # Legacy aliases may remain for API clients; reports use the canonical names above.


@pytest.mark.asyncio
async def test_hybrid_top10_uses_same_retrieval_without_changing_strict_or_context_top5(
    db_session: AsyncSession,
) -> None:
    user = User(id="budget-user", username="budget-user", email="budget@test.local", password_hash="x" * 60)
    doc = Document(
        id="budget-doc", user_id=user.id, filename="budget.pdf", file_path="/tmp/budget.pdf", status="ready"
    )
    db_session.add_all([user, doc])
    await db_session.commit()
    hits = [
        {"chunk_id": f"chunk-{i}", "document_id": doc.id, "text": "text"}
        for i in range(10)
    ]
    retrieve = AsyncMock(return_value=hits)
    with patch("app.core.rag_engine.rag_engine.retrieve", new=retrieve):
        result = await eval_service.run_retrieval_eval(
            db_session, user, [doc.id], ["question"], expected=[["chunk-9"]],
            expected_concepts=[["C1"]], chunk_concepts={"chunk-9": {"C1"}}, baseline_top_k=10,
            retrieval_config={"embedding_top_k": 5, "rerank_top_k": 5},
        )
    retrieve.assert_awaited_once()
    assert retrieve.await_args.kwargs["top_k"] == 10
    assert retrieve.await_args.kwargs["retrieval_config"]["embedding_top_k"] == 10
    assert retrieve.await_args.kwargs["retrieval_config"]["rerank_top_k"] == 10
    row = result["results"][0]
    assert row["hit@5"] is False and row["context_hit"] is False
    assert len(row["strict_top"]) == len(row["top"]) == 5
    assert len(row["baseline_top"]) == 10
    assert result["meta"]["hybrid_top10_hit_rate@10"] == 1.0
    assert result["meta"]["hybrid_top10_concept_coverage@10"] == 1.0
    assert result["meta"]["hybrid_top10_avg_tokens"] > result["meta"]["avg_context_tokens"]


@pytest.mark.asyncio
async def test_contrast_gold_does_not_leak_into_target_expected_ids() -> None:
    label_result = MagicMock()
    label_result.mappings.return_value.all.return_value = [
        {"lexicon_id": "T1", "chunk_id": "target-a", "weight": 0.9},
        {"lexicon_id": "T1", "chunk_id": "target-b", "weight": 0.8},
        {"lexicon_id": "T2", "chunk_id": "target-c", "weight": 0.7},
        {"lexicon_id": "X1", "chunk_id": "contrast-only", "weight": 1.0},
        {"lexicon_id": "X2", "chunk_id": "target-a", "weight": 1.0},
    ]
    name_result = MagicMock()
    name_result.all.return_value = [("X1", "alias one"), ("X2", "alias two")]
    db = AsyncMock()
    db.execute.side_effect = [name_result, label_result]
    question = Question(
        id="q", subset="C", query="compare", target_concepts=("T1", "T2"), expected=None,
        contrast_pairs=(("alias one", "alias two"),),
    )
    expected, derivation = await _derive_expected(
        db, (question,), source="ontology_chunk_concepts", course_id="course", build_id="build"
    )
    assert expected == [["target-a", "target-c"]]
    item = derivation["questions"][0]
    assert item["contrast_to_chunk"] == {"X1": "contrast-only", "X2": "target-a"}
    assert item["contrast_target_chunk_overlap"] == ["target-a"]
    assert item["concept_to_chunks"]["T1"] == ["target-a", "target-b"]
    concepts, chunk_concepts = _concept_eval_inputs(derivation)
    assert concepts == [["T1", "T2"]]
    assert chunk_concepts["target-b"] == {"T1"}


@pytest.mark.asyncio
async def test_experimental_baseline_reports_top10_and_concept_coverage() -> None:
    db = AsyncMock()
    corpus_result = MagicMock()
    corpus_result.one.return_value = (1, 10)
    db.execute.return_value = corpus_result
    hits = [{"id": f"chunk-{i}", "document_id": "doc", "score": 1.0} for i in range(10)]
    question = Question(id="q", subset="A", query="question", target_concepts=("C1",), expected=None)
    derivation = {"questions": [{
        "question_id": "q", "gold_concepts": ["C1"],
        "concept_to_chunks": {"C1": ["chunk-0", "chunk-9"]},
    }]}
    with (
        patch("app.core.pgvector_store._get_fts_config", new=AsyncMock(return_value="zh")),
        patch("app.experimental.netqa.retrieval.search", new=AsyncMock(return_value={"hits": hits})) as search,
    ):
        result = await _experimental_eval(
            db, course_id="course", questions=(question,), expected=[["chunk-0"]], derivation=derivation
        )
    assert search.await_args.kwargs["top_k"] == 10
    assert result["results"][0]["hit@5"] == 1.0
    assert result["metrics"]["Hybrid Top-10 Hit@10"] == 1.0
    assert result["metrics"]["Hybrid Top-10 Concept Coverage@10"] == 1.0
    assert result["metrics"]["Context Hit"] == 1.0


def test_top10_metric_keys_use_at10_suffix() -> None:
    key = "hybrid_top10_" + "recall" + "@10"
    wrong = "hybrid_top10_" + "recall" + "@5"
    assert key in NUMERIC_METRICS
    assert wrong not in NUMERIC_METRICS


def test_contrast_pair_metric_uses_pair_gold_not_target_gold() -> None:
    question = Question(
        id="q", subset="C", query="compare", target_concepts=("T1", "T2"), expected=None,
        contrast_pairs=(("one", "two"),),
    )
    row = {
        "hit@1": False, "hit@5": False, "recall@5": 0.0, "mrr@5": 0.0,
        "context_hit": False, "context_recall": 0.0, "context_mrr": 0.0,
        "concept_coverage@5": 0.0, "context_concept_coverage": 0.0,
        "context_chunk_count": 2, "context_token_estimate": 10,
        "ontology_latency_ms": 0.0, "scaffold_hit": False, "latency_ms": 1.0,
        "strict_top": [{"chunk_id": "target-a"}, {"chunk_id": "target-c"}],
        "top": [{"chunk_id": "target-a"}, {"chunk_id": "target-c"}],
    }
    derivation = [{
        "question_id": "q", "concept_to_chunk": {"T1": "target-a", "T2": "target-c"},
        "contrast_to_chunk": {"X1": "pair-a", "X2": "pair-b"},
    }]
    metrics = _subset_metrics([(question, row)], "C", derivation)
    assert metrics[PAIR_RECALL5] == 0.0


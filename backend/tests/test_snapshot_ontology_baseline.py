"""Focused tests for the read-only ontology baseline snapshot CLI."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from scripts.snapshot_ontology_baseline import (
    BaselineError,
    Question,
    _derive_expected,
    load_question_set,
    render_markdown,
    select_standard_questions,
)


def test_load_questions_and_select_twenty_stratified(tmp_path: Path):
    rows = []
    for subset in ("A", "B", "C", "D"):
        for index in range(1, 26):
            rows.append(
                {
                    "id": f"eval:{subset}:{index:02d}",
                    "subset": subset,
                    "query": f"question {subset}-{index}",
                    "expected": [f"chunk-{subset}-{index}"],
                }
            )
    path = tmp_path / "questions.jsonl"
    path.write_text(
        "\n".join(json.dumps(row) for row in rows) + "\n",
        encoding="utf-8",
    )
    question_set = load_question_set(path)
    assert len(question_set.questions) == 100
    assert question_set.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()

    selected = select_standard_questions(question_set)
    assert len(selected.questions) == 20
    assert [question.subset for question in selected.questions] == ["A"] * 5 + ["B"] * 5 + [
        "C"
    ] * 5 + ["D"] * 5
    assert selected.questions[0].id == "eval:A:01"
    assert selected.questions[-1].id == "eval:D:05"


def test_load_question_set_accepts_explicit_expected_and_dedupes(tmp_path: Path):
    path = tmp_path / "questions.json"
    path.write_text(
        json.dumps(
            {
                "questions": [
                    {
                        "id": "q1",
                        "subset": "A",
                        "query": " question ",
                        "expected": [" chunk-1 ", "chunk-1", "chunk-2"],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    loaded = load_question_set(path)
    assert loaded.questions[0].query == "question"
    assert loaded.questions[0].expected == ("chunk-1", "chunk-2")
    assert loaded.questions[0].target_concepts == ()


def test_load_question_set_rejects_rows_without_any_gold_label(tmp_path: Path):
    path = tmp_path / "questions.jsonl"
    path.write_text(json.dumps({"query": "unlabeled"}) + "\n", encoding="utf-8")
    with pytest.raises(BaselineError, match="needs expected IDs or target_concepts"):
        load_question_set(path)


@pytest.mark.asyncio
async def test_derive_expected_uses_first_highest_weight_chunk():
    result = MagicMock()
    result.mappings.return_value.all.return_value = [
        {"lexicon_id": "C1", "chunk_id": "chunk-a", "weight": 0.9},
        {"lexicon_id": "C1", "chunk_id": "chunk-b", "weight": 0.8},
        {"lexicon_id": "C2", "chunk_id": "chunk-c", "weight": 0.7},
    ]
    db = AsyncMock()
    db.execute.return_value = result
    questions = (
        Question(id="q1", subset="A", query="q", target_concepts=("C1", "C2"), expected=None),
    )

    expected, derivation = await _derive_expected(
        db, questions, source="ontology_chunk_concepts", course_id="course", build_id="build"
    )

    assert expected == [["chunk-a", "chunk-c"]]
    assert derivation["questions"][0]["concept_to_chunk"] == {
        "C1": "chunk-a",
        "C2": "chunk-c",
    }


@pytest.mark.asyncio
async def test_derive_expected_rejects_missing_concept_labels():
    result = MagicMock()
    result.mappings.return_value.all.return_value = []
    db = AsyncMock()
    db.execute.return_value = result
    questions = (Question(id="q1", subset="A", query="q", target_concepts=("C1",), expected=None),)

    with pytest.raises(BaselineError, match="without ontology_chunk_concepts labels"):
        await _derive_expected(
            db, questions, source="ontology_chunk_concepts", course_id="course", build_id="build"
        )


def _report() -> dict:
    metrics = {
        "hit@1": 1.0,
        "hit@5": 1.0,
        "recall@5": 0.5,
        "mrr@5": 1.0,
        "avg_latency_ms": 12.5,
        "p95_latency_ms": 18.0,
    }
    result = {"question": "what | why", "hit@1": True, "hit@5": True, "recall@5": 0.5, "mrr@5": 1.0}
    return {
        "generated_at": "2026-12-08T09:00:00+00:00",
        "mode": "P-Base",
        "top_k": 5,
        "temperature": 0.0,
        "groups": {
            "Group-Pub": {
                "course": {
                    "id": "pub",
                    "name": "Public course",
                    "ontology_engine": "netqa_v2_ed8",
                    "is_public_course": True,
                },
                "document_ids": [],
                "chunk_count": 0,
                "doc_set_hash": "empty",
            },
            "Group-Std": {
                "course": {
                    "id": "std",
                    "name": "Standard course",
                    "ontology_engine": "standard",
                    "is_public_course": False,
                },
                "document_ids": ["doc-1"],
                "chunk_count": 3,
                "doc_set_hash": "hash",
            },
        },
        "question_sets": {
            "Group-Pub": {
                "path": "/pub.jsonl",
                "n_questions": 100,
                "selection": "all",
                "sha256": "a",
            },
            "Group-Std": {
                "path": "/std.jsonl",
                "n_questions": 20,
                "selection": "A-D x5",
                "sha256": "b",
            },
        },
        "product_eval": {
            "Group-Pub": {
                "status": "unavailable",
                "reason": "no ready product document_chunks",
                "metrics": None,
                "results": [],
            },
            "Group-Std": {
                "status": "ok",
                "fts_config": "zh",
                "metrics": metrics,
                "results": [result],
            },
        },
        "experimental_baseline": {
            "Group-Pub": {
                "status": "ok",
                "fts_config": "zh",
                "metrics": metrics,
                "results": [result],
                "corpus_version": "netqa_v2_ed8",
                "mode": "hybrid",
            }
        },
    }


def test_render_markdown_distinguishes_unavailable_product_and_experimental():
    markdown = render_markdown(_report())
    assert "Group-Pub" in markdown
    assert "unavailable (no ready product document_chunks)" in markdown
    assert "Group-Pub Experimental Baseline" in markdown
    assert "netqa_v2_ed8" in markdown
    assert "what \\| why" in markdown

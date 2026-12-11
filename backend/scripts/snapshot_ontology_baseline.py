#!/usr/bin/env python3
"""Capture Phase 0 P-Base product and experimental retrieval baselines.

The script performs SELECT queries plus read-only retrieval calls. It never builds
an ontology, changes application data, or writes the frozen Net-Eval artifacts.

Group-Pub keeps two honest views:
* product_eval: the current product document_chunks path; unavailable if empty.
* experimental_baseline: the existing exp_netqa_* hybrid path for netqa_v2_ed8.

Group-Std selects A/B/C/D five questions each from the frozen Net-Eval file and
derives expected chunk IDs from ontology_chunk_concepts. Group-Pub experimental
labels use exp_netqa_chunk_concepts. For each target concept, the representative is
the highest-weight chunk; ties break by chunk_id ascending. Missing concepts fail
the run instead of producing invented or partial gold labels.

Run from backend/:
    python scripts/snapshot_ontology_baseline.py --std-course-id <course-space-id>

Question sets may be JSONL or a JSON array (or {"questions": [...]}). Each item
needs question/query and either expected document/chunk IDs or target_concepts.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import sys
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

# Support both python scripts/... and python -m scripts....
_BACKEND_ROOT = Path(__file__).resolve().parents[1]
_REPO_ROOT = _BACKEND_ROOT.parent
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from app.db import AsyncSessionLocal, CourseSpace, User, engine  # noqa: E402
from app.services.config_service import get_retrieval_config  # noqa: E402
from app.services.course_ontology_service import (  # noqa: E402
    doc_set_hash,
    latest_build,
    list_course_chunks,
)
from app.services.eval_service import run_retrieval_eval  # noqa: E402
from evaluation.harness import hit_rate_at_k, mrr_at_k, recall_at_k  # noqa: E402

engine.echo = False

DEFAULT_PUB_COURSE_ID = "64dbadcb-f45a-41f7-9af5-2308bb1da3f7"
DEFAULT_QUESTIONS = (
    _REPO_ROOT
    / "graduation-design"
    / "netqa_corpus"
    / "_derived"
    / "netqa_eval_v1"
    / "questions.jsonl"
)
DEFAULT_OUTPUT_DIR = _BACKEND_ROOT / "evaluation" / "results"
EXPERIMENTAL_CORPUS_VERSION = "netqa_v2_ed8"
TOP_K = 5
HYBRID_BASELINE_TOP_K = 10
TEMPERATURE = 0.0
METRIC_KEYS = (
    "hit@1", "hit@5", "recall@5", "mrr@5",
    "Context Hit", "Context Recall", "Context MRR", "Concept Coverage@5",
    "Context Concept Coverage", "Hybrid Top-10 Hit@10", "Hybrid Top-10 Recall@10",
    "Hybrid Top-10 MRR@10", "Hybrid Top-10 Concept Coverage@10", "Hybrid Top-10 Avg Tokens",
    "avg_latency_ms", "p95_latency_ms",
)


class BaselineError(Exception):
    """A baseline cannot be produced from the supplied course/question set."""


@dataclass(frozen=True)
class Question:
    id: str | None
    subset: str | None
    query: str
    target_concepts: tuple[str, ...]
    expected: tuple[str, ...] | None
    prerequisite_concepts: tuple[str, ...] = ()
    contrast_pairs: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class QuestionSet:
    path: Path
    sha256: str
    questions: tuple[Question, ...]


def load_question_set(path: Path) -> QuestionSet:
    """Load questions without inferring labels that are absent from the source."""
    path = path.expanduser().resolve()
    if not path.is_file():
        raise BaselineError(f"question set not found: {path}")
    raw = path.read_bytes()
    items: Any
    try:
        if path.suffix.lower() == ".jsonl":
            items = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
        elif path.suffix.lower() == ".json":
            payload = json.loads(raw.decode("utf-8"))
            items = payload.get("questions") if isinstance(payload, dict) else payload
        else:
            raise BaselineError(f"question set must be .json or .jsonl: {path}")
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BaselineError(f"invalid question set {path}: {exc}") from exc
    if not isinstance(items, list) or not items:
        raise BaselineError(f"question set must contain a non-empty list: {path}")

    questions: list[Question] = []
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise BaselineError(f"question #{index} must be an object: {path}")
        query = item.get("question") or item.get("query")
        if not isinstance(query, str) or not query.strip():
            raise BaselineError(f"question #{index} is missing a non-empty question/query: {path}")
        targets = item.get("target_concepts", [])
        if not isinstance(targets, list) or any(
            not isinstance(concept, str) or not concept.strip() for concept in targets
        ):
            raise BaselineError(f"question #{index} has invalid target_concepts: {path}")
        prerequisites = item.get("prerequisite_gold_concepts", [])
        if not isinstance(prerequisites, list) or any(
            not isinstance(concept, str) or not concept.strip() for concept in prerequisites
        ):
            raise BaselineError(f"question #{index} has invalid prerequisite_gold_concepts: {path}")
        raw_pairs = item.get("contrast_gold_pairs", [])
        if not isinstance(raw_pairs, list) or any(
            not isinstance(pair, list)
            or len(pair) != 2
            or any(not isinstance(name, str) or not name.strip() for name in pair)
            for pair in raw_pairs
        ):
            raise BaselineError(f"question #{index} has invalid contrast_gold_pairs: {path}")
        labels = item.get("expected")
        if labels is not None and (
            not isinstance(labels, list)
            or not labels
            or any(not isinstance(label, str) or not label.strip() for label in labels)
        ):
            raise BaselineError(f"question #{index} has invalid expected IDs: {path}")
        if not targets and not labels and not prerequisites and not raw_pairs:
            raise BaselineError(
                f"question #{index} needs expected IDs or target_concepts; "
                f"concept-only Net-Eval rows are accepted through target_concepts: {path}"
            )
        subset = item.get("subset")
        question_id = item.get("id")
        questions.append(
            Question(
                id=str(question_id) if question_id else None,
                subset=str(subset) if subset else None,
                query=query.strip(),
                target_concepts=tuple(dict.fromkeys(c.strip() for c in targets)),
                expected=tuple(dict.fromkeys(label.strip() for label in labels))
                if labels is not None
                else None,
                prerequisite_concepts=tuple(
                    dict.fromkeys(concept.strip() for concept in prerequisites)
                ),
                contrast_pairs=tuple(
                    (pair[0].strip(), pair[1].strip()) for pair in raw_pairs
                ),
            )
        )
    return QuestionSet(
        path=path, sha256=hashlib.sha256(raw).hexdigest(), questions=tuple(questions)
    )


def select_standard_questions(question_set: QuestionSet) -> QuestionSet:
    """Select five questions from each frozen subset A/B/C/D, preserving file order."""
    selected: list[Question] = []
    for subset in ("A", "B", "C", "D"):
        matches = [question for question in question_set.questions if question.subset == subset]
        if len(matches) < 5:
            raise BaselineError(
                f"standard question set needs at least 5 questions in subset {subset}: "
                f"{question_set.path}"
            )
        selected.extend(matches[:5])
    return QuestionSet(
        path=question_set.path,
        sha256=question_set.sha256,
        questions=tuple(selected),
    )


def _question_set_meta(question_set: QuestionSet, selection: str) -> dict[str, Any]:
    return {
        "path": str(question_set.path),
        "sha256": question_set.sha256,
        "n_questions": len(question_set.questions),
        "selection": selection,
    }


async def _load_group(
    db: AsyncSession, *, group: str, course_id: str, standard: bool
) -> dict[str, Any]:
    course = await db.get(CourseSpace, course_id)
    if course is None:
        raise BaselineError(f"{group} course not found: {course_id}")
    if standard and course.ontology_engine != "standard":
        raise BaselineError(
            f"{group} course {course_id} is not a standard course "
            f"(ontology_engine={course.ontology_engine!r})"
        )
    if not standard and (
        not course.is_public_course or course.ontology_engine != EXPERIMENTAL_CORPUS_VERSION
    ):
        raise BaselineError(
            f"Group-Pub course {course_id} must be public with "
            f"ontology_engine='{EXPERIMENTAL_CORPUS_VERSION}'"
        )
    user = await db.get(User, course.user_id)
    if user is None:
        raise BaselineError(f"{group} course owner not found: {course.user_id}")
    chunks, _ = await list_course_chunks(db, user, course)
    document_ids = sorted({chunk.document_id for chunk in chunks})
    build = await latest_build(db, course.id, status="succeeded")
    if standard:
        if build is None:
            raise BaselineError(f"Group-Std course has no succeeded ontology build: {course_id}")
        if not document_ids:
            raise BaselineError(f"Group-Std course has no ready leaf chunks: {course_id}")
        if build.doc_set_hash != doc_set_hash(chunks):
            raise BaselineError(
                f"Group-Std ontology build is stale for course {course_id}; "
                "rebuild before capturing the baseline"
            )
    return {
        "course": {
            "id": course.id,
            "name": course.name,
            "ontology_engine": course.ontology_engine,
            "is_public_course": course.is_public_course,
            "owner_user_id": course.user_id,
        },
        "user": user,
        "document_ids": document_ids,
        "chunk_count": len(chunks),
        "doc_set_hash": doc_set_hash(chunks),
        "build": build,
    }


async def _derive_expected(
    db: AsyncSession,
    questions: tuple[Question, ...],
    *,
    source: str,
    course_id: str | None = None,
    build_id: str | None = None,
) -> tuple[list[list[str]], dict[str, Any]]:
    """Resolve target/prerequisite concepts; contrast gold is scored separately."""
    contrast_names = sorted(
        {name for question in questions for pair in question.contrast_pairs for name in pair}
    )
    name_to_id: dict[str, str] = {}
    if contrast_names:
        if source == "ontology_chunk_concepts":
            name_rows = (
                await db.execute(
                    text(
                        "SELECT lexicon_id, name FROM ontology_concepts "
                        "WHERE course_space_id = :course_id AND build_id = :build_id"
                    ),
                    {"course_id": course_id, "build_id": build_id},
                )
            ).all()
        else:
            name_rows = (
                await db.execute(
                    text("SELECT id, name FROM exp_netqa_concepts WHERE status = 'active'")
                )
            ).all()
        name_to_id = {name: concept_id for concept_id, name in name_rows}
        missing_names = [name for name in contrast_names if name not in name_to_id]
        if missing_names:
            raise BaselineError(f"contrast gold names missing from {source}: {missing_names}")
    concept_ids = sorted(
        {
            concept
            for question in questions
            for concept in (
                *question.target_concepts,
                *question.prerequisite_concepts,
            )
        }
        | {
            name_to_id[name]
            for question in questions
            for pair in question.contrast_pairs
            for name in pair
        }
    )
    best: dict[str, str] = {}
    concept_to_chunks: dict[str, list[str]] = {}
    if concept_ids:
        if source == "ontology_chunk_concepts":
            if course_id is None or build_id is None:
                raise BaselineError("ontology label derivation needs course_id and build_id")
            sql = """
                SELECT lexicon_id, chunk_id, weight
                FROM ontology_chunk_concepts
                WHERE course_space_id = :course_id AND build_id = :build_id
                  AND lexicon_id = ANY(:concept_ids)
                ORDER BY lexicon_id, weight DESC, chunk_id ASC
            """
            params = {"course_id": course_id, "build_id": build_id, "concept_ids": concept_ids}
            concept_column = "lexicon_id"
        elif source == "exp_netqa_chunk_concepts":
            sql = """
                SELECT cc.concept_id, cc.chunk_id, cc.weight
                FROM exp_netqa_chunk_concepts cc
                JOIN exp_netqa_chunks c ON c.id = cc.chunk_id
                JOIN exp_netqa_documents d ON d.id = c.document_id
                WHERE d.corpus_version = :corpus_version
                  AND cc.concept_id = ANY(:concept_ids)
                ORDER BY cc.concept_id, cc.weight DESC, cc.chunk_id ASC
            """
            params = {"corpus_version": EXPERIMENTAL_CORPUS_VERSION, "concept_ids": concept_ids}
            concept_column = "concept_id"
        else:
            raise BaselineError(f"unsupported label source: {source}")
        rows = (await db.execute(text(sql), params)).mappings().all()
        for row in rows:
            best.setdefault(row[concept_column], row["chunk_id"])
            concept_to_chunks.setdefault(row[concept_column], []).append(row["chunk_id"])

    expected: list[list[str]] = []
    derivations: list[dict[str, Any]] = []
    for question in questions:
        if question.expected is not None:
            labels = list(question.expected)
            concept_to_chunk: dict[str, str] = {}
            missing: list[str] = []
            method = "explicit_expected"
        else:
            gold_concepts = list(
                dict.fromkeys((*question.target_concepts, *question.prerequisite_concepts))
            )
            missing = [concept for concept in gold_concepts if concept not in best]
            if missing:
                raise BaselineError(
                    f"question {question.id or question.query[:30]!r} has target concepts "
                    f"without {source} labels: {missing}"
                )
            concept_to_chunk = {concept: best[concept] for concept in gold_concepts}
            contrast_to_chunk = {
                name_to_id[name]: best[name_to_id[name]]
                for pair in question.contrast_pairs
                for name in pair
                if name_to_id[name] in best
            }
            labels = list(dict.fromkeys(concept_to_chunk.values()))
            method = "highest_weight_chunk_per_target_or_prerequisite"
        expected.append(labels)
        derivations.append(
            {
                "question_id": question.id,
                "subset": question.subset,
                "method": method,
                "concept_to_chunk": concept_to_chunk,
                "gold_concepts": gold_concepts if question.expected is None else [],
                "concept_to_chunks": {
                    concept: concept_to_chunks[concept]
                    for concept in (gold_concepts if question.expected is None else [])
                    if concept in concept_to_chunks
                },
                "contrast_to_chunk": contrast_to_chunk if question.expected is None else {},
                "contrast_target_chunk_overlap": sorted(
                    set(concept_to_chunk.values()) & set(contrast_to_chunk.values())
                ) if question.expected is None else [],
                "missing_concepts": missing,
                "expected_ids": labels,
            }
        )
    return expected, {
        "source_table": source,
        "course_id": course_id,
        "build_id": build_id,
        "corpus_version": EXPERIMENTAL_CORPUS_VERSION
        if source == "exp_netqa_chunk_concepts"
        else None,
        "selection": "weight DESC, chunk_id ASC",
        "gold_scope": "target_concepts + prerequisite_gold_concepts only; contrast_gold_pairs excluded",
        "questions": derivations,
    }


def _concept_eval_inputs(
    derivation: dict[str, Any],
) -> tuple[list[list[str]], dict[str, set[str]]]:
    """Coverage accepts every annotated chunk, not only each concept's rn=1 ID."""
    expected_concepts: list[list[str]] = []
    chunk_concepts: dict[str, set[str]] = {}
    for item in derivation["questions"]:
        concepts = item.get("gold_concepts", [])
        expected_concepts.append(concepts)
        for concept in concepts:
            for chunk_id in item.get("concept_to_chunks", {}).get(concept, []):
                chunk_concepts.setdefault(chunk_id, set()).add(concept)
    return expected_concepts, chunk_concepts


def _coverage(
    chunk_ids: list[str], concepts: list[str], chunk_concepts: dict[str, set[str]]
) -> float:
    if not concepts:
        return 0.0
    found = {concept for chunk_id in chunk_ids for concept in chunk_concepts.get(chunk_id, set())}
    return len(set(concepts) & found) / len(set(concepts))


def _metrics(scores: list[dict[str, float]], latencies: list[float]) -> dict[str, Any]:
    count = max(len(scores), 1)
    return {
        "hit@1": round(sum(row["hit@1"] for row in scores) / count, 4),
        "hit@5": round(sum(row["hit@5"] for row in scores) / count, 4),
        "recall@5": round(sum(row["recall@5"] for row in scores) / count, 4),
        "mrr@5": round(sum(row["mrr@5"] for row in scores) / count, 4),
        "Context Hit": round(sum(row.get("Context Hit", 0.0) for row in scores) / count, 4),
        "Context Recall": round(sum(row.get("Context Recall", 0.0) for row in scores) / count, 4),
        "Context MRR": round(sum(row.get("Context MRR", 0.0) for row in scores) / count, 4),
        "Concept Coverage@5": round(sum(row.get("Concept Coverage@5", 0.0) for row in scores) / count, 4),
        "Context Concept Coverage": round(sum(row.get("Context Concept Coverage", 0.0) for row in scores) / count, 4),
        "avg_latency_ms": round(sum(latencies) / max(len(latencies), 1), 2),
        "p95_latency_ms": round(sorted(latencies)[max(0, math.ceil(len(latencies) * 0.95) - 1)], 2)
        if latencies
        else 0.0,
    }


async def _product_eval(
    db: AsyncSession,
    *,
    group_meta: dict[str, Any],
    questions: tuple[Question, ...],
    expected: list[list[str]],
    derivation: dict[str, Any],
) -> dict[str, Any]:
    document_ids = group_meta["document_ids"]
    base: dict[str, Any] = {
        "status": "unavailable",
        "course_id": group_meta["course"]["id"],
        "doc_set_hash": group_meta["doc_set_hash"],
        "top_k": TOP_K,
        "temperature": TEMPERATURE,
        "metrics": None,
        "results": [],
        "derivation": derivation,
    }
    if not document_ids:
        base["reason"] = "no ready product document_chunks; run_retrieval_eval has no corpus"
        return base
    from app.core.pgvector_store import _get_fts_config

    user = group_meta["user"]
    retrieval_config = await get_retrieval_config(db, user)
    fts_config = await _get_fts_config(db)
    evaluation = await run_retrieval_eval(
        db,
        user,
        document_ids,
        [question.query for question in questions],
        expected=expected,
        top_k=TOP_K,
        retrieval_config=retrieval_config,
        expected_concepts=_concept_eval_inputs(derivation)[0],
        chunk_concepts=_concept_eval_inputs(derivation)[1],
        baseline_top_k=HYBRID_BASELINE_TOP_K,
    )
    meta = evaluation["meta"]
    base.update(
        {
            "status": "ok",
            "embedding_model": meta.get("embedding_model"),
            "fts_config": fts_config,
            "retrieval_config": retrieval_config,
            "metrics": {
                "hit@1": meta["hit_rate@1"],
                "hit@5": meta["hit_rate@5"],
                "recall@5": meta["recall@5"],
                "mrr@5": meta["mrr@5"],
                "Context Hit": meta["context_hit"],
                "Context Recall": meta["context_recall"],
                "Context MRR": meta["context_mrr"],
                "Concept Coverage@5": meta["concept_coverage@5"],
                "Context Concept Coverage": meta["context_concept_coverage"],
                "Hybrid Top-10 Hit@10": meta["hybrid_top10_hit_rate@10"],
                "Hybrid Top-10 Recall@10": meta["hybrid_top10_recall@10"],
                "Hybrid Top-10 MRR@10": meta["hybrid_top10_mrr@10"],
                "Hybrid Top-10 Concept Coverage@10": meta["hybrid_top10_concept_coverage@10"],
                "Hybrid Top-10 Avg Tokens": meta["hybrid_top10_avg_tokens"],
                "avg_latency_ms": meta["avg_latency_ms"],
                "p95_latency_ms": meta["p95_latency_ms"],
            },
            "results": evaluation["results"],
        }
    )
    return base


async def _experimental_eval(
    db: AsyncSession,
    *,
    course_id: str,
    questions: tuple[Question, ...],
    expected: list[list[str]],
    derivation: dict[str, Any],
) -> dict[str, Any]:
    from app.core.pgvector_store import _get_fts_config
    from app.experimental.netqa.retrieval import search

    fts_config = await _get_fts_config(db)
    corpus = (
        await db.execute(
            text(
                """
                SELECT count(DISTINCT d.id), count(c.id)
                FROM exp_netqa_documents d
                JOIN exp_netqa_chunks c ON c.document_id = d.id
                WHERE d.corpus_version = :corpus_version AND c.embedding IS NOT NULL
                """
            ),
            {"corpus_version": EXPERIMENTAL_CORPUS_VERSION},
        )
    ).one()
    if not corpus[0] or not corpus[1]:
        raise BaselineError(
            f"experimental corpus {EXPERIMENTAL_CORPUS_VERSION} has no embedded chunks"
        )
    results: list[dict[str, Any]] = []
    scores: list[dict[str, float]] = []
    baseline_scores: list[dict[str, float]] = []
    latencies: list[float] = []
    expected_concepts, chunk_concepts = _concept_eval_inputs(derivation)
    for index, (question, labels) in enumerate(zip(questions, expected, strict=True)):
        started = time.perf_counter()
        response = await search(
            question.query,
            mode="hybrid",
            top_k=HYBRID_BASELINE_TOP_K,
            source_type=None,
            corpus_version=EXPERIMENTAL_CORPUS_VERSION,
            session=db,
        )
        latency_ms = (time.perf_counter() - started) * 1000
        hits = response.get("hits", [])
        ranked_ids = [hit["id"] for hit in hits]
        baseline_ids = ranked_ids[:HYBRID_BASELINE_TOP_K]
        strict_ids = ranked_ids[:TOP_K]
        relevant = set(labels)
        row_scores = {
            "hit@1": float(hit_rate_at_k(strict_ids, relevant, 1)),
            "hit@5": float(hit_rate_at_k(strict_ids, relevant, TOP_K)),
            "recall@5": recall_at_k(strict_ids, relevant, TOP_K),
            "mrr@5": mrr_at_k(strict_ids, relevant, TOP_K),
            "Context Hit": float(hit_rate_at_k(ranked_ids, relevant, max(len(ranked_ids), 1))),
            "Context Recall": recall_at_k(ranked_ids, relevant, max(len(ranked_ids), 1)),
            "Context MRR": mrr_at_k(ranked_ids, relevant, max(len(ranked_ids), 1)),
            "Concept Coverage@5": _coverage(strict_ids, expected_concepts[index], chunk_concepts),
            "Context Concept Coverage": _coverage(ranked_ids, expected_concepts[index], chunk_concepts),
        }
        baseline_scores.append({
            "hit@10": float(hit_rate_at_k(baseline_ids, relevant, HYBRID_BASELINE_TOP_K)),
            "recall@5": recall_at_k(baseline_ids, relevant, HYBRID_BASELINE_TOP_K),
            "mrr@10": mrr_at_k(baseline_ids, relevant, HYBRID_BASELINE_TOP_K),
            "concept_coverage": _coverage(baseline_ids, expected_concepts[index], chunk_concepts),
        })
        scores.append(row_scores)
        latencies.append(latency_ms)
        results.append(
            {
                "question_id": question.id,
                "subset": question.subset,
                "question": question.query,
                "expected": labels,
                **row_scores,
                "latency_ms": round(latency_ms, 2),
                "baseline_top": [
                    {"chunk_id": hit.get("id"), "document_id": hit.get("document_id")}
                    for hit in hits[:HYBRID_BASELINE_TOP_K]
                ],
                "top": [
                    {
                        "chunk_id": hit.get("id"),
                        "document_id": hit.get("document_id"),
                        "score": hit.get("score"),
                    }
                    for hit in hits
                ],
            }
        )
    return {
        "status": "ok",
        "course_id": course_id,
        "mode": "hybrid",
        "corpus_version": EXPERIMENTAL_CORPUS_VERSION,
        "corpus_document_count": corpus[0],
        "corpus_chunk_count": corpus[1],
        "source_type": None,
        "exact_search": False,
        "top_k": TOP_K,
        "temperature": TEMPERATURE,
        "fts_config": fts_config,
        "metrics": {
            **_metrics(scores, latencies),
            "Hybrid Top-10 Hit@10": round(sum(row["hit@10"] for row in baseline_scores) / max(len(baseline_scores), 1), 4),
            "Hybrid Top-10 Recall@10": round(sum(row["recall@5"] for row in baseline_scores) / max(len(baseline_scores), 1), 4),
            "Hybrid Top-10 MRR@10": round(sum(row["mrr@10"] for row in baseline_scores) / max(len(baseline_scores), 1), 4),
            "Hybrid Top-10 Concept Coverage@10": round(sum(row["concept_coverage"] for row in baseline_scores) / max(len(baseline_scores), 1), 4),
        },
        "derivation": derivation,
        "results": results,
    }


async def collect_baseline(
    *,
    pub_course_id: str,
    std_course_id: str,
    pub_questions: QuestionSet,
    std_questions: QuestionSet,
) -> dict[str, Any]:
    """Collect both groups without committing or mutating application data."""
    std_questions = select_standard_questions(std_questions)
    async with AsyncSessionLocal() as db:
        pub = await _load_group(db, group="Group-Pub", course_id=pub_course_id, standard=False)
        std = await _load_group(db, group="Group-Std", course_id=std_course_id, standard=True)
        std_expected, std_derivation = await _derive_expected(
            db,
            std_questions.questions,
            source="ontology_chunk_concepts",
            course_id=std_course_id,
            build_id=std["build"].id,
        )
        std_product = await _product_eval(
            db,
            group_meta=std,
            questions=std_questions.questions,
            expected=std_expected,
            derivation=std_derivation,
        )
        pub_product: dict[str, Any]
        if pub["document_ids"] and pub["build"] is not None:
            pub_expected, pub_derivation = await _derive_expected(
                db,
                pub_questions.questions,
                source="ontology_chunk_concepts",
                course_id=pub_course_id,
                build_id=pub["build"].id,
            )
            pub_product = await _product_eval(
                db,
                group_meta=pub,
                questions=pub_questions.questions,
                expected=pub_expected,
                derivation=pub_derivation,
            )
        else:
            reason = (
                "no ready product document_chunks; run_retrieval_eval has no corpus"
                if not pub["document_ids"]
                else "no succeeded product ontology build for expected-ID derivation"
            )
            pub_product = {
                "status": "unavailable",
                "course_id": pub_course_id,
                "doc_set_hash": pub["doc_set_hash"],
                "top_k": TOP_K,
                "temperature": TEMPERATURE,
                "metrics": None,
                "results": [],
                "derivation": None,
                "reason": reason,
            }
        pub_expected_exp, pub_derivation_exp = await _derive_expected(
            db,
            pub_questions.questions,
            source="exp_netqa_chunk_concepts",
        )
        pub_experimental = await _experimental_eval(
            db,
            course_id=pub_course_id,
            questions=pub_questions.questions,
            expected=pub_expected_exp,
            derivation=pub_derivation_exp,
        )
        return {
            "schema_version": 1,
            "generated_at": datetime.now(UTC).isoformat(),
            "mode": "P-Base",
            "temperature": TEMPERATURE,
            "top_k": TOP_K,
            "groups": {
                "Group-Pub": {
                    key: value for key, value in pub.items() if key not in {"user", "build"}
                },
                "Group-Std": {
                    key: value for key, value in std.items() if key not in {"user", "build"}
                },
            },
            "question_sets": {
                "Group-Pub": _question_set_meta(pub_questions, "all questions"),
                "Group-Std": _question_set_meta(
                    std_questions, "first 5 questions from each subset A/B/C/D"
                ),
            },
            "product_eval": {"Group-Pub": pub_product, "Group-Std": std_product},
            "experimental_baseline": {"Group-Pub": pub_experimental},
        }


def _md_cell(value: Any) -> str:
    return str(value).replace("|", chr(92) + "|").replace(chr(10), " ").replace(chr(13), " ")


def _append_eval_markdown(lines: list[str], title: str, evaluation: dict[str, Any]) -> None:
    lines.extend([f"### {title}", ""])
    if evaluation["status"] != "ok":
        lines.extend([f"- Status: unavailable ({evaluation['reason']})", "- Metrics: null", ""])
        return
    lines.append(f"- Status: ok; fts_config: {evaluation.get('fts_config')}")
    lines.extend(["", "| Metric | Value |", "|---|---:|"])
    for key in METRIC_KEYS:
        lines.append(f"| {key} | {evaluation['metrics'].get(key, 'n/a')} |")
    lines.extend(
        [
            "",
            "| # | Question | hit@1 | hit@5 | recall@5 | mrr@5 |",
            "|---:|---|---:|---:|---:|---:|",
        ]
    )
    for index, result in enumerate(evaluation["results"], start=1):
        lines.append(
            "| "
            + " | ".join(
                _md_cell(value)
                for value in (
                    index,
                    result["question"],
                    result["hit@1"],
                    result["hit@5"],
                    result["recall@5"],
                    result["mrr@5"],
                )
            )
            + " |"
        )
    lines.append("")


def render_markdown(report: dict[str, Any]) -> str:
    """Render a compact human-readable companion to the full JSON report."""
    lines = [
        f"# Ontology Baseline {report['generated_at'][:10]}",
        "",
        f"- Generated at: {report['generated_at']}",
        f"- Mode: {report['mode']} (raw retrieval; no ontology enrichment)",
        f"- top_k={report['top_k']}, temperature={report['temperature']}",
        "",
    ]
    for group_name, group in report["groups"].items():
        course = group["course"]
        question_set = report["question_sets"][group_name]
        lines.extend(
            [
                f"## {group_name}",
                "",
                f"- Course: {course['name']} ({course['id']})",
                f"- Engine: {course['ontology_engine']}; public: {course['is_public_course']}",
                f"- Product documents: {len(group['document_ids'])}; ready chunks: {group['chunk_count']}",
                f"- doc_set_hash: {group['doc_set_hash']}",
                f"- Question set: {question_set['path']} ({question_set['n_questions']} questions)",
                f"- Selection: {question_set['selection']}",
                f"- Question set SHA-256: {question_set['sha256']}",
                "",
            ]
        )
        _append_eval_markdown(lines, "Product Eval", report["product_eval"][group_name])
    pub_experimental = report["experimental_baseline"]["Group-Pub"]
    lines.extend(
        [
            "## Group-Pub Experimental Baseline",
            "",
            f"- Corpus: {pub_experimental['corpus_version']}; mode: {pub_experimental['mode']}",
            "",
        ]
    )
    _append_eval_markdown(lines, "Experimental Hybrid", pub_experimental)
    return chr(10).join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pub-course-id", default=DEFAULT_PUB_COURSE_ID)
    parser.add_argument(
        "--std-course-id", required=True, help="standard course with a current build"
    )
    parser.add_argument("--pub-questions", type=Path, default=DEFAULT_QUESTIONS)
    parser.add_argument("--std-questions", type=Path, default=DEFAULT_QUESTIONS)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--overwrite", action="store_true", help="replace same-day output files")
    return parser


def _json_default(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    date = datetime.now(UTC).strftime("%Y%m%d")
    output_dir = args.output_dir.expanduser().resolve()
    json_path = output_dir / f"ontology-baseline-{date}.json"
    md_path = output_dir / f"ontology-baseline-{date}.md"
    try:
        pub_questions = load_question_set(args.pub_questions)
        std_questions = load_question_set(args.std_questions)
        if not args.overwrite and (json_path.exists() or md_path.exists()):
            raise BaselineError(
                f"output already exists: {json_path} / {md_path}; use --overwrite to replace"
            )
        report = asyncio.run(
            collect_baseline(
                pub_course_id=args.pub_course_id,
                std_course_id=args.std_course_id,
                pub_questions=pub_questions,
                std_questions=std_questions,
            )
        )
        output_dir.mkdir(parents=True, exist_ok=True)
        json_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2, default=_json_default) + chr(10),
            encoding="utf-8",
        )
        md_path.write_text(render_markdown(report), encoding="utf-8")
    except Exception as exc:
        print(f"baseline failed: {exc}", file=sys.stderr)
        return 1
    print(json_path)
    print(md_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

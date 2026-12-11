#!/usr/bin/env python3
"""Run Group-Pub and Group-Std ontology A/B retrieval evaluation.

Modes run sequentially as off, scaffold, contrast, full. The script reuses the
snapshot script's question loading, deterministic expected-ID derivation and
doc_set_hash helpers. It only reads application data and writes the two reports.

Run from backend/ with ONTOLOGY_UNIFIED_READ_ENABLED=true:
    python scripts/run_ontology_ab.py --std-course-id <course-space-id>
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import load_only  # noqa: E402

from app.config import settings  # noqa: E402
from app.db import AsyncSessionLocal  # noqa: E402
from app.experimental.netqa.models import ExpNetqaChunk, ExpNetqaDocument  # noqa: E402
from app.ontology.profiles import resolve_for_chat  # noqa: E402
from app.services import course_service  # noqa: E402
from app.services.config_service import get_retrieval_config  # noqa: E402
from app.services.eval_service import run_retrieval_eval  # noqa: E402
from scripts.snapshot_ontology_baseline import (  # noqa: E402
    DEFAULT_OUTPUT_DIR,
    DEFAULT_PUB_COURSE_ID,
    DEFAULT_QUESTIONS,
    EXPERIMENTAL_CORPUS_VERSION,
    HYBRID_BASELINE_TOP_K,
    TEMPERATURE,
    TOP_K,
    BaselineError,
    Question,
    QuestionSet,
    _concept_eval_inputs,
    _derive_expected,
    _load_group,
    _question_set_meta,
    doc_set_hash,
    load_question_set,
    select_standard_questions,
)

MODES = ("off", "scaffold", "contrast", "full")
SUBSETS = ("B", "C", "D", "B+D")
PAIR_RECALL5 = "contrast_pair_" + "recall" + "@5"
PAIR_RECALL_CONTEXT = "contrast_pair_" + "recall" + "@context"
NUMERIC_METRICS = (
    "hit@1",
    "hit@5",
    "recall@5",
    "mrr@5",
    "scaffold_hit_rate",
    "matched_concept_coverage",
    PAIR_RECALL5,
    PAIR_RECALL_CONTEXT,
    "context_hit",
    "context_recall",
    "context_mrr",
    "concept_coverage@5",
    "context_concept_coverage",
    "hybrid_top10_hit_rate@10",
    "hybrid_top10_recall@10",
    "hybrid_top10_mrr@10",
    "hybrid_top10_concept_coverage@10",
    "hybrid_top10_avg_tokens",
    "avg_context_chunks",
    "avg_context_tokens",
    "avg_latency_ms",
    "p95_latency_ms",
    "ontology_avg_latency_ms",
    "ontology_p95_latency_ms",
)


def _mean(values: list[float]) -> float:
    return sum(values) / max(len(values), 1)


def _p95(values: list[float]) -> float:
    if not values:
        return 0.0
    return sorted(values)[max(0, math.ceil(len(values) * 0.95) - 1)]


def _delta(current: dict[str, Any], baseline: dict[str, Any]) -> dict[str, float | None]:
    result: dict[str, float | None] = {}
    for key in NUMERIC_METRICS:
        now = current.get(key)
        before = baseline.get(key)
        result[key] = (
            round(float(now) - float(before), 4) if now is not None and before is not None else None
        )
    return result


def _subset_metrics(
    pairs: list[tuple[Question, dict[str, Any]]],
    subset: str,
    derivation_questions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if subset == "B+D":
        selected = [(question, row) for question, row in pairs if question.subset in {"B", "D"}]
    else:
        selected = [(question, row) for question, row in pairs if question.subset == subset]
    if not selected:
        raise BaselineError(f"subset {subset} has no questions")
    rows = [row for _, row in selected]
    latencies = [float(row["latency_ms"]) for row in rows]
    result = {
        "n_questions": len(rows),
        "hit@1": round(_mean([float(bool(row["hit@1"])) for row in rows]), 4),
        "hit@5": round(_mean([float(bool(row["hit@5"])) for row in rows]), 4),
        "recall@5": round(_mean([float(row["recall@5"]) for row in rows]), 4),
        "mrr@5": round(_mean([float(row["mrr@5"]) for row in rows]), 4),
        "context_hit": round(_mean([float(bool(row["context_hit"])) for row in rows]), 4),
        "context_recall": round(_mean([float(row["context_recall"]) for row in rows]), 4),
        "context_mrr": round(_mean([float(row["context_mrr"]) for row in rows]), 4),
        "concept_coverage@5": round(_mean([float(row["concept_coverage@5"]) for row in rows]), 4),
        "context_concept_coverage": round(
            _mean([float(row["context_concept_coverage"]) for row in rows]), 4
        ),
        "avg_context_chunks": round(
            _mean([float(row["context_chunk_count"]) for row in rows]), 2
        ),
        "avg_context_tokens": round(
            _mean([float(row["context_token_estimate"]) for row in rows]), 2
        ),
        "ontology_avg_latency_ms": round(
            _mean([float(row.get("ontology_latency_ms", 0.0)) for row in rows]), 2
        ),
        "ontology_p95_latency_ms": round(
            _p95([float(row.get("ontology_latency_ms", 0.0)) for row in rows]), 2
        ),
        "scaffold_hit_rate": round(
            _mean([float(bool(row.get("scaffold_hit"))) for row in rows]), 4
        ),
        "avg_latency_ms": round(_mean(latencies), 2),
        "p95_latency_ms": round(_p95(latencies), 2),
    }
    if subset == "C" and derivation_questions is not None:
        derivation = {item["question_id"]: item for item in derivation_questions}
        pair_hits: list[float] = []
        pair_context_hits: list[float] = []
        for question, row in selected:
            concept_to_chunk = derivation[question.id].get("contrast_to_chunk", {})
            pair_chunk_ids = list(dict.fromkeys(concept_to_chunk.values()))
            strict_ids = {hit["chunk_id"] for hit in row["strict_top"]}
            top_ids = {hit["chunk_id"] for hit in row["top"]}
            pair_hits.append(
                float(len(pair_chunk_ids) >= 2 and all(cid in strict_ids for cid in pair_chunk_ids))
            )
            pair_context_hits.append(
                float(len(pair_chunk_ids) >= 2 and all(cid in top_ids for cid in pair_chunk_ids))
            )
        result[PAIR_RECALL5] = round(_mean(pair_hits), 4)
        result[PAIR_RECALL_CONTEXT] = round(_mean(pair_context_hits), 4)
    return result


async def _public_group(db: Any, course_id: str) -> dict[str, Any]:
    group = await _load_group(db, group="Group-Pub", course_id=course_id, standard=False)
    if group["document_ids"]:
        group["doc_set_hash_source"] = "product ready leaf chunks"
        return group

    docs = await course_service.get_course_documents(db, group["user"], course_id)
    mirror_docs = [
        doc
        for doc in docs
        if doc.status == "ready" and (doc.vectorstore_path or "").startswith("exp_netqa:")
    ]
    document_ids = sorted(doc.id for doc in mirror_docs)
    mirror_document_ids = sorted(
        (doc.vectorstore_path or "").removeprefix("exp_netqa:") for doc in mirror_docs
    )
    if not document_ids:
        raise BaselineError(f"Group-Pub course has no ready mirror documents: {course_id}")
    rows = (
        (
            await db.execute(
                select(ExpNetqaChunk)
                .options(load_only(ExpNetqaChunk.id, ExpNetqaChunk.document_id))
                .join(ExpNetqaDocument, ExpNetqaChunk.document_id == ExpNetqaDocument.id)
                .where(
                    ExpNetqaDocument.corpus_version == EXPERIMENTAL_CORPUS_VERSION,
                    ExpNetqaChunk.document_id.in_(mirror_document_ids),
                    ExpNetqaChunk.low_text.is_(False),
                    ExpNetqaChunk.duplicate_of.is_(None),
                    ExpNetqaChunk.subsumed_by.is_(None),
                    ExpNetqaChunk.embedding.is_not(None),
                )
            )
        )
        .scalars()
        .all()
    )
    if not rows:
        raise BaselineError(f"Group-Pub mirror corpus has no embedded chunks: {course_id}")
    group["document_ids"] = document_ids
    group["chunk_count"] = len(rows)
    group["doc_set_hash"] = doc_set_hash(cast(Any, list(rows)))
    group["_known_chunk_ids"] = {row.id for row in rows}
    group["doc_set_hash_source"] = "netqa_v2_ed8 embedded non-duplicate chunks"
    return group


async def _run_group(
    db: Any,
    *,
    group_name: str,
    group_meta: dict[str, Any],
    questions: QuestionSet,
    expected: list[list[str]],
    derivation: dict[str, Any],
) -> dict[str, Any]:
    from app.core.pgvector_store import _get_fts_config

    user = group_meta["user"]
    course_id = group_meta["course"]["id"]
    document_ids = group_meta["document_ids"]
    if not document_ids:
        raise BaselineError(f"{group_name} has no product documents for run_retrieval_eval")
    profile = await resolve_for_chat(db, user, course_id, set(document_ids))
    if profile is None:
        raise BaselineError(
            f"{group_name} ontology profile is unavailable; check "
            "ONTOLOGY_UNIFIED_READ_ENABLED and course build/mirror data"
        )
    retrieval_config = await get_retrieval_config(db, user)
    fts_config = await _get_fts_config(db)
    modes: dict[str, Any] = {}
    expected_concepts, chunk_concepts = _concept_eval_inputs(derivation)
    for mode in MODES:
        evaluation = await run_retrieval_eval(
            db,
            user,
            document_ids,
            [question.query for question in questions.questions],
            expected=expected,
            top_k=TOP_K,
            retrieval_config=retrieval_config,
            course_space_id=course_id,
            ontology_mode=mode,
            expected_concepts=expected_concepts,
            chunk_concepts=chunk_concepts,
            baseline_top_k=HYBRID_BASELINE_TOP_K if mode == "off" else None,
        )
        meta = evaluation["meta"]
        rows = evaluation["results"]
        if len(rows) != len(questions.questions):
            raise BaselineError(
                f"{group_name}/{mode}: evaluator returned {len(rows)} rows for "
                f"{len(questions.questions)} questions"
            )
        if not any(row.get("context_chunk_count", 0) for row in rows):
            raise BaselineError(
                f"{group_name}/{mode}: no chunks retrieved; check embedding model and mirror bridge"
            )
        pairs = list(zip(questions.questions, rows, strict=True))
        scaffold_flags = [bool(row.get("scaffold_hit")) for row in rows]
        gain = meta.get("scaffold_gain_hit@k")
        if mode == "off":
            gain_reason = "not_applicable_off"
        elif gain is not None:
            gain_reason = "mixed_scaffold_hit_group"
        elif scaffold_flags and all(scaffold_flags):
            gain_reason = "undefined_all_questions_scaffold_hit"
        elif scaffold_flags and not any(scaffold_flags):
            gain_reason = "undefined_no_questions_scaffold_hit"
        else:
            gain_reason = "undefined_empty_scaffold_groups"
        metrics = {
            "hit@1": meta["hit_rate@1"],
            "hit@5": meta["hit_rate@5"],
            "recall@5": meta["recall@5"],
            "mrr@5": meta["mrr@5"],
            "context_hit": meta["context_hit"],
            "context_recall": meta["context_recall"],
            "context_mrr": meta["context_mrr"],
            "concept_coverage@5": meta["concept_coverage@5"],
            "context_concept_coverage": meta["context_concept_coverage"],
            "hybrid_top10_hit_rate@10": meta.get("hybrid_top10_hit_rate@10"),
            "hybrid_top10_recall@10": meta.get("hybrid_top10_recall@10"),
            "hybrid_top10_mrr@10": meta.get("hybrid_top10_mrr@10"),
            "hybrid_top10_concept_coverage@10": meta.get("hybrid_top10_concept_coverage@10"),
            "hybrid_top10_avg_tokens": meta.get("hybrid_top10_avg_tokens"),
            "avg_context_chunks": meta["avg_context_chunks"],
            "avg_context_tokens": meta["avg_context_tokens"],
            "scaffold_hit_rate": meta["scaffold_hit_rate"],
            "matched_concept_coverage": meta["matched_concept_coverage"],
            "avg_latency_ms": meta["avg_latency_ms"],
            "p95_latency_ms": meta["p95_latency_ms"],
            "ontology_avg_latency_ms": meta.get("ontology_avg_latency_ms", 0.0),
            "ontology_p95_latency_ms": meta.get("ontology_p95_latency_ms", 0.0),
            "scaffold_gain_hit@k": gain,
        }
        modes[mode] = {
            "metrics": metrics,
            "scaffold_gain_reason": gain_reason,
            "embedding_model": meta.get("embedding_model"),
            "fts_config": fts_config,
            "retrieval_config": retrieval_config,
            "subsets": {
                subset: _subset_metrics(pairs, subset, derivation["questions"])
                for subset in SUBSETS
            },
            "results": [
                {"question_id": question.id, "subset": question.subset, **row}
                for question, row in pairs
            ],
        }

    scaffold_rows = modes["scaffold"]["results"]
    off_rows = modes["off"]["results"]
    paired: dict[bool, list[float]] = {True: [], False: []}
    for baseline, enriched in zip(off_rows, scaffold_rows, strict=True):
        paired[bool(enriched.get("scaffold_hit"))].append(
            float(enriched["hit@5"]) - float(baseline["hit@5"])
        )
    if paired[True] and paired[False]:
        paired_gain = round(
            _mean(paired[True]) - _mean(paired[False]), 4
        )
        gain_reason = "paired_delta_vs_off_by_scaffold_hit"
    else:
        paired_gain = None
        gain_reason = "undefined_empty_paired_scaffold_groups"
    modes["scaffold"]["metrics"]["scaffold_raw_group_gap"] = modes["scaffold"]["metrics"][
        "scaffold_gain_hit@k"
    ]
    modes["scaffold"]["metrics"]["scaffold_gain_hit@k"] = paired_gain
    modes["scaffold"]["scaffold_gain_reason"] = gain_reason
    for mode in ("contrast", "full"):
        modes[mode]["metrics"]["scaffold_raw_group_gap"] = modes[mode]["metrics"][
            "scaffold_gain_hit@k"
        ]
        modes[mode]["metrics"]["scaffold_gain_hit@k"] = None
        modes[mode]["scaffold_gain_reason"] = "not_applicable_use_scaffold_mode_paired_gain"

    off_metrics = modes["off"]["metrics"]
    for mode in MODES:
        modes[mode]["delta_vs_off"] = _delta(modes[mode]["metrics"], off_metrics)
        off_subsets = modes["off"]["subsets"]
        for subset in SUBSETS:
            modes[mode]["subsets"][subset]["delta_vs_off"] = _delta(
                modes[mode]["subsets"][subset], off_subsets[subset]
            )

    return {
        "course": group_meta["course"],
        "document_ids": document_ids,
        "chunk_count": group_meta["chunk_count"],
        "doc_set_hash": group_meta["doc_set_hash"],
        "doc_set_hash_source": group_meta["doc_set_hash_source"],
        "ontology_profile": profile.profile,
        "question_set": _question_set_meta(
            questions,
            "all questions" if group_name == "Group-Pub" else "first 5 from each subset A/B/C/D",
        ),
        "derivation": derivation,
        "modes": modes,
    }


async def collect_ab(
    *,
    pub_course_id: str,
    std_course_id: str,
    pub_questions: QuestionSet,
    std_questions: QuestionSet,
) -> dict[str, Any]:
    if not settings.ontology_unified_read_enabled:
        raise BaselineError("ONTOLOGY_UNIFIED_READ_ENABLED=true is required for ontology A/B")
    std_questions = select_standard_questions(std_questions)
    async with AsyncSessionLocal() as db:
        pub = await _public_group(db, pub_course_id)
        std = await _load_group(db, group="Group-Std", course_id=std_course_id, standard=True)
        std["doc_set_hash_source"] = "product ready leaf chunks"
        pub_expected, pub_derivation = await _derive_expected(
            db, pub_questions.questions, source="exp_netqa_chunk_concepts"
        )
        pub_expected_ids = {label for labels in pub_expected for label in labels}
        unknown_pub_ids = sorted(pub_expected_ids - pub["_known_chunk_ids"])
        if unknown_pub_ids:
            raise BaselineError(
                f"Group-Pub expected IDs outside mirror corpus: {unknown_pub_ids[:5]}"
            )
        std_expected, std_derivation = await _derive_expected(
            db,
            std_questions.questions,
            source="ontology_chunk_concepts",
            course_id=std_course_id,
            build_id=std["build"].id,
        )
        return {
            "schema_version": 1,
            "generated_at": datetime.now(UTC).isoformat(),
            "mode_order": list(MODES),
            "top_k": TOP_K,
            "temperature": TEMPERATURE,
            "groups": {
                "Group-Pub": await _run_group(
                    db,
                    group_name="Group-Pub",
                    group_meta=pub,
                    questions=pub_questions,
                    expected=pub_expected,
                    derivation=pub_derivation,
                ),
                "Group-Std": await _run_group(
                    db,
                    group_name="Group-Std",
                    group_meta=std,
                    questions=std_questions,
                    expected=std_expected,
                    derivation=std_derivation,
                ),
            },
        }


def _md_cell(value: Any) -> str:
    return str(value).replace("|", chr(92) + "|").replace(chr(10), " ").replace(chr(13), " ")


def _fmt(value: Any) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# Ontology A/B {report['generated_at'][:10]}",
        "",
        f"- Generated at: {report['generated_at']}",
        f"- Mode order: {', '.join(report['mode_order'])}",
        f"- top_k={report['top_k']}, temperature={report['temperature']}",
        "",
    ]
    for group_name, group in report["groups"].items():
        course = group["course"]
        question_set = group["question_set"]
        lines.extend(
            [
                f"## {group_name}",
                "",
                f"- Course: {course['name']} ({course['id']})",
                f"- Engine: {course['ontology_engine']}; public: {course['is_public_course']}",
                f"- Ontology profile: {group['ontology_profile']}",
                f"- Documents: {len(group['document_ids'])}; chunks: {group['chunk_count']}",
                f"- doc_set_hash: {group['doc_set_hash']} ({group['doc_set_hash_source']})",
                f"- Question set: {question_set['path']} ({question_set['n_questions']} questions)",
                f"- Question set SHA-256: {question_set['sha256']}",
                "",
                "### Overall metrics",
                "",
                "| Mode | hit@1 | hit@5 | Recall@5 | MRR@5 | Context Hit | Context Recall | Context MRR | Concept Coverage@5 | Context Concept Coverage | avg_ctx_chunks | avg_ctx_tokens | scaffold_hit_rate | coverage | ontology_p95_ms | total_p95_ms | scaffold_gain_hit@k |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for mode in report["mode_order"]:
            metrics = group["modes"][mode]["metrics"]
            lines.append(
                "| "
                + " | ".join(
                    _md_cell(value)
                    for value in (
                        mode,
                        _fmt(metrics["hit@1"]),
                        _fmt(metrics["hit@5"]),
                        _fmt(metrics["recall@5"]),
                        _fmt(metrics["mrr@5"]),
                        _fmt(metrics["context_hit"]),
                        _fmt(metrics["context_recall"]),
                        _fmt(metrics["context_mrr"]),
                        _fmt(metrics["concept_coverage@5"]),
                        _fmt(metrics["context_concept_coverage"]),
                        _fmt(metrics["avg_context_chunks"]),
                        _fmt(metrics["avg_context_tokens"]),
                        _fmt(metrics["scaffold_hit_rate"]),
                        _fmt(metrics["matched_concept_coverage"]),
                        _fmt(metrics["ontology_p95_latency_ms"]),
                        _fmt(metrics["p95_latency_ms"]),
                        _fmt(metrics["scaffold_gain_hit@k"]),
                    )
                )
                + " |"
            )
        lines.extend(
            [
                "",
                "### Delta vs off",
                "",
                "| Mode | Δhit@1 | Δhit@5 | ΔRecall@5 | ΔMRR@5 | Δcontext_hit@5 | Δcontext_Recall@5 | Δcontext_MRR@5 | Δontology_p95_ms | Δtotal_p95_ms |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for mode in report["mode_order"]:
            delta = group["modes"][mode]["delta_vs_off"]
            lines.append(
                "| "
                + " | ".join(
                    _md_cell(value)
                    for value in (
                        mode,
                        _fmt(delta["hit@1"]),
                        _fmt(delta["hit@5"]),
                        _fmt(delta["recall@5"]),
                        _fmt(delta["mrr@5"]),
                        _fmt(delta["context_hit"]),
                        _fmt(delta["context_recall"]),
                        _fmt(delta["context_mrr"]),
                        _fmt(delta["ontology_p95_latency_ms"]),
                        _fmt(delta["p95_latency_ms"]),
                    )
                )
                + " |"
            )
        off = group["modes"]["off"]["metrics"]
        lines.extend([
            "", "### Hybrid Top-10 budget control (off mode)", "",
            "| Control | Hit@10 | Recall@10 | MRR@10 | Concept Coverage@10 | Avg tokens |",
            "|---|---:|---:|---:|---:|---:|",
            "| Hybrid Top-10 | " + " | ".join(_fmt(off.get(key)) for key in (
                "hybrid_top10_hit_rate@10", "hybrid_top10_recall@10",
                "hybrid_top10_mrr@10", "hybrid_top10_concept_coverage@10", "hybrid_top10_avg_tokens",
            )) + " |",
            "",
            "Compare each enriched mode against both off@5 and Hybrid Top-10. Top-10 is a slice-count control, not an equal-token guarantee; inspect avg_context_tokens.",
            "",
        ])
        for mode in report["mode_order"]:
            lines.extend(
                [
                    "",
                    f"### Subset metrics — {mode}",
                    "",
                    "| Subset | n | hit@1 | hit@5 | Recall@5 | MRR@5 | context_Recall@5 | context_MRR@5 | pair@5 | pair@context | scaffold_hit_rate | ontology_p95_ms | total_p95_ms |",
                    "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
                ]
            )
            for subset in SUBSETS:
                metrics = group["modes"][mode]["subsets"][subset]
                lines.append(
                    "| "
                    + " | ".join(
                        _md_cell(value)
                        for value in (
                            subset,
                            metrics["n_questions"],
                            _fmt(metrics["hit@1"]),
                            _fmt(metrics["hit@5"]),
                            _fmt(metrics["recall@5"]),
                            _fmt(metrics["mrr@5"]),
                            _fmt(metrics["context_recall"]),
                            _fmt(metrics["context_mrr"]),
                            _fmt(metrics.get(PAIR_RECALL5)),
                            _fmt(metrics.get(PAIR_RECALL_CONTEXT)),
                            _fmt(metrics["scaffold_hit_rate"]),
                            _fmt(metrics["ontology_p95_latency_ms"]),
                            _fmt(metrics["p95_latency_ms"]),
                        )
                    )
                    + " |"
                )
        lines.append("")
    return chr(10).join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pub-course-id", default=DEFAULT_PUB_COURSE_ID)
    parser.add_argument("--std-course-id", required=True)
    parser.add_argument("--pub-questions", type=Path, default=DEFAULT_QUESTIONS)
    parser.add_argument("--std-questions", type=Path, default=DEFAULT_QUESTIONS)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--overwrite", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    date = datetime.now(UTC).strftime("%Y%m%d")
    output_dir = args.output_dir.expanduser().resolve()
    json_path = output_dir / f"ontology-ab-{date}.json"
    md_path = output_dir / f"ontology-ab-{date}.md"
    try:
        pub_questions = load_question_set(args.pub_questions)
        std_questions = load_question_set(args.std_questions)
        if not args.overwrite and (json_path.exists() or md_path.exists()):
            raise BaselineError(
                f"output already exists: {json_path} / {md_path}; use --overwrite to replace"
            )
        report = asyncio.run(
            collect_ab(
                pub_course_id=args.pub_course_id,
                std_course_id=args.std_course_id,
                pub_questions=pub_questions,
                std_questions=std_questions,
            )
        )
        output_dir.mkdir(parents=True, exist_ok=True)
        json_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + chr(10), encoding="utf-8"
        )
        md_path.write_text(render_markdown(report), encoding="utf-8")
    except Exception as exc:
        print(f"ontology A/B failed: {exc}", file=sys.stderr)
        return 1
    print(json_path)
    print(md_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

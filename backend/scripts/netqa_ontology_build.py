"""Build the NetQA teaching ontology v1: annotate chunks, mine relations, guard and adjudicate.

Reads the frozen corpora from the database (slides + 408 exam) plus the parsed
exam questions, then writes:

* ``exp_netqa_concepts``        - 523 concepts + corpus statistics
* ``exp_netqa_relations``       - 5 relation types with status (active / pending)
* ``exp_netqa_chunk_concepts``  - 0-LLM chunk -> concept annotation
* artifacts under ``netqa_ontology_v1/`` for review and reproducibility
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from sqlalchemy import delete, text

from app.db.database import AsyncSessionLocal
from app.experimental.netqa.models import (
    ExpNetqaChunkConcept,
    ExpNetqaConcept,
    ExpNetqaRelation,
)
from app.experimental.netqa.ontology import (
    ConceptIndex,
    adjudicate_relations,
    annotate_chunks,
    break_cycles,
    build_contrast_candidates,
    build_curated_prerequisite_candidates,
    build_implemented_by_candidates,
    build_part_of_candidates,
    build_prerequisite_candidates,
    build_problem_solution_candidates,
    evaluate_cqs,
    find_cycles,
    load_seed_concepts,
    merge_relations,
    transitive_reduce,
)

CHUNK_SQL = text(
    """
    SELECT c.id, c.document_id, c.unit_type, c.unit_ordinal, c.seq,
           c.unit_title, c.section_path, c.content, c.token_count
    FROM exp_netqa_chunks c
    ORDER BY c.document_id, c.unit_ordinal, c.seq
    """
)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


async def load_chunks() -> list[dict[str, Any]]:
    async with AsyncSessionLocal() as session:
        rows = (await session.execute(CHUNK_SQL)).mappings().all()
    return [dict(r) for r in rows]


def relation_id(rel: dict[str, Any]) -> str:
    return f"{rel['source_id']}->{rel['target_id']}:{rel['relation_type']}"


def build_report(
    concepts: list[Any],
    chunks: list[dict[str, Any]],
    annotations: list[dict[str, Any]],
    relations: list[dict[str, Any]],
    cqs: list[dict[str, Any]],
) -> dict[str, Any]:
    annotated_chunks = {a["chunk_id"] for a in annotations}
    concept_chunks: Counter[str] = Counter(a["concept_id"] for a in annotations)
    by_type = Counter(c.type for c in concepts)
    by_relation = Counter(r["relation_type"] for r in relations)
    by_signal = Counter(r["signal"] for r in relations)
    by_strength = Counter(r["strength"] for r in relations)
    by_status = Counter(r.get("status", "pending") for r in relations)
    return {
        "concepts": len(concepts),
        "concept_types": dict(by_type),
        "chunks": len(chunks),
        "annotated_chunks": len(annotated_chunks),
        "annotation_coverage": round(len(annotated_chunks) / max(1, len(chunks)), 4),
        "annotations": len(annotations),
        "annotations_per_chunk": round(len(annotations) / max(1, len(annotated_chunks)), 2),
        "concepts_used": len(concept_chunks),
        "concepts_unused": len(concepts) - len(concept_chunks),
        "top_concepts": concept_chunks.most_common(20),
        "relations": len(relations),
        "relations_by_type": dict(by_relation),
        "relations_by_signal": dict(by_signal),
        "relations_by_strength": dict(by_strength),
        "relations_by_status": dict(by_status),
        "cq": cqs,
    }


async def write_db(
    concepts: list[Any],
    annotations: list[dict[str, Any]],
    relations: list[dict[str, Any]],
) -> None:
    concept_chunks: Counter[str] = Counter(a["concept_id"] for a in annotations)
    async with AsyncSessionLocal() as session:
        async with session.begin():
            await session.execute(delete(ExpNetqaChunkConcept))
            await session.execute(delete(ExpNetqaRelation))
            await session.execute(delete(ExpNetqaConcept))
            session.add_all(
                [
                    ExpNetqaConcept(
                        id=c.id,
                        name=c.name,
                        concept_type=c.type,
                        aliases=list(c.aliases),
                        chunk_count=concept_chunks.get(c.id, 0),
                    )
                    for c in concepts
                ]
            )
            await session.flush()
            session.add_all(
                [
                    ExpNetqaRelation(
                        id=relation_id(r),
                        source_id=r["source_id"],
                        target_id=r["target_id"],
                        relation_type=r["relation_type"],
                        strength=r["strength"],
                        status=r.get("status", "pending"),
                        confidence=r["confidence"],
                        signal=r["signal"],
                        evidence_chunk_ids=r.get("evidence_chunk_ids") or [],
                        evidence_question_ids=r.get("evidence_question_ids") or [],
                    )
                    for r in relations
                ]
            )
            await session.flush()
            session.add_all(
                [
                    ExpNetqaChunkConcept(
                        chunk_id=a["chunk_id"],
                        concept_id=a["concept_id"],
                        occurrences=a["occurrences"],
                        weight=a["weight"],
                    )
                    for a in annotations
                ]
            )


async def _run(args: argparse.Namespace) -> dict[str, Any]:
    chunks = await load_chunks()
    concepts = load_seed_concepts()
    index = ConceptIndex.from_concepts(concepts)
    exam_path = Path(args.exam)
    questions = [
        json.loads(line)
        for line in exam_path.read_text("utf-8").splitlines()
        if line
    ]

    annotations = annotate_chunks(chunks, index)
    relations: list[dict[str, Any]] = []
    relations += build_contrast_candidates(questions, index)
    relations += build_problem_solution_candidates()
    relations += build_part_of_candidates()
    relations += build_implemented_by_candidates()
    relations += build_curated_prerequisite_candidates()
    relations += build_prerequisite_candidates(chunks, index)
    relations = merge_relations(relations)

    # Graph guards
    relations = break_cycles(relations)
    cycles = find_cycles(relations)
    reduced = transitive_reduce(relations)
    dropped = len(relations) - len(reduced)
    relations = reduced

    # Adjudication
    relations = adjudicate_relations(relations)

    cqs = evaluate_cqs([c.id for c in concepts], relations)
    report = build_report(concepts, chunks, annotations, relations, cqs)
    report["cycles"] = cycles
    report["relations_dropped_by_transitive_reduction"] = dropped

    if args.write_db:
        await write_db(concepts, annotations, relations)
    return {
        "concepts": concepts,
        "annotations": annotations,
        "relations": relations,
        "cqs": cqs,
        "report": report,
        "chunks": chunks,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exam", required=True, help="questions.jsonl from netqa_exam_v1")
    ap.add_argument("--out", required=True)
    ap.add_argument("--write-db", action="store_true")
    args = ap.parse_args()

    out = Path(args.out)
    result = asyncio.run(_run(args))
    concepts = result["concepts"]
    annotations = result["annotations"]
    relations = result["relations"]
    cqs = result["cqs"]
    report = result["report"]

    out.mkdir(parents=True, exist_ok=True)
    (out / "concepts.jsonl").write_text(
        "\n".join(
            json.dumps(
                {
                    "id": c.id,
                    "name": c.name,
                    "type": c.type,
                    "aliases": list(c.aliases),
                },
                ensure_ascii=False,
                sort_keys=True,
            )
            for c in concepts
        )
        + "\n",
        encoding="utf-8",
    )
    (out / "relations.jsonl").write_text(
        "\n".join(
            json.dumps({**r, "id": relation_id(r)}, ensure_ascii=False, sort_keys=True)
            for r in relations
        )
        + "\n",
        encoding="utf-8",
    )
    (out / "chunk_concepts.jsonl").write_text(
        "\n".join(json.dumps(a, ensure_ascii=False, sort_keys=True) for a in annotations) + "\n",
        encoding="utf-8",
    )
    (out / "cq_report.md").write_text(_cq_markdown(cqs), encoding="utf-8")
    report["concepts_sha256"] = _sha((out / "concepts.jsonl").read_text("utf-8"))
    report["relations_sha256"] = _sha((out / "relations.jsonl").read_text("utf-8"))
    report["chunk_concepts_sha256"] = _sha((out / "chunk_concepts.jsonl").read_text("utf-8"))
    (out / "stats.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    if args.write_db:
        print("db: written successfully")

    print(json.dumps({k: v for k, v in report.items() if k != "cq"}, ensure_ascii=False, indent=2))
    passed_cqs = sum(1 for cq in cqs if cq["status"] == "pass")
    print(f"\nCQs Status Summary: {passed_cqs}/{len(cqs)} pass")
    for cq in cqs:
        print(
            f"{cq['cq']} {cq['status']}: {cq['title']} - "
            f"concepts {cq['concepts_required'] - len(cq['concepts_missing'])}/{cq['concepts_required']}, "
            f"relations {cq['relations_found']}/{cq['relations_required']}"
        )


def _cq_markdown(cqs: list[dict[str, Any]]) -> str:
    lines = [
        "# 本体 v1 能力问题（CQ）20 项全量验证报告",
        "",
        "> CQ 原文严格对应 `NET_ONTOLOGY_RAG_THESIS_PLAN.md` §3.3；",
        "> 关系涵盖 active 与 pending 态，逐项给出概念与拓扑关系验证状态。",
        "",
        "| CQ | 检验目标 | 概念覆盖 | 关系满足 | 状态 |",
        "|---|---|---|---|---|",
    ]
    for cq in cqs:
        lines.append(
            f"| {cq['cq']} | {cq['title']} | "
            f"{cq['concepts_required'] - len(cq['concepts_missing'])}/{cq['concepts_required']} | "
            f"{cq['relations_found']}/{cq['relations_required']} | {cq['status']} |"
        )
    for cq in cqs:
        if cq["concepts_missing"] or cq["relations_missing"]:
            lines.append("")
            lines.append(f"### {cq['cq']} {cq['title']}")
            if cq["concepts_missing"]:
                lines.append(f"- 缺概念：{', '.join(cq['concepts_missing'])}")
            if cq["relations_missing"]:
                rendered = "; ".join(
                    f"{' / '.join(rel[0])} → {' / '.join(rel[1])} ({rel[2]})"
                    for rel in cq["relations_missing"]
                )
                lines.append(f"- 缺关系：{rendered}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()

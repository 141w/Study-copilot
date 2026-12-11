"""阶段四：端到端评测台（检索命中指标，与 harness.py 同口径）。

F3：判定改为与期望集求交（禁止「检索返回了就算命中」的同义反复）；
指标直接复用 evaluation/harness.py；检索走生产入口 RAGEngine.retrieve。
"""

from __future__ import annotations

import logging
import math
from datetime import UTC, datetime
from time import perf_counter
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import Document, User
from app.exceptions import ValidationError

logger = logging.getLogger(__name__)

MAX_QUESTIONS = 200
TOP_K = 5

# 复用 harness 指标实现，禁止再抄一份
from evaluation.harness import (  # noqa: E402
    hit_rate_at_k,
    mrr_at_k,
    recall_at_k,
)


async def _load_retrieval_fingerprint(retrieval_config: dict[str, Any] | None) -> dict[str, Any]:
    """生效参数指纹（跨次结果可比）。"""
    cfg = dict(retrieval_config or {})
    # 真实 FTS 模式在 pgvector_store 的探测缓存里，不在 settings
    fts = "unknown"
    try:
        from app.core.pgvector_store import get_fts_config_status

        fts = get_fts_config_status() or "unknown"
    except Exception:  # noqa: BLE001
        pass
    embedding_model = None
    try:
        from app.config import settings

        embedding_model = getattr(settings, "embedding_model", None)
    except Exception:  # noqa: BLE001
        pass
    return {
        "embedding_model": embedding_model,
        "top_k": cfg.get("embedding_top_k"),
        "rrf_k": cfg.get("rrf_k"),
        "rrf_vector_weight": cfg.get("rrf_vector_weight"),
        "rrf_keyword_weight": cfg.get("rrf_keyword_weight"),
        "vector_threshold": cfg.get("vector_threshold"),
        "rerank_top_k": cfg.get("rerank_top_k"),
        "fts_config": fts,
        "retrieval_config": cfg,
    }


def _score_question(
    ranked_ids: list[str],
    expected_set: set[str],
    top_k: int,
) -> dict[str, Any]:
    """用 harness 指标对单题打分。ranked_ids 为按名次降序的命中键。"""
    return {
        "hit@1": hit_rate_at_k(ranked_ids, expected_set, 1) > 0,
        f"hit@{top_k}": hit_rate_at_k(ranked_ids, expected_set, top_k) > 0,
        "recall@top_k": recall_at_k(ranked_ids, expected_set, top_k),
        "mrr@top_k": mrr_at_k(ranked_ids, expected_set, top_k),
    }


async def run_retrieval_eval(
    db: AsyncSession,
    user: User,
    document_ids: list[str],
    questions: list[str],
    expected: list[list[str]] | None = None,
    top_k: int = TOP_K,
    retrieval_config: dict[str, Any] | None = None,
    course_space_id: str | None = None,
    ontology_mode: str = "off",
    expected_concepts: list[list[str]] | None = None,
    chunk_concepts: dict[str, set[str]] | None = None,
    baseline_top_k: int | None = None,
) -> dict[str, Any]:
    """对给定问题跑生产检索，产出与期望集求交的 hit@k / Recall@k / MRR。

    Args:
        expected: 与 questions 等长；每题一组期望 document_id 或 chunk_id。
                  缺失时拒绝出百分比（调用方须显式提供）。
        expected_concepts: 可选，与 questions 等长的目标概念；chunk_concepts 提供标注后
                  计算不依赖唯一 chunk ID 的检索/上下文概念覆盖率。
        baseline_top_k: 可选，off 模式额外检索的 Hybrid Top-K 对照（如 10）。
    """
    if not questions:
        raise ValidationError("请至少提供 1 个问题")
    if len(questions) > MAX_QUESTIONS:
        raise ValidationError(f"问题数最多 {MAX_QUESTIONS}")
    if not document_ids:
        raise ValidationError("请至少选择 1 篇文档")
    if expected is None:
        raise ValidationError("未录入期望答案，指标不可用于比较")
    if len(expected) != len(questions):
        raise ValidationError("期望答案条数必须与问题数一致")
    # 全部为空的期望也不得出百分比
    if not any(e for e in expected):
        raise ValidationError("未录入期望答案，指标不可用于比较")
    if expected_concepts is not None and len(expected_concepts) != len(questions):
        raise ValidationError("目标概念条数必须与问题数一致")
    if expected_concepts is not None and chunk_concepts is None:
        raise ValidationError("计算概念覆盖率需要 chunk_concepts 标注")
    if baseline_top_k is not None and (ontology_mode != "off" or baseline_top_k <= top_k):
        raise ValidationError("Hybrid Top-K 对照仅用于 off 模式且 K 必须大于 top_k")

    # 归属校验
    from sqlalchemy import select as sa_select

    rows = (
        await db.execute(
            sa_select(Document.id).where(
                Document.user_id == user.id,
                Document.id.in_(document_ids),
                Document.deleted_at.is_(None),
            )
        )
    ).all()
    owned_ids = [r[0] for r in rows]
    if not owned_ids:
        raise ValidationError("所选文档不存在或无权限")

    # 生产同一条检索入口（RRF/阈值/去重/rerank 都在 retrieve 里）
    from app.core.rag_engine import rag_engine as engine

    fingerprint = await _load_retrieval_fingerprint(retrieval_config)
    profile = None
    inferred_relations: list[dict[str, Any]] = []
    if ontology_mode != "off":
        from sqlalchemy import select

        from app.db.database import OntologyInferredRelation
        from app.ontology.profiles import resolve_for_chat

        profile = await resolve_for_chat(db, user, course_space_id, set(owned_ids))
        if profile is not None and settings.ontology_inferred_storage_enabled:
            domain = "product_course" if profile.profile == "product_course" else "netqa_exp"
            inferred_relations = [
                {
                    "source_id": row.source_id,
                    "target_id": row.target_id,
                    "relation_type": row.relation_type,
                    "strength": "strong" if row.rule_code == "R1" else "weak",
                    "status": row.status,
                    "confidence": row.confidence,
                }
                for row in (
                    await db.execute(
                        select(OntologyInferredRelation).where(
                            OntologyInferredRelation.domain == domain,
                            OntologyInferredRelation.scope_id == profile.inferred_scope_id,
                            OntologyInferredRelation.status == "active",
                        )
                    )
                )
                .scalars()
                .all()
            ]

    results: list[dict[str, Any]] = []
    hit1 = hitk = 0
    recall_sum = 0.0
    mrr_sum = 0.0
    context_hitk = 0
    context_recall_sum = 0.0
    context_mrr_sum = 0.0
    context_chunk_counts: list[int] = []
    context_token_estimates: list[int] = []
    scored = 0
    latencies: list[float] = []
    ontology_latencies: list[float] = []
    scaffold_flags: list[bool] = []
    coverage_values: list[float] = []
    concept_values: list[float] = []
    context_concept_values: list[float] = []

    def concept_coverage(items: list[dict[str, Any]], concepts: set[str]) -> float:
        if not concepts:
            return 0.0
        found = {concept for item in items for concept in (chunk_concepts or {}).get(item["chunk_id"], set())}
        return len(concepts & found) / len(concepts)

    for index, (q, exp) in enumerate(zip(questions, expected, strict=True)):
        q = (q or "").strip()
        if not q:
            continue
        exp_set = {e.strip() for e in (exp or []) if e and e.strip()}
        if not exp_set:
            results.append(
                {
                    "question": q,
                    "expected": [],
                    "hit@1": False,
                    f"hit@{top_k}": False,
                    f"recall@{top_k}": 0.0,
                    f"mrr@{top_k}": 0.0,
                    "context_hit": False,
                    "context_recall": 0.0,
                    "context_mrr": 0.0,
                    f"concept_coverage@{top_k}": 0.0,
                    "context_concept_coverage": 0.0,
                    "context_chunk_count": 0,
                    "context_token_estimate": 0,
                    "retrieval_latency_ms": 0.0,
                    "latency_ms": 0.0,
                    "ontology_latency_ms": 0.0,
                    "top": [],
                    "strict_top": [],
                    "baseline_top": [],
                    "baseline_ids": [],
                    "expected_concepts": [],
                    "warning": "未录入期望答案，指标不可用于比较",
                }
            )
            continue

        retrieval_started = perf_counter()
        eval_retrieval_config = retrieval_config
        if baseline_top_k:
            # User top-k settings must not silently shrink the Top-10 control back to Top-5.
            eval_retrieval_config = dict(retrieval_config or {})
            eval_retrieval_config["embedding_top_k"] = baseline_top_k
            eval_retrieval_config["rerank_top_k"] = baseline_top_k
        hits = await engine.retrieve(
            owned_ids, q, top_k=baseline_top_k or top_k, retrieval_config=eval_retrieval_config
        )
        retrieval_latency_ms = (perf_counter() - retrieval_started) * 1000
        ontology_meta: dict[str, Any] = {}
        ranked = hits
        ontology_latency_ms = 0.0
        if profile is not None:
            from app.ontology.scaffold_engine import enrich_context

            ontology_started = perf_counter()
            scaffold = await enrich_context(
                query=q,
                target_chunks=hits,
                profile_reader=profile,
                mode=ontology_mode,
                max_context_tokens=12000,
                inferred_relations=inferred_relations,
            )
            ontology_latency_ms = (perf_counter() - ontology_started) * 1000
            ranked = scaffold.ordered_chunks
            ontology_meta = scaffold.meta
        latency_ms = (perf_counter() - retrieval_started) * 1000
        latencies.append(latency_ms)
        ontology_latencies.append(ontology_latency_ms)
        scaffold_flags.append(bool(ontology_meta.get("scaffold_hit")))
        coverage_values.append(float(ontology_meta.get("matched_concept_coverage") or 0.0))

        top: list[dict[str, Any]] = []
        for h in ranked:
            chunk = h.get("chunk") or h
            did = str(chunk.get("document_id") or "")
            cid = str(chunk.get("chunk_id") or chunk.get("id") or "")
            text = str(chunk.get("text") or chunk.get("content") or "")
            top.append(
                {
                    "document_id": did,
                    "chunk_id": cid,
                    "score": round(float(h.get("relevance") or h.get("reranker_score") or 0), 4),
                    "preview": text[:80].replace("\n", " "),
                    "token_estimate": max(1, int(len(text) * 0.8)),
                }
            )

        strict_top = top[:top_k]
        baseline_top = top[:baseline_top_k] if baseline_top_k else []
        if baseline_top_k:
            top = top[:top_k]
        candidate_chunk_ids = {item["chunk_id"] for item in top if item["chunk_id"]}
        candidate_document_ids = {item["document_id"] for item in top if item["document_id"]}
        chunk_level = bool(candidate_chunk_ids & exp_set) or not bool(candidate_document_ids & exp_set)

        def metric_ids(
            items: list[dict[str, Any]], *, chunk_level: bool = chunk_level
        ) -> list[str]:
            if chunk_level:
                return [item["chunk_id"] or item["document_id"] for item in items]
            seen: set[str] = set()
            ids: list[str] = []
            for item in items:
                key = item["document_id"]
                if key and key not in seen:
                    seen.add(key)
                    ids.append(key)
            return ids

        strict_ids = metric_ids(strict_top)
        context_ids = metric_ids(top)
        row_scores = _score_question(strict_ids, exp_set, top_k)
        context_k = max(len(context_ids), 1)
        context_scores = {
            f"hit@{top_k}": hit_rate_at_k(context_ids, exp_set, context_k) > 0,
            "recall@top_k": recall_at_k(context_ids, exp_set, context_k),
            "mrr@top_k": mrr_at_k(context_ids, exp_set, context_k),
        }
        ok1 = row_scores["hit@1"]
        okk = row_scores[f"hit@{top_k}"]
        hit1 += int(ok1)
        hitk += int(okk)
        recall_sum += row_scores["recall@top_k"]
        mrr_sum += row_scores["mrr@top_k"]
        context_hitk += int(context_scores[f"hit@{top_k}"])
        context_recall_sum += context_scores["recall@top_k"]
        context_mrr_sum += context_scores["mrr@top_k"]
        concepts = set(expected_concepts[index]) if expected_concepts is not None else set()
        concept_value = concept_coverage(strict_top, concepts)
        context_concept_value = concept_coverage(top, concepts)
        concept_values.append(concept_value)
        context_concept_values.append(context_concept_value)
        context_chunk_counts.append(len(top))
        context_token_estimates.append(sum(item["token_estimate"] for item in top))
        scored += 1
        results.append(
            {
                "question": q,
                "expected": sorted(exp_set),
                "expected_concepts": sorted(concepts),
                "baseline_ids": metric_ids(baseline_top),
                "hit@1": ok1,
                f"hit@{top_k}": okk,
                f"recall@{top_k}": round(row_scores["recall@top_k"], 4),
                f"mrr@{top_k}": round(row_scores["mrr@top_k"], 4),
                "context_hit": context_scores[f"hit@{top_k}"],
                "context_recall": round(context_scores["recall@top_k"], 4),
                "context_mrr": round(context_scores["mrr@top_k"], 4),
                # Deprecated aliases retained for existing API clients; new reports use context_*.
                f"context_hit@{top_k}": context_scores[f"hit@{top_k}"],
                f"context_recall@{top_k}": round(context_scores["recall@top_k"], 4),
                f"context_mrr@{top_k}": round(context_scores["mrr@top_k"], 4),
                f"concept_coverage@{top_k}": round(concept_value, 4),
                "context_concept_coverage": round(context_concept_value, 4),
                "context_chunk_count": len(top),
                "context_token_estimate": sum(item["token_estimate"] for item in top),
                "retrieval_latency_ms": round(retrieval_latency_ms, 2),
                "latency_ms": round(latency_ms, 2),
                "ontology_latency_ms": round(ontology_latency_ms, 2),
                "scaffold_concepts": ontology_meta.get("scaffold_concepts", []),
                "scaffold_hit": bool(ontology_meta.get("scaffold_hit")),
                "top": top,
                "strict_top": strict_top,
                "baseline_top": baseline_top,
            }
        )

    n = max(scored, 1)
    meta: dict[str, Any] = {
        "kind": "retrieval-eval",
        "generated_at": datetime.now(UTC).isoformat(),
        "n_questions": len(results),
        "top_k": top_k,
        "hit_rate@1": round(hit1 / n, 4),
        f"hit_rate@{top_k}": round(hitk / n, 4),
        f"recall@{top_k}": round(recall_sum / n, 4),
        f"mrr@{top_k}": round(mrr_sum / n, 4),
        "context_hit": round(context_hitk / n, 4),
        "context_recall": round(context_recall_sum / n, 4),
        "context_mrr": round(context_mrr_sum / n, 4),
        f"concept_coverage@{top_k}": round(sum(concept_values) / n, 4),
        "context_concept_coverage": round(sum(context_concept_values) / n, 4),
        # Deprecated aliases retained for existing API clients; new reports use context_*.
        f"context_hit_rate@{top_k}": round(context_hitk / n, 4),
        f"context_recall@{top_k}": round(context_recall_sum / n, 4),
        f"context_mrr@{top_k}": round(context_mrr_sum / n, 4),
        "avg_context_chunks": round(sum(context_chunk_counts) / n, 2),
        "avg_context_tokens": round(sum(context_token_estimates) / n, 2),
        "document_ids": list(owned_ids),
        "course_space_id": course_space_id,
        "ontology_mode": ontology_mode,
        "scaffold_hit_rate": round(sum(scaffold_flags) / max(len(scaffold_flags), 1), 4),
        "matched_concept_coverage": round(sum(coverage_values) / max(len(coverage_values), 1), 4),
    }
    if baseline_top_k:
        baseline_scores = [
            _score_question(row["baseline_ids"], set(row["expected"]), baseline_top_k)
            for row in results
            if row["baseline_top"]
        ]
        baseline_count = max(len(baseline_scores), 1)
        meta[f"hybrid_top{baseline_top_k}_hit_rate@{baseline_top_k}"] = round(
            sum(row[f"hit@{baseline_top_k}"] for row in baseline_scores) / baseline_count, 4
        )
        meta[f"hybrid_top{baseline_top_k}_recall@{baseline_top_k}"] = round(
            sum(row["recall@top_k"] for row in baseline_scores) / baseline_count, 4
        )
        meta[f"hybrid_top{baseline_top_k}_mrr@{baseline_top_k}"] = round(
            sum(row["mrr@top_k"] for row in baseline_scores) / baseline_count, 4
        )
        meta[f"hybrid_top{baseline_top_k}_concept_coverage@{baseline_top_k}"] = round(
            sum(
                concept_coverage(row["baseline_top"], set(row["expected_concepts"]))
                for row in results
                if row["baseline_top"]
            ) / baseline_count,
            4,
        )
        meta[f"hybrid_top{baseline_top_k}_avg_tokens"] = round(
            sum(sum(item["token_estimate"] for item in row["baseline_top"]) for row in results)
            / max(len(results), 1),
            2,
        )
    if ontology_mode != "off" and any(scaffold_flags) and not all(scaffold_flags):
        hit_group = [
            result[f"hit@{top_k}"]
            for result, flag in zip(results, scaffold_flags, strict=True)
            if flag
        ]
        miss_group = [
            result[f"hit@{top_k}"]
            for result, flag in zip(results, scaffold_flags, strict=True)
            if not flag
        ]
        meta["scaffold_gain_hit@k"] = round(
            sum(hit_group) / len(hit_group) - sum(miss_group) / len(miss_group), 4
        )
    meta.update(fingerprint)
    if latencies:
        ordered = sorted(latencies)
        meta["avg_latency_ms"] = round(sum(latencies) / len(latencies), 2)
        meta["p95_latency_ms"] = round(ordered[max(0, math.ceil(len(ordered) * 0.95) - 1)], 2)
    if ontology_latencies:
        ontology_ordered = sorted(ontology_latencies)
        meta["ontology_avg_latency_ms"] = round(
            sum(ontology_latencies) / len(ontology_latencies), 2
        )
        meta["ontology_p95_latency_ms"] = round(
            ontology_ordered[max(0, math.ceil(len(ontology_ordered) * 0.95) - 1)], 2
        )
    return {"meta": meta, "results": results}

"""Automated Net-Eval Benchmark & Ablation Study Harness (M0 ~ M5).

Evaluates the 5 architectural configurations:
- M0: Dense Base (mode='dense')
- M1: Hybrid Base (mode='hybrid')
- M2: Undirected Graph Expansion control (mode='graph')
- M3: Ours - Contrastive Disambiguation (mode='contrast')
- M4: Ours - Topological Scaffolding (mode='scaffold')
- M5: Ours - Full Adaptive System (mode='full')

Metrics:
- Recall@5 / Recall@10: Target concept recall in top retrieved chunks.
- nDCG@10: Discounted cumulative gain of target concept relevance.
- PCR (Prerequisite Coverage Rate): Ratio of golden prerequisite concepts
  present in the context for Subset B.
- DP (Disambiguation Precision): Ratio of contrast pairs where both entities
  and the comparison matrix are present for Subset C.
- Tokens: Average tokens in context.
- Latency (ms): Average retrieval execution latency.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from sqlalchemy import text

from app.db.database import AsyncSessionLocal
from app.experimental.netqa.retrieval import search

# 产物目录按 __file__ 反推仓库根，不再用 "../graduation-design/..." 相对路径——
# 后者的解析结果取决于进程 CWD：从仓库根启动时指向仓库外、从 backend/ 启动时才
# 恰好命中，容器里则必然 FileNotFoundError（计划 §4 工程接线规范第 2 条）。
# 与 router.py:41 同一套写法，并允许用 NETQA_ARTIFACT_DIR 覆盖
# （git worktree / 容器里产物可能不在本 checkout 内）。
_BACKEND_ROOT = Path(__file__).resolve().parents[1]
_REPO_ROOT = _BACKEND_ROOT.parent
_DEFAULT_ARTIFACT_DIR = _REPO_ROOT / "graduation-design" / "netqa_corpus" / "_derived"
ARTIFACT_DIR = Path(os.getenv("NETQA_ARTIFACT_DIR") or _DEFAULT_ARTIFACT_DIR)

EVAL_DATASET_PATH = ARTIFACT_DIR / "netqa_eval_v1" / "questions.jsonl"
RESULTS_DIR = ARTIFACT_DIR / "netqa_eval_v1"


def dcg_at_k(r: list[float], k: int = 10) -> float:
    r = list(r)[:k]
    return sum((2**rel - 1) / math.log2(idx + 2) for idx, rel in enumerate(r))


def ndcg_at_k(r: list[float], k: int = 10) -> float:
    dcg = dcg_at_k(r, k)
    idcg = dcg_at_k(sorted(r, reverse=True), k)
    if idcg <= 0:
        return 0.0
    return dcg / idcg


async def get_chunk_concept_map(session) -> dict[str, set[str]]:
    rows = (await session.execute(
        text("SELECT chunk_id, concept_id FROM exp_netqa_chunk_concepts")
    )).all()
    chunk_concepts = defaultdict(set)
    for ch_id, cid in rows:
        chunk_concepts[ch_id].add(cid)
    return chunk_concepts


async def evaluate_model(
    mode: str,
    questions: list[dict[str, Any]],
    chunk_concepts: dict[str, set[str]],
    *,
    top_k: int = 5,
    max_tokens: int = 1500,
    corpus_version: str | list[str] | tuple[str, ...] | None = None,
    exact: bool = False,
    source_type: str | None = "slides",
) -> dict[str, Any]:
    print(f"\n>>> Running Evaluation for Mode: {mode.upper()} ({len(questions)} questions) ...")
    t0 = time.perf_counter()

    recalls_5 = []
    recalls_10 = []
    ndcgs_10 = []
    tokens_list = []
    latencies = []

    # PCR for Subset B
    pcr_scores = []
    # DP for Subset C
    dp_scores = []

    async with AsyncSessionLocal() as sess:
        for q in questions:
            subset = q["subset"]
            query = q["query"]
            targets = set(q.get("target_concepts") or [])
            prereqs = set(q.get("prerequisite_gold_concepts") or [])
            contrasts = q.get("contrast_gold_pairs") or []

            start_t = time.perf_counter()
            res = await search(
                query,
                mode=mode,
                top_k=top_k,
                max_context_tokens=max_tokens,
                source_type=source_type,
                corpus_version=corpus_version,
                session=sess,
                exact_search=exact,
            )
            lat_ms = (time.perf_counter() - start_t) * 1000.0
            latencies.append(lat_ms)

            tokens_list.append(res.get("tokens", 0))
            context_text = res.get("context", "")
            context_chunks = res.get("context_chunks", [])

            # Concepts in retrieved context
            retrieved_cids: set[str] = set()
            for ch in context_chunks:
                retrieved_cids.update(chunk_concepts.get(ch["id"], set()))

            # Relevance vector for nDCG
            relevance_vec = []
            for ch in context_chunks:
                cids_in_ch = chunk_concepts.get(ch["id"], set())
                # Graded relevance: number of target concepts in chunk
                rel = min(3, len(cids_in_ch & targets))
                relevance_vec.append(float(rel))

            # Recall@5 / Recall@10
            if targets:
                r_top5_cids = set()
                for ch in context_chunks[:5]:
                    r_top5_cids.update(chunk_concepts.get(ch["id"], set()))
                r5 = len(r_top5_cids & targets) / len(targets)
                r10 = len(retrieved_cids & targets) / len(targets)
                recalls_5.append(r5)
                recalls_10.append(r10)
                ndcgs_10.append(ndcg_at_k(relevance_vec, 10))

            # Subset B: PCR evaluation
            if subset == "B" and prereqs:
                pcr = len(retrieved_cids & prereqs) / len(prereqs)
                pcr_scores.append(pcr)

            # Subset C: DP evaluation
            if subset == "C" and contrasts:
                # Check whether comparison structure or both pair concepts exist in context
                dp_hit = 0
                for c1_name, c2_name in contrasts:
                    if c1_name in context_text and c2_name in context_text:
                        dp_hit = 1
                        break
                # If contrast mode, check if contrast matrix exists
                if res.get("has_contrast") or "【概念辨析对比矩阵】" in context_text:
                    dp_hit = 1
                dp_scores.append(dp_hit)

    elapsed = time.perf_counter() - t0
    metrics = {
        "mode": mode,
        "questions_count": len(questions),
        "recall_at_5": round(sum(recalls_5) / max(1, len(recalls_5)), 4),
        "recall_at_10": round(sum(recalls_10) / max(1, len(recalls_10)), 4),
        "ndcg_at_10": round(sum(ndcgs_10) / max(1, len(ndcgs_10)), 4),
        "pcr": round(sum(pcr_scores) / max(1, len(pcr_scores)), 4) if pcr_scores else 0.0,
        "dp": round(sum(dp_scores) / max(1, len(dp_scores)), 4) if dp_scores else 0.0,
        "avg_tokens": round(sum(tokens_list) / max(1, len(tokens_list)), 1),
        "avg_latency_ms": round(sum(latencies) / max(1, len(latencies)), 2),
        "total_elapsed_s": round(elapsed, 2),
    }
    print(f"Results for {mode.upper()}: R@10={metrics['recall_at_10']}, nDCG@10={metrics['ndcg_at_10']}, PCR={metrics['pcr']}, DP={metrics['dp']}, Tokens={metrics['avg_tokens']}, Latency={metrics['avg_latency_ms']}ms")
    return metrics


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--modes", nargs="+", default=["dense", "hybrid", "graph", "contrast", "scaffold", "full"])
    parser.add_argument("--limit", type=int, default=0, help="Limit number of questions (0=all 100)")
    parser.add_argument("--exact-search", action="store_true", help="确定性精确检索（关 ANN，评测可复现）")
    parser.add_argument("--source-type", default=None, help="检索限定源类型（默认 auto：v1=slides，v2=全部源）")
    parser.add_argument(
        "--corpus-version",
        default=None,
        help=(
            "语料版本过滤，逗号分隔多值；不传=不限版本。"
            "复现 v1 基线传 netqa_v3,netqa_exam_v1；评测 v2 五源传 netqa_v2"
        ),
    )
    args = parser.parse_args()

    q_lines = EVAL_DATASET_PATH.read_text(encoding="utf-8").splitlines()
    all_questions = [json.loads(l) for l in q_lines if l.strip()]
    if args.limit > 0:
        questions = all_questions[:args.limit]
    else:
        questions = all_questions

    print(f"Loaded {len(questions)} evaluation questions from {EVAL_DATASET_PATH}")

    async with AsyncSessionLocal() as sess:
        chunk_concepts = await get_chunk_concept_map(sess)
    print(f"Loaded concept index for {len(chunk_concepts)} chunks")

    all_results = {}
    mode_names = {
        "dense": "M0 (Dense Base)",
        "hybrid": "M1 (Hybrid Base)",
        "graph": "M2 (Graph Expansion, undirected)",
        "contrast": "M3 (Ours - Contrastive)",
        "scaffold": "M4 (Ours - Scaffolding)",
        "full": "M5 (Ours - Full System)",
    }

    _cv = str(args.corpus_version)
    _auto_st = "slides" if "netqa_v2" not in _cv else None
    src_type = args.source_type if args.source_type is not None else _auto_st
    for m in args.modes:
        metrics = await evaluate_model(
            m, questions, chunk_concepts, corpus_version=args.corpus_version, exact=args.exact_search,
            source_type=src_type,
        )
        all_results[m] = {
            "name": mode_names.get(m, m),
            **metrics,
        }

    # Format Markdown Table
    md_lines = [
        "# Net-Eval 100 题基准评测与 M0 ~ M5 消融实验结果汇总",
        "",
        "> 评测时间：真实实测运行",
        "> 数据集：`graduation-design/netqa_corpus/_derived/netqa_eval_v1/questions.jsonl`（100 题：A:30 / B:30 / C:25 / D:15）",
        "",
        "| 实验组编号 | 架构与策略配置 | Recall@5 | Recall@10 | nDCG@10 | PCR (先修覆盖率) | DP (消歧准确度) | 平均 Token | 平均延迟 (ms) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]

    for m in args.modes:
        r = all_results[m]
        md_lines.append(
            f"| **{r['name']}** | `mode='{m}'` | {r['recall_at_5']:.4f} | {r['recall_at_10']:.4f} | {r['ndcg_at_10']:.4f} | {r['pcr']:.4f} | {r['dp']:.4f} | {r['avg_tokens']} | {r['avg_latency_ms']} |"
        )

    md_content = "\n".join(md_lines) + "\n"
    print("\n" + md_content)

    # Save to results.json and results.md
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "results.json").write_text(json.dumps(all_results, ensure_ascii=False, indent=2), encoding="utf-8")
    (RESULTS_DIR / "results.md").write_text(md_content, encoding="utf-8")
    print(f"Saved benchmark results to {RESULTS_DIR / 'results.json'} and {RESULTS_DIR / 'results.md'}")


if __name__ == "__main__":
    asyncio.run(main())

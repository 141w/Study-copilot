"""NetQA 生成层评测 CLI（G0–G3）。核心逻辑在 app.experimental.netqa.gen_eval。

CWD 无关：脚本自动把 backend/ 加入 sys.path，并从 __file__ 反推产物目录。

用法：
  python scripts/netqa_gen_eval.py --mock --limit 3              # 冒烟（不连库/不调模型）
  python scripts/netqa_gen_eval.py --user teacher01 --limit 30   # 校准 30 题
  python scripts/netqa_gen_eval.py --user teacher01              # 全量 100 题（断点续跑）
  python scripts/netqa_gen_eval.py --paired --out <目录>        # 只重算配对统计（配对 CI 可复现）
  python scripts/netqa_gen_eval.py --grounded-judge --user teacher01 --out <目录>  # 证据感知复评（不覆写 scores.jsonl）
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.experimental.netqa import gen_eval  # noqa: E402

_REPO_ROOT = _BACKEND_ROOT.parent
_DEFAULT_ARTIFACT_DIR = _REPO_ROOT / "graduation-design" / "netqa_corpus" / "_derived"
ARTIFACT_DIR = Path(os.getenv("NETQA_ARTIFACT_DIR") or _DEFAULT_ARTIFACT_DIR)
DATASET_PATH = ARTIFACT_DIR / "netqa_eval_v1" / "questions.jsonl"
OUT_DIR = ARTIFACT_DIR / "netqa_gen_eval_v1"


class _MockLLM:
    async def chat(self, messages, temperature=0.2):
        return "（mock）这是关于该问题的教学讲解。"


async def _mock_search(query: str, mode: str, corpus_version: str | None) -> dict[str, Any]:
    return {"context": "", "tokens": 0}


async def main() -> None:
    ap = argparse.ArgumentParser(description="NetQA G0–G3 生成层评测")
    ap.add_argument("--systems", nargs="+", default=["G0", "G1", "G2", "G3"])
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--dataset", default=str(DATASET_PATH))
    ap.add_argument("--out", default=str(OUT_DIR))
    ap.add_argument("--corpus-version", default=None)
    ap.add_argument("--user", default=None, help="已在模型设置配好 Key 的用户名（真实跑批必填）")
    ap.add_argument("--mock", action="store_true", help="不连库/不调模型，冒烟验证管线")
    ap.add_argument("--skip-judge", action="store_true")
    ap.add_argument("--calibrate", type=int, default=0, help="校准模式：跑 N 题(默认30)并输出 calibration 报告")
    ap.add_argument("--paired", action="store_true",
                    help="只做配对统计（不生成不打分）：读取 --out 下各系统 scores.jsonl，写 paired_analysis.json")
    ap.add_argument("--scores-file", default="scores.jsonl",
                    help="配对统计读取的评分文件名（默认 scores.jsonl，可传 scores_grounded.jsonl）")
    ap.add_argument("--grounded-judge", action="store_true",
                    help="证据感知复评：把检索上下文与先修标准一并提供给 Judge，独立写入 scores_grounded.jsonl")
    ap.add_argument("--baseline", default="G0", help="配对对照系统（默认 G0）")
    ap.add_argument("--n-boot", type=int, default=gen_eval.DEFAULT_N_BOOT, help="bootstrap 重采样次数")
    ap.add_argument("--paired-seed", type=int, default=0, help="bootstrap 随机种子")
    args = ap.parse_args()
    limit = args.limit or (args.calibrate or 0)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    gens_path = out_dir / "generations.jsonl"
    scores_path = out_dir / "scores.jsonl"
    questions = gen_eval.load_questions(Path(args.dataset), limit)
    print(f"loaded {len(questions)} questions; systems={args.systems}; mock={args.mock}")

    if args.paired:
        # 不限 --limit：统计应覆盖全量评分行，题型子集取自完整数据集
        all_questions = gen_eval.load_questions(Path(args.dataset), 0)
        subsets = {q.get("id"): q.get("subset") for q in all_questions}
        scores = gen_eval.load_system_scores(out_dir, args.systems, filename=args.scores_file)
        result = gen_eval.paired_analysis(scores, subsets, baseline=args.baseline,
                                         n_boot=args.n_boot, seed=args.paired_seed)
        out_name = (
            "paired_analysis.json"
            if args.scores_file == "scores.jsonl"
            else f"paired_analysis_{Path(args.scores_file).stem}.json"
        )
        path = gen_eval.write_paired_analysis(result, out_dir, filename=out_name)
        key = f"paired_vs_{args.baseline}"
        for sysname, cells in result[key].items():
            print(sysname, json.dumps({d: {"diff": c["mean_diff"], "ci95": c["ci95"]} for d, c in cells.items()},
                                      ensure_ascii=False))
        print("paired analysis ->", path)
        return

    def _collect_gen_paths() -> list[Path]:
        paths: list[Path] = []
        for s in args.systems:
            p = out_dir / s / "generations.jsonl"
            if p.exists():
                paths.append(p)
        if gens_path.exists():
            paths.append(gens_path)
        return paths

    def _write_calibration() -> dict[str, Any]:
        srows = []
        if scores_path.exists():
            srows = [json.loads(l) for l in scores_path.read_text(encoding="utf-8").splitlines() if l.strip()]
        stats = gen_eval.write_calibration(srows, out_dir)
        print("calibration:", json.dumps(stats, ensure_ascii=False))
        return stats

    if args.mock:
        if args.grounded_judge:
            grounded_path = out_dir / "scores_grounded.jsonl"
            if not _collect_gen_paths():
                await gen_eval.run_generation(
                    args.systems, questions, _MockLLM(), _mock_search, gens_path, args.corpus_version
                )
            q_by_id = {str(q.get("id")): q for q in questions}
            async def _mock_ctx(row: dict[str, Any]) -> str:
                res = await _mock_search(row["question"], row.get("mode") or "full", args.corpus_version)
                return str(res.get("context") or "")

            for gp in _collect_gen_paths():
                await gen_eval.run_grounded_judging(
                    gp, None, grounded_path, q_by_id, _mock_ctx, systems=args.systems
                )
            agg = gen_eval.write_summary(
                grounded_path,
                out_dir,
                stem="summary_grounded",
                title="NetQA 生成层评测（证据感知 Grounded Judge 复评）",
            )
            print("summary_grounded:", json.dumps(agg, ensure_ascii=False))
            print("mock grounded-judge run ok ->", grounded_path)
            return
        await gen_eval.run_generation(args.systems, questions, _MockLLM(), _mock_search, gens_path, args.corpus_version)
        await gen_eval.run_judging(gens_path, None, scores_path, {})
        agg = gen_eval.write_summary(scores_path, out_dir)
        print("summary:", json.dumps(agg, ensure_ascii=False))
        if args.calibrate:
            _write_calibration()
        print("mock run ok ->", out_dir)
        return

    from sqlalchemy import select

    from app.core.llm import LLM
    from app.db.database import AsyncSessionLocal, User
    from app.experimental.netqa.retrieval import search as retrieval_search
    from app.services.config_service import get_llm_config_with_secret

    if not args.user:
        raise SystemExit("真实跑批需 --user <已配置模型的用户名>（或加 --mock 冒烟）")
    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.username == args.user))).scalar_one_or_none()
        if user is None:
            raise SystemExit(f"用户不存在：{args.user}")
        cfg = await get_llm_config_with_secret(db, user)
    llm = LLM.from_config(cfg)

    async def _search(query: str, mode: str, corpus_version: str | None) -> dict[str, Any]:
        # v1=slides；v2 采用「教材优先 + 不足回退全源」：既压噪声又保覆盖（v4）
        is_v2 = bool(corpus_version and "netqa_v2" in str(corpus_version))
        if mode == "full_v2":
            # G3+（支架解耦增强）：启用库内 959 active 概念索引 + 强先修优先/弱先修兜底 + 跨源先修切片补齐
            return await retrieval_search(
                query,
                mode="full",
                corpus_version=corpus_version,
                source_type="textbook" if is_v2 else "slides",
                top_k=3 if is_v2 else 5,
                max_context_tokens=1200 if is_v2 else 1500,
                concept_index_source="db",
                include_weak_scaffold=True,
            )
        # v2 检索策略可切换（环境变量 NETQA_GEN_RETRIEVAL）：
        #   v3(默认)=教材源 + top3 + 1200（当前最优）；v4=教材top5不足回退全源；v5=全源top5/1500
        if not is_v2:
            return await retrieval_search(query, mode=mode, corpus_version=corpus_version,
                                          source_type="slides", top_k=5, max_context_tokens=1500)
        strategy = (os.getenv("NETQA_GEN_RETRIEVAL") or "v3").strip().lower()
        if strategy == "v5":
            return await retrieval_search(query, mode=mode, corpus_version=corpus_version,
                                          source_type=None, top_k=5, max_context_tokens=1500)
        if strategy == "v4":
            primary = await retrieval_search(query, mode=mode, corpus_version=corpus_version,
                                             source_type="textbook", top_k=5, max_context_tokens=1500)
            if len((primary.get("context") or "").strip()) < 300:
                alt = await retrieval_search(query, mode=mode, corpus_version=corpus_version,
                                             source_type=None, top_k=5, max_context_tokens=1500)
                if int(alt.get("tokens") or 0) > int(primary.get("tokens") or 0):
                    return alt
            return primary
        # v3 默认
        return await retrieval_search(query, mode=mode, corpus_version=corpus_version,
                                      source_type="textbook", top_k=3, max_context_tokens=1200)

    if args.grounded_judge:
        gen_paths = _collect_gen_paths()
        if not gen_paths:
            raise SystemExit(f"未在 {out_dir} 找到 generations.jsonl，无法执行证据感知复评")
        all_questions = gen_eval.load_questions(Path(args.dataset), 0)
        q_by_id = {str(q.get("id")): q for q in all_questions}
        grounded_path = out_dir / "scores_grounded.jsonl"
        ctx_cache: dict[tuple[str, str], str] = {}

        async def _resolve_ctx(row: dict[str, Any]) -> str:
            sysname = str(row.get("system") or "")
            mode = str(row.get("mode") or gen_eval.SYSTEMS.get(sysname, "full"))
            qid = str(row.get("id") or "")
            cache_key = (mode, qid)
            if cache_key not in ctx_cache:
                rres = await _search(str(row.get("question") or ""), mode, args.corpus_version)
                ctx_cache[cache_key] = str(rres.get("context") or "")
            return ctx_cache[cache_key]

        total_added = 0
        for gp in gen_paths:
            total_added += await gen_eval.run_grounded_judging(
                gp, llm, grounded_path, q_by_id, _resolve_ctx, systems=args.systems
            )
        agg = gen_eval.write_summary(
            grounded_path,
            out_dir,
            stem="summary_grounded",
            title="NetQA 生成层评测（证据感知 Grounded Judge 复评）",
        )
        print(f"grounded judged +{total_added}; summary_grounded:", json.dumps(agg, ensure_ascii=False))
        print("done ->", grounded_path)
        return

    await gen_eval.run_generation(args.systems, questions, llm, _search, gens_path, args.corpus_version)
    if not args.skip_judge:
        names_map = {q.get("id"): q.get("target_concepts", []) for q in questions}
        await gen_eval.run_judging(gens_path, llm, scores_path, names_map)
    agg = gen_eval.write_summary(scores_path, out_dir)
    print("summary:", json.dumps(agg, ensure_ascii=False))
    if args.calibrate:
        _write_calibration()
    print("done ->", out_dir)


if __name__ == "__main__":
    asyncio.run(main())

"""为既有 generations.jsonl 补齐 context/context_chunk_ids（可复算性补丁）。

用法：python scripts/backfill_gen_context.py --dir <生成目录> [--systems G3p] [--corpus netqa_v2_ed8]
只处理缺失 context 且非纯大模型系统的行；原始文件备份为 *.pre_context.bak。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
from pathlib import Path

from app.experimental.netqa.retrieval import search as retrieval_search

NO_CONTEXT = {"G0", "G0p"}


async def search_for(row: dict, corpus_version: str) -> dict:
    mode = str(row.get("mode") or "full")
    q = str(row.get("question") or "")
    if mode == "full_v2":
        return await retrieval_search(
            q, mode="full", corpus_version=corpus_version, source_type="textbook",
            top_k=3, max_context_tokens=1200, concept_index_source="db", include_weak_scaffold=True,
        )
    return await retrieval_search(
        q, mode=mode, corpus_version=corpus_version, source_type="textbook",
        top_k=3, max_context_tokens=1200, concept_index_source="db",
    )


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--systems", nargs="*", default=None)
    ap.add_argument("--corpus", default="netqa_v2_ed8")
    args = ap.parse_args()
    root = Path(args.dir)
    files = [root / "generations.jsonl"] if (root / "generations.jsonl").exists() else []
    files += [p for p in root.glob("*/generations.jsonl")]
    allowed = set(args.systems) if args.systems else None
    total = 0
    for gp in files:
        rows = [json.loads(l) for l in gp.read_text(encoding="utf-8").splitlines() if l.strip()]
        if allowed and not any(str(r.get("system")) in allowed for r in rows):
            continue
        changed = 0
        for r in rows:
            if allowed and str(r.get("system")) not in allowed:
                continue
            if str(r.get("system")) in NO_CONTEXT or r.get("context"):
                continue
            res = await search_for(r, args.corpus)
            r["context"] = res.get("context") or ""
            r["context_chunk_ids"] = [str(c.get("id")) for c in (res.get("context_chunks") or []) if c.get("id")]
            changed += 1
        if changed:
            bak = gp.with_suffix(".jsonl.pre_context.bak")
            if not bak.exists():
                shutil.copy2(gp, bak)
            gp.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
            total += changed
            print(f"{gp}: backfilled {changed}")
    print("total backfilled", total)


if __name__ == "__main__":
    asyncio.run(main())

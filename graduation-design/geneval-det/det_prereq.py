#!/usr/bin/env python3
"""确定性先修支架覆盖判据（零 LLM）。

判据
----
1. 题目 → 概念链接（本体 active 概念的 name + aliases 最长匹配）
2. 概念 → 先修闭包（active PrerequisiteOf 传递闭包）
3. 答案 → 概念链接
4. SC_det = |答案概念 ∩ 先修闭包| / |先修闭包|
   SC_pre = 答案是否提到任一先修概念（二值，抗稀疏）
5. ORDER  = 先修概念在答案中的首次出现位置早于目标概念的比例（拓扑序近似）

只用本体的干净字符串做匹配，不依赖 OCR 语料文本，因此不受教材讹字影响。
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path


def load_concepts(path: Path) -> dict[str, dict]:
    out = {}
    with path.open(newline="", encoding="utf-8") as f:
        for r in csv.reader(f):
            if len(r) < 4:
                continue
            out[r[0]] = {
                "name": r[1].strip(),
                "aliases": [a.strip() for a in json.loads(r[2] or "[]") if a and a.strip()],
                "status": r[3],
            }
    return out


def load_prereq(path: Path) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    with path.open(newline="", encoding="utf-8") as f:
        for r in csv.reader(f):
            if len(r) < 4:
                continue
            if r[2] == "PrerequisiteOf" and r[3] == "active":
                out.setdefault(r[1], []).append(r[0])
    return out


class Linker:
    def __init__(self, concepts: dict[str, dict]) -> None:
        self.surface: dict[str, list[str]] = {}
        for cid, c in concepts.items():
            if c["status"] != "active":
                continue
            for s in [c["name"], *c["aliases"]]:
                if len(s) >= 2:
                    self.surface.setdefault(s, []).append(cid)
        # 最长优先，避免"协议"吃掉"传输层协议"
        self.keys = sorted(self.surface, key=len, reverse=True)

    def match(self, text: str) -> dict[str, int]:
        """返回 {concept_id: 首次出现位置}。"""
        hits: dict[str, int] = {}
        taken = [False] * len(text)
        for s in self.keys:
            start = text.find(s)
            while start != -1:
                end = start + len(s)
                if not any(taken[start:end]):
                    for i in range(start, end):
                        taken[i] = True
                    for cid in self.surface[s]:
                        if cid not in hits or start < hits[cid]:
                            hits[cid] = start
                    break
                start = text.find(s, start + 1)
        return hits


def closure(seeds, prereq: dict[str, list[str]]) -> set[str]:
    seen = set(seeds)
    stack = list(seeds)
    while stack:
        x = stack.pop()
        for p in prereq.get(x, ()):
            if p not in seen:
                seen.add(p)
                stack.append(p)
    return seen - set(seeds)


def scaffold_section(answer: str) -> str:
    """抽取"先修/前置/机理/回顾"小节正文，用于控制"顺口提到"的假阳性。"""
    keep: list[str] = []
    inside = False
    for raw in answer.splitlines():
        line = raw.strip()
        is_heading = line.startswith("#") or (
            line.startswith("**") and line.endswith("**") and len(line) < 40
        )
        if is_heading:
            text = line.strip("#* ").strip()
            inside = any(k in text for k in ("先修", "前置", "机理", "回顾", "支架"))
            continue
        if inside:
            keep.append(line)
    return "\n".join(keep)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--concepts", required=True)
    ap.add_argument("--relations", required=True)
    ap.add_argument("--gen", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--label", required=True)
    args = ap.parse_args()

    concepts = load_concepts(Path(args.concepts))
    prereq = load_prereq(Path(args.relations))
    linker = Linker(concepts)

    rows = []
    with Path(args.gen).open(encoding="utf-8") as f:
        for line in f:
            g = json.loads(line)
            q_hits = linker.match(g.get("question") or "")
            cl = closure(q_hits, prereq)
            if not cl:
                continue
            a_hits = linker.match(g.get("answer") or "")
            hit = cl & set(a_hits)
            order_ok = sum(1 for c in hit if a_hits[c] < min(a_hits.get(q, 10**9) for q in q_hits))
            sec = scaffold_section(g.get("answer") or "")
            sec_hits = set(linker.match(sec))
            sec_hit = cl & sec_hits
            rows.append(
                {
                    "system": g.get("system"),
                    "id": g.get("id"),
                    "subset": g.get("subset"),
                    "n_prereq": len(cl),
                    "n_hit": len(hit),
                    "SC_det": round(len(hit) / len(cl), 4),
                    "SC_pre": 1 if hit else 0,
                    "SC_sec": round(len(sec_hit) / len(cl), 4),
                    "sec_chars": len(sec),
                    "ORDER": round(order_ok / len(hit), 4) if hit else 0.0,
                }
            )

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with (out / f"sc_det_{args.label}.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    def m(xs):
        return round(sum(xs) / len(xs), 4) if xs else 0.0

    summary = {
        "label": args.label,
        "n_items": len(rows),
        "SC_det": m([r["SC_det"] for r in rows]),
        "SC_pre": m([r["SC_pre"] for r in rows]),
        "SC_sec": m([r["SC_sec"] for r in rows]),
        "ORDER": m([r["ORDER"] for r in rows if r["n_hit"]]),
        "mean_prereq": m([r["n_prereq"] for r in rows]),
        "by_subset": {},
    }
    for s in sorted({r["subset"] for r in rows}):
        sub = [r for r in rows if r["subset"] == s]
        summary["by_subset"][s] = {
            "n": len(sub),
            "SC_det": m([r["SC_det"] for r in sub]),
            "SC_pre": m([r["SC_pre"] for r in sub]),
        }
    (out / f"summary_sc_{args.label}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

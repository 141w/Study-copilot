"""Whole-question pass (TaskPass@1) for G0p/G3p.

This is intentionally document-level and deterministic: it combines existing
det_prereq/det_gen_eval CSV outputs with target-concept coverage in answers.
It reports both component hit rates and all-pass rate (the metric missing from
the project's current retrieval-only tables).
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from sqlalchemy import text

from app.db.database import AsyncSessionLocal


async def load_concepts() -> dict[str, dict[str, Any]]:
    async with AsyncSessionLocal() as s:
        rows = (await s.execute(text("SELECT id,name,aliases,status FROM exp_netqa_concepts"))).all()
    out: dict[str, dict[str, Any]] = {}
    for cid, name, aliases, status in rows:
        if isinstance(aliases, str):
            try:
                aliases = json.loads(aliases)
            except (TypeError, ValueError):
                aliases = []
        elif not isinstance(aliases, list):
            aliases = []
        out[cid] = {"name": name or "", "aliases": aliases, "status": status}
    return out


def target_coverage(answer: str, targets: list[str], concepts: dict[str, dict[str, Any]]) -> float:
    if not targets:
        return 1.0
    hits = 0
    for cid in targets:
        c = concepts.get(cid, {})
        surfaces = [c.get("name", ""), *(c.get("aliases") or [])]
        if any(s and len(s) >= 2 and s in answer for s in surfaces):
            hits += 1
    return hits / len(targets)


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--det-dir", default=str(Path(__file__).resolve().parents[2] / "graduation-design/geneval-det/out"))
    ap.add_argument("--gen-dir", default=str(Path(__file__).resolve().parents[2] / "graduation-design/netqa_corpus/_derived/netqa_gen_eval_v1"))
    ap.add_argument("--questions", default=str(Path(__file__).resolve().parents[2] / "graduation-design/netqa_corpus/_derived/netqa_eval_v1/questions.jsonl"))
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[2] / "graduation-design/geneval-det/task_pass_report.json"))
    args = ap.parse_args()
    concepts = await load_concepts()
    with open(args.questions, encoding="utf-8") as f:
        questions = {json.loads(l)["id"]: json.loads(l) for l in f if l.strip()}
    systems = {"G0p": "full_v3_g0p", "G3p": "full_v3_g3p"}
    result: dict[str, Any] = {"definition": {"target_cov_min": 0.6, "sc_det_min": 0.5, "hr_det_max": 0.5, "hard_max": 0}, "systems": {}}
    for sysname, sub in systems.items():
        with open(Path(args.gen_dir) / sub / "generations.jsonl", encoding="utf-8") as f:
            gen = {json.loads(l)["id"]: json.loads(l) for l in f if l.strip()}
        with open(Path(args.det_dir) / f"sc_det_{sysname}.csv", encoding="utf-8") as f:
            sc = {r["id"]: r for r in csv.DictReader(f)}
        with open(Path(args.det_dir) / f"hr_det_{sysname}.csv", encoding="utf-8") as f:
            hr = {r["id"]: r for r in csv.DictReader(f)}
        rows = []
        for qid, q in questions.items():
            ans = str(gen.get(qid, {}).get("answer") or "")
            targets = list(q.get("target_concepts") or [])
            cov = target_coverage(ans, targets, concepts)
            scv = sc.get(qid, {})
            hrv = hr.get(qid, {})
            checks = {
                "answer_nonempty": bool(ans.strip()),
                "target_cov": round(cov, 4),
                "target_ok": cov >= 0.6,
                "sc_det": float(scv.get("SC_det", 0) or 0) if scv else None,
                "sc_ok": (float(scv.get("SC_det", 0) or 0) >= 0.5) if scv else True,
                "hr_det": float(hrv.get("HR_det", 0) or 0) if hrv else None,
                "hr_ok": (float(hrv.get("HR_det", 0) or 0) <= 0.5) if hrv else True,
                "hard": float(hrv.get("HARD", 0) or 0) if hrv else 0.0,
                "hard_ok": (float(hrv.get("HARD", 0) or 0) == 0),
                "cite": float(hrv.get("CITE", 0) or 0) if hrv else 0.0,
            }
            checks["pass"] = all([checks["answer_nonempty"], checks["target_ok"], checks["sc_ok"], checks["hr_ok"], checks["hard_ok"]])
            rows.append({"id": qid, **checks})
        n = len(rows)
        passed = sum(1 for r in rows if r["pass"])
        result["systems"][sysname] = {
            "n": n, "pass": passed, "task_pass": round(passed / n, 4) if n else 0,
            "component_hit": {k: round(sum(1 for r in rows if r[k]) / n, 4) for k in ("answer_nonempty", "target_ok", "sc_ok", "hr_ok", "hard_ok")},
            "failures": {k: sum(1 for r in rows if not r[k]) for k in ("answer_nonempty", "target_ok", "sc_ok", "hr_ok", "hard_ok")},
            "cite_mean": round(sum(r["cite"] for r in rows) / n, 4) if n else 0,
            "rows": rows,
        }
    Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    md = ["# TaskPass@1 报告（G0p/G3p）", "", "| 系统 | n | TaskPass@1 | answer | target_ok | sc_ok | hr_ok | hard_ok | CITE均值 |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for s, r in result["systems"].items():
        c = r["component_hit"]
        md.append(f"| {s} | {r['n']} | {r['task_pass']:.4f} | {c['answer_nonempty']:.4f} | {c['target_ok']:.4f} | {c['sc_ok']:.4f} | {c['hr_ok']:.4f} | {c['hard_ok']:.4f} | {r['cite_mean']:.4f} |")
    md += ["", "口径：answer 非空 + target 概含≥0.6 + (有先修时) SC_det≥0.5 + HR_det≤0.5 + HARD=0；CITE 仅报告、不作硬门槛。"]
    Path(args.out).with_suffix(".md").write_text("\n".join(md), encoding="utf-8")
    print(json.dumps({"out": args.out, "systems": {k: {"n": v["n"], "task_pass": v["task_pass"]} for k, v in result["systems"].items()}}, ensure_ascii=False))


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())

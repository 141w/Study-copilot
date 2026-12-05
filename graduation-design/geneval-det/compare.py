#!/usr/bin/env python3
"""三方对照：确定性判据 / Judge v2（无参考）/ grounded 复评。

产出 compare.json + compare.md，含配对差异与 bootstrap 95% CI、Spearman 相关。
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
from pathlib import Path

JUDGE_DIMS = ("KR", "SC", "CA", "HR")


def load_det(path: Path, cols: tuple[str, ...]) -> dict[str, dict]:
    out = {}
    with path.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out[r["id"]] = {c: float(r[c]) for c in cols}
    return out


def load_scores(path: Path) -> dict[str, dict]:
    out = {}
    if not path.exists():
        return out
    with path.open(encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            out[d["id"]] = {k: float(d[k]) for k in JUDGE_DIMS if k in d}
    return out


def mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(a, b):
    if len(a) < 3:
        return None
    ra, rb = ranks(a), ranks(b)
    ma, mb = mean(ra), mean(rb)
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    den = math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))
    return round(num / den, 4) if den else None


def boot_ci(diffs, n_boot=5000, seed=20261206):
    rnd = random.Random(seed)
    n = len(diffs)
    if n < 3:
        return None
    means = []
    for _ in range(n_boot):
        means.append(sum(diffs[rnd.randrange(n)] for _ in range(n)) / n)
    means.sort()
    return [round(means[int(0.025 * n_boot)], 4), round(means[int(0.975 * n_boot)], 4)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--det-dir", required=True)
    ap.add_argument("--gen-dir", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    det_dir, gen_dir, out = Path(args.det_dir), Path(args.gen_dir), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    sc = {s: load_det(det_dir / f"sc_det_{s}.csv", ("SC_det", "SC_pre", "ORDER")) for s in ("G0p", "G3p")}
    hr = {s: load_det(det_dir / f"hr_det_{s}.csv", ("HR_det", "HARD", "CITE", "cov_mean")) for s in ("G0p", "G3p")}
    judge = {s: load_scores(gen_dir / f"full_v3_{s.lower()}/scores.jsonl") for s in ("G0p", "G3p")}
    grounded = {
        s: load_scores(gen_dir / f"full_v3_{s.lower()}/scores_grounded.jsonl") for s in ("G0p", "G3p")
    }

    report: dict = {"levels": {}, "paired": {}, "correlation": {}}

    # 各系统均值
    for s in ("G0p", "G3p"):
        row = {"n_hr": len(hr[s]), "n_sc": len(sc[s])}
        for k in ("HR_det", "HARD", "CITE", "cov_mean"):
            row[k] = round(mean([v[k] for v in hr[s].values()]), 4)
        for k in ("SC_det", "SC_pre", "ORDER"):
            row[k] = round(mean([v[k] for v in sc[s].values()]), 4)
        for k in JUDGE_DIMS:
            vals = [v[k] for v in judge[s].values() if k in v]
            row[f"judge_{k}"] = round(mean(vals), 4) if vals else None
            gvals = [v[k] for v in grounded[s].values() if k in v]
            row[f"grounded_{k}"] = round(mean(gvals), 4) if gvals else None
        report["levels"][s] = row

    # 配对差异 G3p − G0p
    def paired(store, key, lower_is_better=False):
        ids = sorted(set(store["G0p"]) & set(store["G3p"]))
        diffs = [store["G3p"][i][key] - store["G0p"][i][key] for i in ids]
        if not diffs:
            return None
        better = sum(1 for d in diffs if (d < 0 if lower_is_better else d > 0))
        worse = sum(1 for d in diffs if (d > 0 if lower_is_better else d < 0))
        return {
            "n": len(diffs),
            "mean_diff": round(mean(diffs), 4),
            "ci95": boot_ci(diffs),
            "better": better,
            "worse": worse,
            "tie": len(diffs) - better - worse,
        }

    for key in ("SC_det", "SC_pre", "ORDER"):
        report["paired"][key] = paired(sc, key)
    for key in ("HR_det", "HARD", "CITE", "cov_mean"):
        report["paired"][key] = paired(hr, key, lower_is_better=key in ("HR_det",))
    for s in ("G0p", "G3p"):
        rec = {}
        for dim in JUDGE_DIMS:
            ids = [i for i in judge[s] if i in grounded[s] and dim in judge[s][i] and dim in grounded[s][i]]
            rec[dim] = spearman([judge[s][i][dim] for i in ids], [grounded[s][i][dim] for i in ids])
        report["correlation"][f"judge_vs_grounded_{s}"] = rec

    # 确定性 vs Judge 的一致性（同维度、同题）
    for s in ("G0p", "G3p"):
        ids_sc = [i for i in sc[s] if i in judge[s]]
        ids_hr = [i for i in hr[s] if i in judge[s]]
        ids_hrg = [i for i in hr[s] if i in grounded[s]]
        report["correlation"][f"det_vs_judge_{s}"] = {
            "SC_det~judge_SC": spearman(
                [sc[s][i]["SC_det"] for i in ids_sc], [judge[s][i]["SC"] for i in ids_sc]
            ),
            "SC_det~grounded_SC": spearman(
                [sc[s][i]["SC_det"] for i in ids_sc if i in grounded[s]],
                [grounded[s][i]["SC"] for i in ids_sc if i in grounded[s]],
            ),
            "HR_det~judge_HR": spearman(
                [hr[s][i]["HR_det"] for i in ids_hr], [judge[s][i]["HR"] for i in ids_hr]
            ),
            "HR_det~grounded_HR": spearman(
                [hr[s][i]["HR_det"] for i in ids_hrg], [grounded[s][i]["HR"] for i in ids_hrg]
            ),
        }

    (out / "compare.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = ["# 三方对照（确定性判据 / Judge v2 / grounded 复评）", ""]
    lines += ["## 均值", "", "| 指标 | G0′ | G3+ |", "|---|---:|---:|"]
    keys = [
        "SC_det", "SC_pre", "ORDER", "HR_det", "HARD", "CITE", "cov_mean",
        "judge_KR", "judge_SC", "judge_CA", "judge_HR",
        "grounded_KR", "grounded_SC", "grounded_CA", "grounded_HR",
    ]
    for k in keys:
        a, b = report["levels"]["G0p"].get(k), report["levels"]["G3p"].get(k)
        lines.append(f"| {k} | {a} | {b} |")
    lines += ["", "## 配对差异（G3+ − G0′）", "", "| 指标 | n | 均值差 | 95% CI | 更优/更差 |", "|---|---:|---:|---|---|"]
    for k, v in report["paired"].items():
        if v:
            lines.append(f"| {k} | {v['n']} | {v['mean_diff']} | {v['ci95']} | {v['better']}/{v['worse']} |")
    lines += ["", "## 相关性", "", "```json", json.dumps(report["correlation"], ensure_ascii=False, indent=2), "```", ""]
    (out / "compare.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()

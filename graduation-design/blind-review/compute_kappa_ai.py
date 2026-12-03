#!/usr/bin/env python3
"""AI 评审通道间一致性（Cohen's kappa）组装脚本。

口径（对齐 ARBITRATION_SPEC.md §5）：
- 二元 κ：correct vs 非（uncertain/wrong 合并为 not）。
- 三类 κ：correct / uncertain / wrong 原样计算。
- A/B 为既有通道（n=86）；C/D 为独立复核通道（n=24）；
  G1/G2 为补审双通道（n=48）；H 为补审仲裁（n=48）。
- 本脚本只读取既有评审 CSV 与仲裁/抽检表，不重新判定任何边的真伪。

输出：kappa_ai.json、kappa_ai.md（与本脚本同目录）。
"""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent

A_CSV = BASE / "ai_review_A.csv"
B_CSV = BASE / "ai_review_B.csv"
C_CSV = BASE / "channels" / "channel_C_review.csv"
D_CSV = BASE / "channels" / "channel_D_review.csv"
G1_CSV = BASE / "channels" / "channel_G1_review.csv"
G2_CSV = BASE / "channels" / "channel_G2_review.csv"
ADJ_CSV = BASE / "adjudication.csv"
SPOT_CSV = BASE / "spotcheck.csv"
REST_CSV = BASE / "adjudication_rest.csv"

VALID = {"correct", "uncertain", "wrong"}

# 评审域偏差声明（与 intrinsic_eval_fixed.json meta.domain_bias_caveat 同口径）
DOMAIN_BIAS_CAVEAT = (
    "评审域 86 条中 83 条被 B-Hybrid 预测为 active，评审域几乎全是被预测为正的边；"
    "域内 P/R/F1 只能表述为“评审域内相对一致性”，不能当作系统绝对性能，"
    "也不能与文献 P/R/F1 直接横向比较。"
)


def _load_verdict(path: Path, verdict_col: str = "verdict") -> dict[str, str]:
    out: dict[str, str] = {}
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            v = (row.get(verdict_col) or "").strip().lower()
            if v in VALID:
                out[row["edge_id"]] = v
    return out


def _binary(v: str) -> str:
    return "correct" if v == "correct" else "not"


def kappa(pairs: list[tuple[str, str]]) -> dict:
    n = len(pairs)
    if n == 0:
        return {"n": 0, "po": 0.0, "pe": 0.0, "kappa": 0.0}
    po = sum(1 for a, b in pairs if a == b) / n
    ca, cb = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    pe = sum((ca[k] / n) * (cb[k] / n) for k in set(ca) | set(cb))
    k = (po - pe) / (1 - pe) if pe < 1 else 0.0
    return {"n": n, "po": round(po, 4), "pe": round(pe, 4), "kappa": round(k, 4)}


def section(a: dict[str, str], b: dict[str, str], ids: list[str]) -> dict:
    three = [(a[i], b[i]) for i in ids]
    binary = [(_binary(a[i]), _binary(b[i])) for i in ids]
    bk, tk = kappa(binary), kappa(three)
    # 二元类别严重不均衡（pe 趋近 1，或 po≈pe 且 pe>0.95）时 κ 退化，不代表一致性差
    degenerate = bk["pe"] >= 0.9999 or (abs(bk["po"] - bk["pe"]) < 1e-9 and bk["pe"] > 0.95)
    bk["binary_degenerate"] = degenerate
    if degenerate:
        bk["binary_note"] = (
            "二元 κ 因类别严重不均衡而退化（correct 样本近乎缺失），κ=0 不代表一致性差；"
            f"二元一致率 po={bk['po']}，请以三类 κ 为准。"
        )
    return {"n": len(ids), "binary": bk, "three_class": tk}


def main() -> None:
    A = _load_verdict(A_CSV)
    B = _load_verdict(B_CSV)
    C = _load_verdict(C_CSV)
    D = _load_verdict(D_CSV)
    G1 = _load_verdict(G1_CSV)
    G2 = _load_verdict(G2_CSV)
    adj = _load_verdict(ADJ_CSV)
    spot = _load_verdict(SPOT_CSV, verdict_col="arbiter_verdict")
    H = _load_verdict(REST_CSV, verdict_col="verdict")

    ids_ab = sorted(set(A) & set(B))
    ids_cd = sorted(set(C) & set(D))
    ids_rest = sorted(set(G1) & set(G2) & set(H))

    # 24 条仲裁/抽检复核边 = 14 分歧仲裁 + 10 抽检
    arbiter: dict[str, str] = {**adj, **spot}
    ids_arb = sorted(set(arbiter) & set(A) & set(B))

    report: dict = {
        "meta": {
            "scope": "inter-rater reliability among AI review channels; AI-only review",
            "review_domain": 86,
            "independent_channels_n": 24,
            "rest_batch_n": 48,
        },
        "A_vs_B": section(A, B, ids_ab),
        "C_vs_D": section(C, D, ids_cd),
        "A_vs_C": section(A, C, ids_cd),
        "B_vs_D": section(B, D, ids_cd),
        "G1_vs_G2": section(G1, G2, ids_rest),
        "H_vs_G1": section(H, G1, ids_rest),
        "H_vs_G2": section(H, G2, ids_rest),
    }

    # 三路（A/B/C）在 24 条上完全一致率（不是 κ）
    three_agree = sum(1 for i in ids_cd if A[i] == B[i] == C[i])
    report["three_way_full_agreement"] = {
        "n": len(ids_cd),
        "labels": ["A", "B", "C"],
        "agree": three_agree,
        "agreement_rate": round(three_agree / len(ids_cd), 4) if ids_cd else 0.0,
    }

    # 仲裁判定 vs A/B 二元共识一致率（共识：A、B 同时判 correct 才算 correct）
    def _consensus(i: str) -> str:
        return "correct" if A[i] == "correct" and B[i] == "correct" else "not"

    arb_bin = {i: _binary(arbiter[i]) for i in ids_arb}
    cons_bin = {i: _consensus(i) for i in ids_arb}
    agree_cons = sum(1 for i in ids_arb if arb_bin[i] == cons_bin[i])
    agree_a = sum(1 for i in ids_arb if arb_bin[i] == _binary(A[i]))
    agree_b = sum(1 for i in ids_arb if arb_bin[i] == _binary(B[i]))
    report["arbiter_vs_consensus"] = {
        "n": len(ids_arb),
        "agreement_rate": round(agree_cons / len(ids_arb), 4) if ids_arb else 0.0,
        "definition": "binary labels; consensus = both A and B judged correct",
        "arbiter_vs_A_binary": round(agree_a / len(ids_arb), 4) if ids_arb else 0.0,
        "arbiter_vs_B_binary": round(agree_b / len(ids_arb), 4) if ids_arb else 0.0,
        "agree": agree_cons,
    }

    # 抽检命中率与 AI 一起错清单
    spot_rows: list[dict] = []
    with SPOT_CSV.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            spot_rows.append(row)
    hits = sum(1 for r in spot_rows if (r.get("ab_hit") or "").strip() == "1")
    all_wrong = [
        {"edge_id": r["edge_id"], "reason": (r.get("note") or "").strip()}
        for r in spot_rows
        if (r.get("ai_all_wrong") or "").strip() == "1"
    ]
    report["spotcheck"] = {
        "n": len(spot_rows),
        "hit": hits,
        "hit_rate": round(hits / len(spot_rows), 4) if spot_rows else 0.0,
        "ai_all_wrong": all_wrong,
    }

    report["verdict_counts"] = {
        "A": dict(Counter(A.values())),
        "B": dict(Counter(B.values())),
        "C": dict(Counter(C.values())),
        "D": dict(Counter(D.values())),
        "G1": dict(Counter(G1.values())),
        "G2": dict(Counter(G2.values())),
        "arbiter": dict(Counter(arbiter.values())),
        "H": dict(Counter(H.values())),
    }

    (BASE / "kappa_ai.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ---- markdown ----
    def _kline(label: str, sec: dict) -> list[str]:
        b, t = sec["binary"], sec["three_class"]
        lines = [
            f"### {label}（n={sec['n']}）",
            f"- 二元 κ（correct vs 非）：**{b['kappa']}**（po={b['po']}, pe={b['pe']}）",
            f"- 三类 κ：**{t['kappa']}**（po={t['po']}, pe={t['pe']}）",
        ]
        if b.get("binary_degenerate"):
            lines.append(f"- 说明：{b['binary_note']}")
        lines.append("")
        return lines

    lines: list[str] = [
        "AI 评审 κ（inter-rater reliability among AI review channels），非人工 κ；本批无人工标注。",
        "",
        "# AI 评审通道一致性报告",
        "",
        f"- 评审域：{report['meta']['review_domain']} 条；C/D 复核样本：{report['meta']['independent_channels_n']} 条；"
        f"G1/G2/H 补审样本：{report['meta']['rest_batch_n']} 条。",
        "- 二元口径：correct vs 非（uncertain/wrong 合并）；三类口径：correct / uncertain / wrong。",
        "",
        "## 通道间 κ",
        "",
        *_kline("A_vs_B", report["A_vs_B"]),
        *_kline("C_vs_D", report["C_vs_D"]),
        *_kline("A_vs_C", report["A_vs_C"]),
        *_kline("B_vs_D", report["B_vs_D"]),
        *_kline("G1_vs_G2", report["G1_vs_G2"]),
        *_kline("H_vs_G1", report["H_vs_G1"]),
        *_kline("H_vs_G2", report["H_vs_G2"]),
        "## 三路完全一致率（A、B、C，n=24）",
        "",
        f"- 完全一致：{report['three_way_full_agreement']['agree']}/{report['three_way_full_agreement']['n']}"
        f"，一致率 **{report['three_way_full_agreement']['agreement_rate']}**（非 κ）。",
        "",
        "## 仲裁 vs A/B 二元共识（n=24）",
        "",
        f"- 一致率 **{report['arbiter_vs_consensus']['agreement_rate']}**"
        f"（共识定义：A、B 同时判 correct 才记 correct）。",
        f"- 仲裁 vs A 二元一致率：{report['arbiter_vs_consensus']['arbiter_vs_A_binary']}；"
        f"仲裁 vs B 二元一致率：{report['arbiter_vs_consensus']['arbiter_vs_B_binary']}。",
        "",
        "## 抽检结果",
        "",
        f"- 抽检命中率：**{report['spotcheck']['hit']}/{report['spotcheck']['n']}**"
        f"（hit_rate={report['spotcheck']['hit_rate']}）。",
        f"- AI 一起错（ai_all_wrong）共 {len(all_wrong)} 条：",
        "",
    ]
    for item in all_wrong:
        lines.append(f"  - {item['edge_id']}：{item['reason']}")
    lines += ["", "## 评审域偏差声明", "", f"- {DOMAIN_BIAS_CAVEAT}", ""]

    (BASE / "kappa_ai.md").write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps({
        "A_vs_B": report["A_vs_B"]["binary"]["kappa"],
        "C_vs_D": report["C_vs_D"]["binary"]["kappa"],
        "G1_vs_G2_three": report["G1_vs_G2"]["three_class"]["kappa"],
        "spotcheck_hit": f"{hits}/{len(spot_rows)}",
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()

"""ontology_v2 跑批脚手架核心（纯逻辑：命名/索引/证据匹配/缓存键/P-R-F1/步骤计划）。

真实 DB/LLM 编排在 scripts/netqa_ontology_v2_run.py；这里只放可单测的纯函数。
"""

from __future__ import annotations

import hashlib
from typing import Any

STEPS: tuple[str, ...] = ("annotate", "extract", "judge-pending", "export-sync", "intrinsic-eval")


def concept_id_for(name: str) -> str:
    """为 LLM 新抽概念生成稳定、合法 NCName 的 id（NET_V2_ + sha1 前 10）。"""
    h = hashlib.sha1((name or "").strip().encode("utf-8")).hexdigest()[:10]
    return "NET_V2_" + h


def build_name_index(concepts: list[dict[str, Any]]) -> dict[str, str]:
    """构建 name/alias -> concept_id 索引（先到先得，让既有概念优先命中）。"""
    idx: dict[str, str] = {}
    for c in concepts or []:
        cid = str(c.get("id") or "")
        if not cid:
            continue
        keys = [c.get("name")] + list(c.get("aliases") or [])
        for k in keys:
            kk = str(k or "").strip()
            if kk:
                idx.setdefault(kk, cid)
    return idx


def match_evidence_chunk_ids(quote: str, chunks: list[dict[str, Any]], limit: int = 3) -> list[str]:
    """在给定 batch 切片里找出包含 evidence_quote 连续子串的 chunk id。"""
    q = (quote or "").strip()
    if not q:
        return []
    out: list[str] = []
    for c in chunks or []:
        content = c.get("content") or ""
        if q in content:
            cid = str(c.get("id") or "")
            if cid:
                out.append(cid)
        if len(out) >= limit:
            break
    return out


def cache_key(*parts: Any) -> str:
    """确定性缓存键（用于 extract/judge 的 JSONL 断点续跑）。"""
    raw = "|".join(str(p) for p in parts)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def prf1(pred: set[tuple[str, str, str]], gold: set[tuple[str, str, str]]) -> dict[str, Any]:
    """三方案内在评测的 Precision/Recall/F1（元素为 (source_id,target_id,relation_type)）。"""
    tp = len(pred & gold)
    precision = tp / len(pred) if pred else 0.0
    recall = tp / len(gold) if gold else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    return {"precision": round(precision, 4), "recall": round(recall, 4), "f1": round(f1, 4),
            "tp": tp, "pred": len(pred), "gold": len(gold)}


def restrict_to_domain(
    pred: set[tuple[str, str, str]],
    gold: set[tuple[str, str, str]],
    universe: set[tuple[str, str, str]],
) -> tuple[set[tuple[str, str, str]], set[tuple[str, str, str]], set[tuple[str, str, str]]]:
    """把预测集与金标集约束到盲审评审域 ``universe`` 内。

    返回 ``(pred∩U, gold∩U, U)``；``universe`` 为空时返回空集而不是抛异常，
    便于在评审域缺失时安全降级。
    """
    u = set(universe) if universe else set()
    if not u:
        return set(), set(), set()
    return set(pred) & u, set(gold) & u, u


def eval_in_domain(
    pred: set[tuple[str, str, str]],
    gold: set[tuple[str, str, str]],
    universe: set[tuple[str, str, str]],
) -> dict[str, Any]:
    """在评审域内计算 P/R/F1，并附带域内计数；universe 为空时全部记 0。"""
    pred_u, gold_u, u = restrict_to_domain(pred, gold, universe)
    metrics = prf1(pred_u, gold_u)
    metrics["universe_size"] = len(u)
    metrics["pred_in_domain"] = len(pred_u)
    metrics["gold_in_domain"] = len(gold_u)
    return metrics


RELATION_TYPES: tuple[str, ...] = (
    "PrerequisiteOf",
    "ContrastsWith",
    "PartOf",
    "ImplementedBy",
    "SolvesProblem",
)


def eval_by_relation_type(
    pred: set[tuple[str, str, str]],
    gold: set[tuple[str, str, str]],
    universe: set[tuple[str, str, str]],
) -> dict[str, dict[str, Any]]:
    """按五类关系分别计算域内 P/R/F1。

    每个类型给出 ``universe_n / gold_n / pred_n / tp_n / precision / recall / f1``；
    分母为 0 时指标记 0，并在 ``note`` 中标 ``no_gold``（该类型无金标）或
    ``no_pred``（该类型无域内预测）。
    """
    pred_u, gold_u, u = restrict_to_domain(pred, gold, universe)
    out: dict[str, dict[str, Any]] = {}
    for rt in RELATION_TYPES:
        u_rt = {t for t in u if t[2] == rt}
        g_rt = {t for t in gold_u if t[2] == rt}
        p_rt = {t for t in pred_u if t[2] == rt}
        tp = len(p_rt & g_rt)
        precision = tp / len(p_rt) if p_rt else 0.0
        recall = tp / len(g_rt) if g_rt else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
        notes = []
        if not g_rt:
            notes.append("no_gold")
        if not p_rt:
            notes.append("no_pred")
        out[rt] = {
            "universe_n": len(u_rt),
            "gold_n": len(g_rt),
            "pred_n": len(p_rt),
            "tp_n": tp,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "note": ";".join(notes),
        }
    return out

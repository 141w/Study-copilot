"""Stage 2：逻辑公理约束校验（C1-C3）与教学推理规则（R1-R3）。

对应任务书「确定领域知识类别、实体、关系、逻辑约束等，编写相关推理规则」。

## 为什么约束与推理必须分开（计划 §3.3 第 5 条纠偏）

v2.0 曾把两者混在一起写，导致「校验」和「推导」边界不清：

* **约束（Validation）**是静态检查——本体必须满足的公理。违反它就是建模错误，
  应当被拒绝或修复，不产生新知识；
* **推理（Reasoning）**是动态推导——从已知断言导出隐含的新三元组，
  产生的是新知识，应当显式标注来源供人审。

混在一起的后果是：推理出来的边和原始抽取边无法区分，论文里说不清
「哪些是抽出来的、哪些是推出来的」——而这是答辩必问项。

## 三条约束

| 编号 | 规则 | 形式化 | 作用 |
|---|---|---|---|
| C1 | 值域类型约束 | solvesProblem(x,y) implies State(y) | 拦截把协议/算法误作异常状态的非法边 |
| C2 | 强先修反对称无环 | strongPrerequisiteOf(x,y) implies not strongPrerequisiteOf(y,x) + Kahn | 保证先修支架回溯严格有向无环 |
| C3 | 先修与对比不相交 | strongPrerequisiteOf AND contrastsWith implies bottom | 拦截同一概念对既纵向先修又横向对比 |

## 三条推理规则

| 编号 | 规则 | 形式化 | 作用 |
|---|---|---|---|
| R1 | 易混对比对称补全 | contrastsWith(x,y) implies contrastsWith(y,x) | 单向标注后自动补全反向消歧触发边 |
| R2 | 多跳先修传递推导 | strongPrerequisiteOf(x,y) AND strongPrerequisiteOf(y,z) implies ancestralPrerequisiteOf(x,z) | 推导跨章节前置链路 |
| R3 | 跨层排障归因链 | implementedBy(m,a) AND solvesProblem(a,s) implies mitigatesState(m,s) | 由机制到算法到异常推导排障语义 |
"""

from __future__ import annotations

import logging
from collections import defaultdict, deque
from collections.abc import Iterable
from typing import Any

from app.ontology.constraints import (
    SOLVES_PROBLEM_RANGE_TYPE,
    check_acyclic_and_asymmetric,
    check_property_disjointness,
    check_value_range_constraint,
    validate_all_constraints,
)

logger = logging.getLogger(__name__)

INFERENCE_RULE_VERSIONS: dict[str, str] = {"R1": "1.0.0", "R2": "1.0.0", "R3": "1.0.0"}


def relation_edge_key(relation: dict[str, Any]) -> str:
    return f"{relation.get('relation_type')}:{relation.get('source_id')}->{relation.get('target_id')}"


# ── R1 易混对比对称补全 ───────────────────────────────────────────


def infer_contrast_symmetry(
    relations: Iterable[dict[str, Any]],
    *,
    active_only: bool = True,
) -> list[dict[str, Any]]:
    """R1：contrastsWith(x,y) 推出 contrastsWith(y,x)。

    只补缺失的反向边，不重复产出。产出的边带 signal=r1_symmetry，
    与原始抽取边可区分——论文里要说清哪些是推出来的。
    """
    existing: set[tuple[str, str]] = set()
    source: list[dict[str, Any]] = []
    for r in relations:
        if r.get("relation_type") != "ContrastsWith":
            continue
        if active_only and (r.get("status") or "pending") != "active":
            continue
        s = r.get("source_id") or ""
        t = r.get("target_id") or ""
        if not s or not t or s == t:
            continue
        existing.add((s, t))
        source.append(r)

    inferred: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for r in source:
        s, t = r.get("source_id") or "", r.get("target_id") or ""
        rev = (t, s)
        if rev in existing or rev in seen:
            continue
        seen.add(rev)
        inferred.append(
            {
                "source_id": t,
                "target_id": s,
                "relation_type": "ContrastsWith",
                "strength": r.get("strength") or "weak",
                "status": "inferred",
                "confidence": float(r.get("confidence") or 0.0),
                "signal": "r1_symmetry",
                "evidence_chunk_ids": list(r.get("evidence_chunk_ids") or []),
                "derived_from": r.get("id") or f"{s}->{t}",
                "depends_on_edge_keys": [relation_edge_key(r)],
            }
        )
    return inferred


# ── R2 多跳先修传递推导 ───────────────────────────────────────────


def infer_prerequisite_transitivity(
    relations: Iterable[dict[str, Any]],
    *,
    max_hops: int = 2,
    active_only: bool = True,
) -> list[dict[str, Any]]:
    """R2：强先修传递，推出 ancestralPrerequisiteOf。

    只推 strong 边，且只推「跨章节」的隐含链路（同章节内的先修
    多半已被显式标注，推出来是噪声）。max_hops 限制传递深度，
    与检索端 scaffold_max_hops 默认值一致。

    产出的关系类型是 ancestralPrerequisiteOf（不是 PrerequisiteOf）——
    这样它不会反过来参与 C2 的无环校验，也不会被检索端当成直接先修边。
    """
    direct: dict[str, set[str]] = defaultdict(set)
    existing_pairs: set[tuple[str, str]] = set()
    edge_meta: dict[tuple[str, str], dict[str, Any]] = {}

    for r in relations:
        if r.get("relation_type") != "PrerequisiteOf":
            continue
        if (r.get("strength") or "") != "strong":
            continue
        if active_only and (r.get("status") or "pending") != "active":
            continue
        s = r.get("source_id") or ""
        t = r.get("target_id") or ""
        if not s or not t or s == t:
            continue
        direct[s].add(t)
        existing_pairs.add((s, t))
        edge_meta[(s, t)] = r

    inferred: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for start in sorted(direct):
        # BFS，记录深度；深度 1 是直接边（跳过），>=2 才是传递推出的
        depth: dict[str, int] = {start: 0}
        paths: dict[str, tuple[str, ...]] = {start: ()}
        queue = deque([start])
        while queue:
            node = queue.popleft()
            d = depth[node]
            if d >= max_hops:
                continue
            for nxt in sorted(direct.get(node, ())):
                nd = d + 1
                if nxt == start:
                    continue  # 自环不该推
                if nxt not in depth or depth[nxt] > nd:
                    depth[nxt] = nd
                    paths[nxt] = paths[node] + (f"PrerequisiteOf:{node}->{nxt}",)
                    queue.append(nxt)
                if nd < 2:
                    continue  # 深度 1 = 直接边，不是推理产物
                pair = (start, nxt)
                if pair in existing_pairs or pair in seen:
                    continue
                seen.add(pair)
                src_edge = edge_meta.get((node, nxt), {})
                inferred.append(
                    {
                        "source_id": start,
                        "target_id": nxt,
                        "relation_type": "ancestralPrerequisiteOf",
                        "strength": "weak",
                        "status": "inferred",
                        "confidence": round(float(src_edge.get("confidence") or 0.0) * 0.9, 4),
                        "signal": "r2_transitivity",
                        "hops": nd,
                        "evidence_chunk_ids": list(src_edge.get("evidence_chunk_ids") or []),
                        "derived_from": f"{node}->{nxt}",
                        "depends_on_edge_keys": list(paths[nxt]),
                    }
                )
    return inferred


# ── R3 跨层排障归因链 ─────────────────────────────────────────────


def infer_mitigation_chain(
    relations: Iterable[dict[str, Any]],
    *,
    active_only: bool = True,
) -> list[dict[str, Any]]:
    """R3：implementedBy(m,a) AND solvesProblem(a,s) 推出 mitigatesState(m,s)。

    教学意义：学生问「某机制怎么解决某故障」时，即使没有人直接标注过
    机制到异常的边，也能沿「机制实现算法、算法解决异常」两步推出来，
    把排障知识补全——这是纯规则抽取做不到的跨层关联。
    """
    impl: dict[str, set[str]] = defaultdict(set)
    solves: dict[str, set[str]] = defaultdict(set)
    impl_meta: dict[tuple[str, str], dict[str, Any]] = {}
    solve_meta: dict[tuple[str, str], dict[str, Any]] = {}

    for r in relations:
        if active_only and (r.get("status") or "pending") != "active":
            continue
        rt = r.get("relation_type")
        s = r.get("source_id") or ""
        t = r.get("target_id") or ""
        if not s or not t:
            continue
        if rt == "ImplementedBy":
            impl[s].add(t)
            impl_meta[(s, t)] = r
        elif rt == "SolvesProblem":
            solves[s].add(t)
            solve_meta[(s, t)] = r

    inferred: list[dict[str, Any]] = []
    for mechanism in sorted(impl):
        for algo in sorted(impl[mechanism]):
            if algo not in solves:
                continue
            for state in sorted(solves[algo]):
                if state == mechanism:
                    continue
                e1 = impl_meta.get((mechanism, algo), {})
                e2 = solve_meta.get((algo, state), {})
                conf = min(
                    float(e1.get("confidence") or 0.0),
                    float(e2.get("confidence") or 0.0),
                )
                evidence = list(e1.get("evidence_chunk_ids") or []) + list(
                    e2.get("evidence_chunk_ids") or []
                )
                inferred.append(
                    {
                        "source_id": mechanism,
                        "target_id": state,
                        "relation_type": "mitigatesState",
                        "strength": "weak",
                        "status": "inferred",
                        "confidence": round(conf, 4),
                        "signal": "r3_mitigation_chain",
                        "evidence_chunk_ids": evidence[:10],
                        "derived_from": f"{mechanism}->{algo}->{state}",
                        "depends_on_edge_keys": [
                            relation_edge_key(e1),
                            relation_edge_key(e2),
                        ],
                    }
                )
    return inferred


def infer_all(
    relations: Iterable[dict[str, Any]],
    *,
    active_only: bool = True,
    max_hops: int = 2,
) -> dict[str, list[dict[str, Any]]]:
    """跑齐 R1-R3，按规则名归组返回。

    全部产出的边 status 都是 inferred——调用方若要入库，
    必须显式决定是转 active 还是留给人工终审，不能默认放行。
    """
    rels = list(relations)
    return {
        "r1_contrast_symmetry": infer_contrast_symmetry(rels, active_only=active_only),
        "r2_prerequisite_transitivity": infer_prerequisite_transitivity(
            rels, max_hops=max_hops, active_only=active_only
        ),
        "r3_mitigation_chain": infer_mitigation_chain(rels, active_only=active_only),
    }


def reasoning_report(
    relations: Iterable[dict[str, Any]],
    concepts_by_id: dict[str, dict[str, Any]],
    *,
    active_only: bool = True,
) -> dict[str, Any]:
    """一次性产出约束校验 + 推理边，供 Tab 3 展示与论文取数。"""
    rels = list(relations)
    validation = validate_all_constraints(rels, concepts_by_id)
    inference = infer_all(rels, active_only=active_only)
    inferred_counts = {k: len(v) for k, v in inference.items()}
    return {
        "validation": validation,
        "inference": inference,
        "inferred_counts": inferred_counts,
        "inferred_total": sum(inferred_counts.values()),
    }

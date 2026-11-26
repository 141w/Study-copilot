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

logger = logging.getLogger(__name__)

#: C1：solvesProblem 的合法目标类型。
SOLVES_PROBLEM_RANGE_TYPE = "STATE"


def _norm_type(value: Any) -> str:
    return str(value or "").strip().upper()


# ── C1 值域类型约束 ────────────────────────────────────────────────


def check_value_range_constraint(
    relations: Iterable[dict[str, Any]],
    concepts_by_id: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """C1：solvesProblem 的目标必须是 State 类型个体。

    违反即建模错误——把协议/算法误当成异常状态挂上去，
    会让 R3 推理产出无意义的排障边。
    """
    violations: list[dict[str, Any]] = []
    checked = 0
    for r in relations:
        if r.get("relation_type") != "SolvesProblem":
            continue
        checked += 1
        target = concepts_by_id.get(r.get("target_id") or "")
        if target is None:
            violations.append({**r, "reason": "target_concept_missing"})
            continue
        t = _norm_type(target.get("type"))
        if t != SOLVES_PROBLEM_RANGE_TYPE:
            violations.append({**r, "reason": "target_not_state", "target_type": t})
    return {
        "rule": "C1",
        "checked": checked,
        "violations": violations,
        "passed": not violations,
    }


# ── C2 强先修反对称 + 无环 ────────────────────────────────────────


def _build_directed_graph(
    relations: Iterable[dict[str, Any]],
    relation_type: str = "PrerequisiteOf",
    strong_only: bool = True,
) -> dict[str, set[str]]:
    """建有向图：source -> {targets}。

    strong_only=True 只收 strength=strong 的边——C2 管的是强先修，
    （弱边本就允许成环，它们在 adjudicate 阶段会被处置）。
    """
    graph: dict[str, set[str]] = defaultdict(set)
    for r in relations:
        if r.get("relation_type") != relation_type:
            continue
        if strong_only and (r.get("strength") or "") != "strong":
            continue
        src = r.get("source_id") or ""
        tgt = r.get("target_id") or ""
        if src and tgt and src != tgt:
            graph[src].add(tgt)
            graph.setdefault(tgt, set())
    return dict(graph)


def find_cycles_kahn(graph: dict[str, set[str]]) -> list[list[str]]:
    """Kahn 拓扑排序找环。返回环上节点列表（可能多个）。

    与 ontology.py 的 find_cycles 同算法，但这里独立实现，
    因为约束校验要能对「任意关系子集」跑（不只全量）。
    """
    indeg: dict[str, int] = {n: 0 for n in graph}
    for src, tgts in graph.items():
        for t in tgts:
            indeg[t] = indeg.get(t, 0) + 1

    queue = deque(sorted(n for n, d in indeg.items() if d == 0))
    visited = 0
    while queue:
        n = queue.popleft()
        visited += 1
        for t in sorted(graph.get(n, ())):
            indeg[t] -= 1
            if indeg[t] == 0:
                queue.append(t)

    if visited == len(indeg):
        return []
    remaining = sorted(n for n, d in indeg.items() if d > 0)
    return [remaining] if remaining else []


def check_acyclic_and_asymmetric(
    relations: Iterable[dict[str, Any]],
) -> dict[str, Any]:
    """C2：强先修必须反对称且无环。

    两项都查：
    * 反对称——存在 (x,y) 又存在 (y,x) 即违反（这是 2-环，Kahn 也会抓到，
      但单独报出来更利于人工定位「到底哪一对写反了」）；
    * 无环——Kahn 检出所有无法消解的节点。
    """
    rels = list(relations)
    strong = [r for r in rels if (r.get("strength") or "") == "strong"]

    asymmetric_violations: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for r in strong:
        if r.get("relation_type") != "PrerequisiteOf":
            continue
        pair = (r.get("source_id") or "", r.get("target_id") or "")
        if (pair[1], pair[0]) in seen:
            asymmetric_violations.append({**r, "reason": "asymmetric_violation"})
        seen.add(pair)

    graph = _build_directed_graph(strong, "PrerequisiteOf", strong_only=True)
    cycles = find_cycles_kahn(graph)

    violations = asymmetric_violations + [
        {"reason": "cycle", "nodes": c} for c in cycles
    ]
    return {
        "rule": "C2",
        "checked": len(strong),
        "asymmetric_violations": asymmetric_violations,
        "cycles": cycles,
        "violations": violations,
        "passed": not violations,
    }


# ── C3 先修与对比不相交 ───────────────────────────────────────────


def check_property_disjointness(
    relations: Iterable[dict[str, Any]],
) -> dict[str, Any]:
    """C3：同一概念对不能既是强先修又是易混对比。

    逻辑冲突——纵向的「必须先学」与横向的「容易混淆」互斥，
    同时挂上说明抽取阶段把关系类型判错了。
    """
    prereq: set[tuple[str, str]] = set()
    contrast: set[tuple[str, str]] = set()
    for r in relations:
        rt = r.get("relation_type")
        pair = (r.get("source_id") or "", r.get("target_id") or "")
        if rt == "PrerequisiteOf" and (r.get("strength") or "") == "strong":
            prereq.add(pair)
        elif rt == "ContrastsWith":
            # 对比是对称的，两个方向都算冲突
            contrast.add(pair)
            contrast.add((pair[1], pair[0]))

    conflicts = sorted(prereq & contrast)
    violations = [
        {"source_id": s, "target_id": t, "reason": "prereq_and_contrast"}
        for s, t in conflicts
    ]
    return {
        "rule": "C3",
        "checked": len(prereq) + len(contrast),
        "conflicts": conflicts,
        "violations": violations,
        "passed": not violations,
    }


def validate_all_constraints(
    relations: Iterable[dict[str, Any]],
    concepts_by_id: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """跑齐 C1-C3，返回汇总。

    这是 Stage 2 验收门禁「C1-C3 违例数为 0」的入口。
    """
    rels = list(relations)
    results = [
        check_value_range_constraint(rels, concepts_by_id),
        check_acyclic_and_asymmetric(rels),
        check_property_disjointness(rels),
    ]
    total_violations = sum(len(r["violations"]) for r in results)
    return {
        "rules": results,
        "total_violations": total_violations,
        "passed": total_violations == 0,
    }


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
        inferred.append({
            "source_id": t,
            "target_id": s,
            "relation_type": "ContrastsWith",
            "strength": r.get("strength") or "weak",
            "status": "inferred",
            "confidence": float(r.get("confidence") or 0.0),
            "signal": "r1_symmetry",
            "evidence_chunk_ids": list(r.get("evidence_chunk_ids") or []),
            "derived_from": r.get("id") or f"{s}->{t}",
        })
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
                    queue.append(nxt)
                if nd < 2:
                    continue  # 深度 1 = 直接边，不是推理产物
                pair = (start, nxt)
                if pair in existing_pairs or pair in seen:
                    continue
                seen.add(pair)
                src_edge = edge_meta.get((node, nxt), {})
                inferred.append({
                    "source_id": start,
                    "target_id": nxt,
                    "relation_type": "ancestralPrerequisiteOf",
                    "strength": "weak",
                    "status": "inferred",
                    "confidence": round(
                        float(src_edge.get("confidence") or 0.0) * 0.9, 4
                    ),
                    "signal": "r2_transitivity",
                    "hops": nd,
                    "evidence_chunk_ids": list(src_edge.get("evidence_chunk_ids") or []),
                    "derived_from": f"{node}->{nxt}",
                })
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
                inferred.append({
                    "source_id": mechanism,
                    "target_id": state,
                    "relation_type": "mitigatesState",
                    "strength": "weak",
                    "status": "inferred",
                    "confidence": round(conf, 4),
                    "signal": "r3_mitigation_chain",
                    "evidence_chunk_ids": evidence[:10],
                    "derived_from": f"{mechanism}->{algo}->{state}",
                })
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


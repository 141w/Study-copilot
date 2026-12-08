"""Unified pure-function implementations of ontology constraints C1-C3.

The batch API preserves the historical reasoning.py report contract. The
incremental API preserves the historical actions.py active-graph semantics and
exact user-facing error messages. This module has no database or HTTP
dependencies; callers provide already-loaded relation and concept mappings.
"""

from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Iterable, Mapping
from typing import Any

SOLVES_PROBLEM_RANGE_TYPE = "STATE"

RULE_VERSIONS: dict[str, str] = {
    "C1": "1.0.0",
    "C2": "1.0.0",
    "C3": "1.0.0",
}

Relation = Mapping[str, Any]
Concept = Mapping[str, Any]


def _norm_type(value: Any) -> str:
    return str(value or "").strip().upper()


def _build_directed_graph(
    relations: Iterable[Relation],
    relation_type: str = "PrerequisiteOf",
    strong_only: bool = True,
) -> dict[str, set[str]]:
    graph: dict[str, set[str]] = defaultdict(set)
    for relation in relations:
        if relation.get("relation_type") != relation_type:
            continue
        if strong_only and (relation.get("strength") or "") != "strong":
            continue
        source = relation.get("source_id") or ""
        target = relation.get("target_id") or ""
        if source and target and source != target:
            graph[source].add(target)
            graph.setdefault(target, set())
    return dict(graph)


def _find_cycles_kahn(graph: dict[str, set[str]]) -> list[list[str]]:
    indegree: dict[str, int] = {node: 0 for node in graph}
    for targets in graph.values():
        for target in targets:
            indegree[target] = indegree.get(target, 0) + 1

    queue = deque(sorted(node for node, degree in indegree.items() if degree == 0))
    visited = 0
    while queue:
        node = queue.popleft()
        visited += 1
        for target in sorted(graph.get(node, ())):
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)

    if visited == len(indegree):
        return []
    remaining = sorted(node for node, degree in indegree.items() if degree > 0)
    return [remaining] if remaining else []


def _find_cycles_dfs(relations: Iterable[Relation]) -> list[list[str]]:
    """Historical DFS cycle format used by incremental action errors."""

    graph: dict[str, list[str]] = defaultdict(list)
    for relation in relations:
        if (
            relation.get("strength") != "strong"
            or relation.get("relation_type") != "PrerequisiteOf"
        ):
            continue
        graph[relation["source_id"]].append(relation["target_id"])

    state: dict[str, int] = {}
    cycles: list[list[str]] = []

    def visit(node: str, stack: list[str]) -> None:
        state[node] = 1
        stack.append(node)
        for next_node in graph.get(node, []):
            if state.get(next_node, 0) == 0:
                visit(next_node, stack)
            elif state.get(next_node) == 1 and next_node in stack:
                cycles.append(stack[stack.index(next_node) :] + [next_node])
        stack.pop()
        state[node] = 2

    for node in list(graph):
        if state.get(node, 0) == 0:
            visit(node, [])
    return cycles


def check_value_range_constraint(
    relations: Iterable[Relation],
    concepts_by_id: Mapping[str, Concept],
) -> dict[str, Any]:
    """C1 batch contract: every supplied SolvesProblem target must be State."""

    violations: list[dict[str, Any]] = []
    checked = 0
    for relation in relations:
        if relation.get("relation_type") != "SolvesProblem":
            continue
        checked += 1
        target = concepts_by_id.get(relation.get("target_id") or "")
        if target is None:
            violations.append({**relation, "reason": "target_concept_missing"})
            continue
        target_type = _norm_type(target.get("type"))
        if target_type != SOLVES_PROBLEM_RANGE_TYPE:
            violations.append(
                {
                    **relation,
                    "reason": "target_not_state",
                    "target_type": target_type,
                }
            )
    return {
        "rule": "C1",
        "checked": checked,
        "violations": violations,
        "passed": not violations,
    }


def check_acyclic_and_asymmetric(relations: Iterable[Relation]) -> dict[str, Any]:
    """C2 batch contract: strong PrerequisiteOf must be asymmetric and acyclic."""

    rels = list(relations)
    strong = [relation for relation in rels if (relation.get("strength") or "") == "strong"]

    asymmetric_violations: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for relation in strong:
        if relation.get("relation_type") != "PrerequisiteOf":
            continue
        pair = (relation.get("source_id") or "", relation.get("target_id") or "")
        if (pair[1], pair[0]) in seen:
            asymmetric_violations.append({**relation, "reason": "asymmetric_violation"})
        seen.add(pair)

    graph = _build_directed_graph(strong, "PrerequisiteOf", strong_only=True)
    cycles = _find_cycles_kahn(graph)
    violations = asymmetric_violations + [{"reason": "cycle", "nodes": cycle} for cycle in cycles]
    return {
        "rule": "C2",
        "checked": len(strong),
        "asymmetric_violations": asymmetric_violations,
        "cycles": cycles,
        "violations": violations,
        "passed": not violations,
    }


def check_property_disjointness(relations: Iterable[Relation]) -> dict[str, Any]:
    """C3 batch contract: strong PrerequisiteOf and ContrastsWith are disjoint."""

    prerequisite: set[tuple[str, str]] = set()
    contrast: set[tuple[str, str]] = set()
    for relation in relations:
        relation_type = relation.get("relation_type")
        pair = (relation.get("source_id") or "", relation.get("target_id") or "")
        if relation_type == "PrerequisiteOf" and (relation.get("strength") or "") == "strong":
            prerequisite.add(pair)
        elif relation_type == "ContrastsWith":
            contrast.add(pair)
            contrast.add((pair[1], pair[0]))

    conflicts = sorted(prerequisite & contrast)
    violations = [
        {"source_id": source, "target_id": target, "reason": "prereq_and_contrast"}
        for source, target in conflicts
    ]
    return {
        "rule": "C3",
        "checked": len(prerequisite) + len(contrast),
        "conflicts": conflicts,
        "violations": violations,
        "passed": not violations,
    }


def validate_all_constraints(
    relations: Iterable[Relation],
    concepts_by_id: Mapping[str, Concept],
) -> dict[str, Any]:
    """Run C1-C3 with the historical batch report shape and ordering."""

    rels = list(relations)
    results = [
        check_value_range_constraint(rels, concepts_by_id),
        check_acyclic_and_asymmetric(rels),
        check_property_disjointness(rels),
    ]
    total_violations = sum(len(result["violations"]) for result in results)
    return {
        "rules": results,
        "total_violations": total_violations,
        "passed": total_violations == 0,
    }


def validate_c1(
    candidate: Relation,
    concept_types: Mapping[str, str | None],
) -> str | None:
    """Validate the SolvesProblem range using exact action semantics."""

    if candidate.get("relation_type") != "SolvesProblem":
        return None
    target_id = candidate.get("target_id") or ""
    target_type = concept_types.get(target_id)
    if target_type != SOLVES_PROBLEM_RANGE_TYPE:
        return f"C1 违例：SolvesProblem 的目标必须是 State 概念（当前 {target_id}={target_type}）"
    return None


def validate_c3(active_relations: Iterable[Relation], candidate: Relation) -> str | None:
    """Validate prerequisite/contrast disjointness using active-graph semantics."""

    source_id = candidate.get("source_id") or ""
    target_id = candidate.get("target_id") or ""
    types: set[str] = set()
    for relation in active_relations:
        if relation.get("relation_type") not in ("ContrastsWith", "PrerequisiteOf"):
            continue
        pair = (relation.get("source_id") or "", relation.get("target_id") or "")
        if pair in {(source_id, target_id), (target_id, source_id)}:
            relation_type = relation.get("relation_type")
            if isinstance(relation_type, str):
                types.add(relation_type)

    candidate_type = candidate.get("relation_type")
    if candidate_type in ("ContrastsWith", "PrerequisiteOf"):
        types.add(candidate_type)
    if "ContrastsWith" in types and "PrerequisiteOf" in types:
        return "C3 违例：同一对概念不可同时存在 active 的 ContrastsWith 与 PrerequisiteOf"
    return None


def validate_c2(
    active_relations: Iterable[Relation], candidate: Relation | None = None
) -> str | None:
    """Validate strong prerequisite acyclicity, optionally adding one candidate."""

    if candidate is not None and (
        candidate.get("strength") != "strong" or candidate.get("relation_type") != "PrerequisiteOf"
    ):
        return None
    relations = [
        relation
        for relation in active_relations
        if relation.get("relation_type") == "PrerequisiteOf"
    ]
    if candidate is not None:
        relations.append(candidate)
    cycles = _find_cycles_dfs(relations)
    if cycles:
        return f"C2 违例：强先修关系成环 {cycles[0]}"
    return None


def validate_edge_addition(
    existing_relations: Iterable[Relation],
    candidate_edge: Relation,
    concept_types: Mapping[str, str | None],
) -> str | None:
    """Validate one candidate edge using historical active-graph action semantics."""

    active_relations = [
        relation for relation in existing_relations if relation.get("status") == "active"
    ]
    error = validate_c1(candidate_edge, concept_types)
    if error is not None:
        return error
    error = validate_c3(active_relations, candidate_edge)
    if error is not None:
        return error
    return validate_c2(active_relations, candidate_edge)


def validate_concept_type_change(
    existing_relations: Iterable[Relation],
    concept_id: str,
    new_concept_type: str,
) -> str | None:
    """Preserve the C1 reverse guard used when curating a concept type."""

    if new_concept_type == SOLVES_PROBLEM_RANGE_TYPE:
        return None
    for relation in existing_relations:
        if (
            relation.get("status") == "active"
            and relation.get("relation_type") == "SolvesProblem"
            and relation.get("target_id") == concept_id
        ):
            return "C1 违例：该概念被 active SolvesProblem 指向，必须保持 State 类型"
    return None

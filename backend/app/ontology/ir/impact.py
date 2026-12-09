"""Dependency graph, T-Box impact analysis and cross-engine cycle guard."""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.experimental.netqa.models import ExpNetqaConcept, ExpNetqaRelation
from app.ontology.metrics_registry import METRIC_SPECS

MAX_CASCADE_DEPTH = 2
NODE_TYPES = frozenset(
    {
        "TBoxClass",
        "TBoxProperty",
        "ConstraintRule",
        "InferenceRule",
        "MetricSpec",
        "ActionType",
        "RetrievalMode",
        "OntologyMutation",
        "AutoRebuild",
    }
)


class EngineCycleError(ValueError):
    """A dependency edge would introduce a cross-engine cycle."""


class CascadeDepthError(RuntimeError):
    """An action-derived task exceeded the allowed cascade depth."""


class DependencyGraph:
    def __init__(self) -> None:
        self.nodes: dict[str, str] = {}
        self.edges: dict[str, set[str]] = {}

    def add_node(self, node_type: str, name: str) -> str:
        if node_type not in NODE_TYPES:
            raise ValueError(f"unsupported dependency node type: {node_type}")
        key = f"{node_type}:{name}"
        self.nodes[key] = node_type
        self.edges.setdefault(key, set())
        return key

    def add_edge(self, source: str, target: str) -> None:
        if source not in self.nodes:
            raise ValueError(f"unknown dependency node: {source}")
        if target not in self.nodes:
            raise ValueError(f"unknown dependency node: {target}")
        self.edges[source].add(target)

    def has_cycle(self) -> bool:
        indegree = {node: 0 for node in self.nodes}
        for targets in self.edges.values():
            for target in targets:
                indegree[target] += 1
        queue = deque(node for node, degree in indegree.items() if degree == 0)
        visited = 0
        while queue:
            node = queue.popleft()
            visited += 1
            for target in self.edges[node]:
                indegree[target] -= 1
                if indegree[target] == 0:
                    queue.append(target)
        return visited != len(self.nodes)

    def descendants(self, source: str) -> set[str]:
        if source not in self.nodes:
            return set()
        seen: set[str] = set()
        queue = deque(self.edges[source])
        while queue:
            node = queue.popleft()
            if node in seen:
                continue
            seen.add(node)
            queue.extend(self.edges[node])
        return seen

    def dependents(self, source: str) -> set[str]:
        if source not in self.nodes:
            return set()
        reverse: dict[str, set[str]] = {node: set() for node in self.nodes}
        for left, targets in self.edges.items():
            for right in targets:
                reverse[right].add(left)
        seen: set[str] = set()
        queue = deque([source])
        while queue:
            node = queue.popleft()
            for parent in reverse[node]:
                if parent not in seen:
                    seen.add(parent)
                    queue.append(parent)
        return seen


class EngineCycleGuard:
    def __init__(self, graph: DependencyGraph | None = None) -> None:
        self.graph = graph or DependencyGraph()

    def register_edge(self, source: str, target: str) -> None:
        self.graph.add_edge(source, target)
        if self.graph.has_cycle():
            self.graph.edges[source].discard(target)
            raise EngineCycleError(f"dependency cycle rejected: {source} -> {target}")


def assert_cascade_depth(causation_id: str | None, cascade_depth: int) -> None:
    if cascade_depth < 0 or cascade_depth > MAX_CASCADE_DEPTH:
        raise CascadeDepthError(
            f"cascade_depth={cascade_depth} exceeds MAX_CASCADE_DEPTH={MAX_CASCADE_DEPTH} "
            f"(causation_id={causation_id or 'root'})"
        )


def build_default_graph() -> DependencyGraph:
    graph = DependencyGraph()
    guard = EngineCycleGuard(graph)

    def add_edge(source: str, target: str) -> None:
        guard.register_edge(source, target)
    for name in ("Concept", "Algorithm", "Hardware", "DataStructure", "State"):
        graph.add_node("TBoxClass", name)
    for name in ("PrerequisiteOf", "ContrastsWith", "PartOf", "ImplementedBy", "SolvesProblem"):
        graph.add_node("TBoxProperty", name)
    for name in ("C1", "C2", "C3"):
        graph.add_node("ConstraintRule", name)
    for name in ("R1", "R2", "R3"):
        graph.add_node("InferenceRule", name)
    for name in METRIC_SPECS:
        graph.add_node("MetricSpec", name)
    for name in (
        "ReviewRelationAction",
        "CurateConceptAction",
        "ProposeAndApproveTBoxAction",
        "PublishOntologyAction",
    ):
        graph.add_node("ActionType", name)
    for name in ("scaffold", "contrast", "full"):
        graph.add_node("RetrievalMode", name)
    graph.add_node("OntologyMutation", "Publish")
    graph.add_node("AutoRebuild", "Graph")

    add_edge("TBoxClass:Concept", "ConstraintRule:C1")
    add_edge("TBoxClass:Concept", "ConstraintRule:C2")
    add_edge("TBoxClass:Concept", "ConstraintRule:C3")
    add_edge("TBoxProperty:PrerequisiteOf", "InferenceRule:R2")
    add_edge("TBoxProperty:ContrastsWith", "InferenceRule:R1")
    add_edge("TBoxProperty:ImplementedBy", "InferenceRule:R3")
    add_edge("TBoxProperty:SolvesProblem", "InferenceRule:R3")
    for rule in ("R1", "R2", "R3"):
        add_edge(f"InferenceRule:{rule}", "RetrievalMode:scaffold")
    add_edge("InferenceRule:R1", "RetrievalMode:contrast")
    add_edge("RetrievalMode:scaffold", "RetrievalMode:full")
    add_edge("RetrievalMode:contrast", "RetrievalMode:full")
    for metric in METRIC_SPECS:
        add_edge("TBoxClass:Concept", f"MetricSpec:{metric}")
    for prop in ("PrerequisiteOf", "ContrastsWith", "PartOf", "ImplementedBy", "SolvesProblem"):
        for metric in METRIC_SPECS:
            add_edge(f"TBoxProperty:{prop}", f"MetricSpec:{metric}")
        add_edge(f"TBoxProperty:{prop}", "ActionType:ReviewRelationAction")
        add_edge(f"TBoxProperty:{prop}", "ActionType:ProposeAndApproveTBoxAction")
    add_edge("TBoxClass:Concept", "ActionType:CurateConceptAction")
    add_edge("ActionType:PublishOntologyAction", "OntologyMutation:Publish")
    add_edge("OntologyMutation:Publish", "AutoRebuild:Graph")
    return graph


def _names(nodes: Iterable[str], prefix: str) -> list[str]:
    return sorted({node.split(":", 1)[1] for node in nodes if node.startswith(prefix + ":")})


def _axiom_names(axioms: list[str] | dict[str, Any] | None) -> set[str]:
    if isinstance(axioms, dict):
        return {str(item) for item in axioms.get("axioms", [])}
    return {str(item) for item in axioms or []}


async def analyze_impact(
    db: AsyncSession,
    *,
    kind: str,
    code_name: str,
    parent_class: str | None = None,
    domain_class: str | None = None,
    range_class: str | None = None,
    axioms: list[str] | dict[str, Any] | None = None,
) -> dict[str, Any]:
    if kind not in {"class", "relation"}:
        raise ValueError("kind must be class or relation")
    graph = build_default_graph()
    node_type = "TBoxClass" if kind == "class" else "TBoxProperty"
    node = graph.add_node(node_type, code_name)
    affected = graph.descendants(node)

    if kind == "relation":
        active_edges = (
            await db.execute(
                select(func.count())
                .select_from(ExpNetqaRelation)
                .where(ExpNetqaRelation.status == "active", ExpNetqaRelation.relation_type == code_name)
            )
        ).scalar_one()
    else:
        source_ids = select(ExpNetqaConcept.id).where(
            ExpNetqaConcept.status == "active",
            func.lower(ExpNetqaConcept.concept_type) == code_name.lower(),
        )
        target_ids = select(ExpNetqaConcept.id).where(
            ExpNetqaConcept.status == "active",
            func.lower(ExpNetqaConcept.concept_type) == code_name.lower(),
        )
        active_edges = (
            await db.execute(
                select(func.count())
                .select_from(ExpNetqaRelation)
                .where(
                    ExpNetqaRelation.status == "active",
                    or_(ExpNetqaRelation.source_id.in_(source_ids), ExpNetqaRelation.target_id.in_(target_ids)),
                )
            )
        ).scalar_one()

    inference_rules = set(_names(affected, "InferenceRule"))
    axiom_names = _axiom_names(axioms)
    if "SymmetricProperty" in axiom_names:
        inference_rules.add("R1")
    if "TransitiveProperty" in axiom_names:
        inference_rules.add("R2")
    if code_name in {"ImplementedBy", "SolvesProblem"}:
        inference_rules.add("R3")

    metrics = set(_names(affected, "MetricSpec"))
    actions = set(_names(affected, "ActionType"))
    if kind == "relation":
        actions.update({"ReviewRelationAction", "ProposeAndApproveTBoxAction"})
    else:
        actions.add("CurateConceptAction")
        metrics.update(METRIC_SPECS)
    retrieval_modes = set(_names(affected, "RetrievalMode"))
    if inference_rules:
        retrieval_modes.add("scaffold")
    if "R1" in inference_rules:
        retrieval_modes.add("contrast")
    if retrieval_modes:
        retrieval_modes.add("full")

    return {
        "kind": kind,
        "code_name": code_name,
        "active_edge_count": int(active_edges),
        "inference_rules": sorted(inference_rules),
        "metrics": sorted(metrics),
        "actions": sorted(actions),
        "retrieval_modes": sorted(retrieval_modes),
        "affected_nodes": sorted(affected),
        "graph_acyclic": not graph.has_cycle(),
    }

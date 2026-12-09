"""Thin ontology predicate IR, evaluators and dependency analysis."""

from app.ontology.ir.ast import (
    And,
    Compare,
    Eq,
    Gt,
    HasRelation,
    In,
    Lt,
    Not,
    Or,
    Predicate,
    StatusIs,
    from_dict,
    to_dict,
)
from app.ontology.ir.evaluator import evaluate, failure_paths, to_sql
from app.ontology.ir.impact import (
    CascadeDepthError,
    DependencyGraph,
    EngineCycleError,
    EngineCycleGuard,
    analyze_impact,
    assert_cascade_depth,
)

__all__ = [
    "And", "Compare", "Eq", "Gt", "HasRelation", "In", "Lt", "Not", "Or", "Predicate", "StatusIs",
    "CascadeDepthError",
    "DependencyGraph",
    "EngineCycleError",
    "EngineCycleGuard",
    "analyze_impact",
    "assert_cascade_depth",
    "evaluate",
    "failure_paths",
    "from_dict",
    "to_dict",
    "to_sql",
]

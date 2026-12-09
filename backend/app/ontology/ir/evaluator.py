"""Python and SQLAlchemy interpreters for the thin ontology IR."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from typing import Any

from sqlalchemy import and_, false, not_, or_, true
from sqlalchemy.sql.elements import ColumnElement

from app.ontology.ir.ast import And, Compare, Eq, HasRelation, In, Not, Or, Predicate, StatusIs


def _matches_relation(expr: HasRelation, record: Mapping[str, Any], relations: Collection[Mapping[str, Any]]) -> bool:
    subject = record.get("id")
    if subject is None:
        return False
    for relation in relations:
        if relation.get("relation_type") != expr.relation_type:
            continue
        source, target = relation.get("source_id"), relation.get("target_id")
        if expr.symmetric and subject in {source, target}:
            return True
        if not expr.symmetric and source == subject:
            return True
    return False


def _eval_sql(
    expr: Predicate,
    record: Mapping[str, Any],
    relations: Collection[Mapping[str, Any]],
) -> bool | None:
    """Evaluate with SQL three-valued logic; None means UNKNOWN."""
    if isinstance(expr, Eq):
        value = record.get(expr.field)
        if expr.value is None:
            return value is None
        return None if value is None else value == expr.value
    if isinstance(expr, In):
        value = record.get(expr.field)
        if value is None:
            return None
        if value in expr.values:
            return True
        return None if any(item is None for item in expr.values) else False
    if isinstance(expr, Compare):
        value = record.get(expr.field)
        if value is None or expr.value is None:
            return None
        return value > expr.value if expr.operator == "gt" else value < expr.value
    if isinstance(expr, And):
        results = [_eval_sql(item, record, relations) for item in expr.operands]
        if any(result is False for result in results):
            return False
        return None if any(result is None for result in results) else True
    if isinstance(expr, Or):
        results = [_eval_sql(item, record, relations) for item in expr.operands]
        if any(result is True for result in results):
            return True
        return None if any(result is None for result in results) else False
    if isinstance(expr, Not):
        result = _eval_sql(expr.operand, record, relations)
        return None if result is None else not result
    if isinstance(expr, HasRelation):
        return _matches_relation(expr, record, relations)
    if isinstance(expr, StatusIs):
        status = record.get("status")
        return None if status is None else status == expr.status
    raise TypeError(f"unsupported predicate: {type(expr).__name__}")


def evaluate(expr: Predicate, record: Mapping[str, Any], relations: Collection[Mapping[str, Any]] = ()) -> bool:
    """Return True only for SQL TRUE; FALSE and UNKNOWN both fail a WHERE predicate."""
    return _eval_sql(expr, record, relations) is True


def failure_paths(expr: Predicate, record: Mapping[str, Any], relations: Collection[Mapping[str, Any]] = ()) -> list[str]:
    if evaluate(expr, record, relations):
        return []
    if isinstance(expr, And):
        return [path for item in expr.operands for path in failure_paths(item, record, relations)]
    if isinstance(expr, Or):
        if not expr.operands:
            return ["false"]
        return ["(" + " or ".join(failure_paths(item, record, relations)[0] for item in expr.operands) + ")"]
    if isinstance(expr, Not):
        return [f"not({expr.operand!r})"]
    if isinstance(expr, Eq):
        return [f"{expr.field} != {expr.value!r}"]
    if isinstance(expr, In):
        return [f"{expr.field} not in {list(expr.values)!r}"]
    if isinstance(expr, Compare):
        return [f"{expr.field} {expr.operator} {expr.value!r} is false"]
    if isinstance(expr, HasRelation):
        return [f"missing relation {expr.relation_type}"]
    if isinstance(expr, StatusIs):
        return [f"status != {expr.status!r}"]
    raise TypeError(f"unsupported predicate: {type(expr).__name__}")


def to_sql(expr: Predicate, columns: Mapping[str, ColumnElement[Any]]) -> ColumnElement[bool]:
    if isinstance(expr, Eq):
        return columns[expr.field] == expr.value
    if isinstance(expr, In):
        return columns[expr.field].in_(expr.values)
    if isinstance(expr, Compare):
        return columns[expr.field] > expr.value if expr.operator == "gt" else columns[expr.field] < expr.value
    if isinstance(expr, And):
        return and_(*(to_sql(item, columns) for item in expr.operands)) if expr.operands else true()
    if isinstance(expr, Or):
        return or_(*(to_sql(item, columns) for item in expr.operands)) if expr.operands else false()
    if isinstance(expr, Not):
        return not_(to_sql(expr.operand, columns))
    if isinstance(expr, StatusIs):
        return columns["status"] == expr.status
    if isinstance(expr, HasRelation):
        raise ValueError("HasRelation requires a relation-table join and cannot compile to a scalar WHERE")
    raise TypeError(f"unsupported predicate: {type(expr).__name__}")

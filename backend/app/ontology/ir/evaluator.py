"""Python and SQLAlchemy interpreters for the thin ontology IR."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from typing import Any

from sqlalchemy import and_, not_, or_
from sqlalchemy.sql.elements import ColumnElement

from app.ontology.ir.ast import And, Compare, Eq, HasRelation, In, Not, Or, Predicate, StatusIs


def _matches_relation(expr: HasRelation, record: Mapping[str, Any], relations: Collection[Mapping[str, Any]]) -> bool:
    subject = record.get("id")
    for relation in relations:
        if relation.get("relation_type") != expr.relation_type:
            continue
        source, target = relation.get("source_id"), relation.get("target_id")
        if expr.symmetric and subject in {source, target}:
            return True
        if not expr.symmetric and source == subject:
            return True
        if subject is None:
            return True
    return False


def evaluate(expr: Predicate, record: Mapping[str, Any], relations: Collection[Mapping[str, Any]] = ()) -> bool:
    if isinstance(expr, Eq):
        return record.get(expr.field) == expr.value
    if isinstance(expr, In):
        return record.get(expr.field) in expr.values
    if isinstance(expr, Compare):
        value = record.get(expr.field)
        return value is not None and (value > expr.value if expr.operator == "gt" else value < expr.value)
    if isinstance(expr, And):
        return all(evaluate(item, record, relations) for item in expr.operands)
    if isinstance(expr, Or):
        return any(evaluate(item, record, relations) for item in expr.operands)
    if isinstance(expr, Not):
        return not evaluate(expr.operand, record, relations)
    if isinstance(expr, HasRelation):
        return _matches_relation(expr, record, relations)
    if isinstance(expr, StatusIs):
        return record.get("status") == expr.status
    raise TypeError(f"unsupported predicate: {type(expr).__name__}")


def failure_paths(expr: Predicate, record: Mapping[str, Any], relations: Collection[Mapping[str, Any]] = ()) -> list[str]:
    if evaluate(expr, record, relations):
        return []
    if isinstance(expr, And):
        return [path for item in expr.operands for path in failure_paths(item, record, relations)]
    if isinstance(expr, Or):
        return ["(" + " or ".join(failure_paths(item, record, relations)[0] for item in expr.operands) + ")"]
    if isinstance(expr, Not):
        return [f"not({failure_paths(expr.operand, record, relations)})"]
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
        return and_(*(to_sql(item, columns) for item in expr.operands))
    if isinstance(expr, Or):
        return or_(*(to_sql(item, columns) for item in expr.operands))
    if isinstance(expr, Not):
        return not_(to_sql(expr.operand, columns))
    if isinstance(expr, StatusIs):
        return columns["status"] == expr.status
    if isinstance(expr, HasRelation):
        raise ValueError("HasRelation requires a relation-table join and cannot compile to a scalar WHERE")
    raise TypeError(f"unsupported predicate: {type(expr).__name__}")

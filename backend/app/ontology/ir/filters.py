"""Shared thin-IR filter predicates for retrieval, profiles and scaffolding."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from sqlalchemy import column, table
from sqlalchemy.dialects import postgresql
from sqlalchemy.sql.elements import ColumnElement

from app.ontology.ir.ast import And, Eq, In, Not, Or, Predicate, StatusIs
from app.ontology.ir.evaluator import to_sql

ACTIVE = StatusIs("active")
READY = StatusIs("ready")
SUCCEEDED = StatusIs("succeeded")
NOT_DELETED = Eq("deleted_at", None)
COURSE_CHUNK = And(Eq("is_parent", False), Eq("index_status", "ready"))
NON_PARENT_CHUNK = Or(Eq("is_parent", False), Eq("is_parent", None))
VECTOR_CHUNK = And(NON_PARENT_CHUNK, Not(Eq("embedding", None)))
TEXT_CHUNK = NON_PARENT_CHUNK
PRODUCT_DOCUMENT = And(Eq("deleted_at", None), READY)
NETQA_CHUNK = And(
    Eq("low_text", False),
    Eq("duplicate_of", None),
    Eq("subsumed_by", None),
    Not(Eq("embedding", None)),
)
SCAFFOLD_RELATION = And(
    ACTIVE,
    In("relation_type", ("PrerequisiteOf", "ContrastsWith")),
)


def sql(expr: Predicate, **columns: Any) -> ColumnElement[bool]:
    return to_sql(expr, columns)


def raw_sql(expr: Predicate, table_name: str, column_names: Iterable[str]) -> str:
    names = tuple(column_names)
    source = table(table_name, *(column(name) for name in names))
    compiled = to_sql(expr, {name: source.c[name] for name in names}).compile(
        dialect=postgresql.dialect(),
        compile_kwargs={"literal_binds": True},
    )
    return f"({compiled})"

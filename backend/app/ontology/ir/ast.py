"""Eight immutable predicate families for the thin ontology IR."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal


class Predicate:
    """Marker base for serializable predicate nodes."""


@dataclass(frozen=True, slots=True)
class Eq(Predicate):
    field: str
    value: Any


@dataclass(frozen=True, slots=True)
class In(Predicate):
    field: str
    values: tuple[Any, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "values", tuple(self.values))


@dataclass(frozen=True, slots=True)
class Compare(Predicate):
    field: str
    operator: Literal["gt", "lt"]
    value: Any


def Gt(field: str, value: Any) -> Compare:  # noqa: N802
    return Compare(field, "gt", value)


def Lt(field: str, value: Any) -> Compare:  # noqa: N802
    return Compare(field, "lt", value)


@dataclass(frozen=True, slots=True, init=False)
class And(Predicate):
    operands: tuple[Predicate, ...]

    def __init__(self, *operands: Predicate) -> None:
        object.__setattr__(self, "operands", tuple(operands))


@dataclass(frozen=True, slots=True, init=False)
class Or(Predicate):
    operands: tuple[Predicate, ...]

    def __init__(self, *operands: Predicate) -> None:
        object.__setattr__(self, "operands", tuple(operands))


@dataclass(frozen=True, slots=True)
class Not(Predicate):
    operand: Predicate


@dataclass(frozen=True, slots=True)
class HasRelation(Predicate):
    relation_type: str
    symmetric: bool = False


@dataclass(frozen=True, slots=True)
class StatusIs(Predicate):
    status: str


def to_dict(expr: Predicate) -> dict[str, Any]:
    if isinstance(expr, Eq):
        return {"type": "eq", "field": expr.field, "value": expr.value}
    if isinstance(expr, In):
        return {"type": "in", "field": expr.field, "values": list(expr.values)}
    if isinstance(expr, Compare):
        return {"type": expr.operator, "field": expr.field, "value": expr.value}
    if isinstance(expr, (And, Or)):
        return {"type": "and" if isinstance(expr, And) else "or", "operands": [to_dict(x) for x in expr.operands]}
    if isinstance(expr, Not):
        return {"type": "not", "operand": to_dict(expr.operand)}
    if isinstance(expr, HasRelation):
        return {"type": "has_relation", "relation_type": expr.relation_type, "symmetric": expr.symmetric}
    if isinstance(expr, StatusIs):
        return {"type": "status_is", "status": expr.status}
    raise TypeError(f"unsupported predicate: {type(expr).__name__}")


def from_dict(payload: Mapping[str, Any]) -> Predicate:
    kind = payload["type"]
    if kind == "eq":
        return Eq(str(payload["field"]), payload["value"])
    if kind == "in":
        return In(str(payload["field"]), tuple(payload["values"]))
    if kind in {"gt", "lt"}:
        return Compare(str(payload["field"]), kind, payload["value"])
    if kind in {"and", "or"}:
        operands = tuple(from_dict(item) for item in payload["operands"])
        return And(*operands) if kind == "and" else Or(*operands)
    if kind == "not":
        return Not(from_dict(payload["operand"]))
    if kind == "has_relation":
        return HasRelation(str(payload["relation_type"]), bool(payload.get("symmetric", False)))
    if kind == "status_is":
        return StatusIs(str(payload["status"]))
    raise ValueError(f"unsupported predicate type: {kind}")

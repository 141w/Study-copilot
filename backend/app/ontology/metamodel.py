"""Storage-independent ontology metamodel primitives.

The classes in this module deliberately contain no database or HTTP imports. They
are immutable value objects so the same declarations can be shared by product,
experiment, and future application ontology profiles.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Literal


class SemanticRegime(str, Enum):
    """World assumption and admission contract for an ontology conclusion."""

    PROBABILISTIC_OPEN = "probabilistic_open"
    DETERMINISTIC_OPEN = "deterministic_open"
    DETERMINISTIC_CLOSED = "deterministic_closed"


class DomainKind(str, Enum):
    """Logical domain namespace; physical storage remains profile-specific."""

    COURSE = "course"
    NETQA_EXP = "netqa_exp"
    APPLICATION = "application"
    WORKSPACE = "workspace"


ENTITY_TYPES = frozenset(
    {
        "Concept",
        "Algorithm",
        "Hardware",
        "DataStructure",
        "State",
        "Chunk",
        "Quiz",
        "Note",
        "Message",
        "Action",
    }
)

_URN_COMPONENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_URN_PREFIX = "urn:study-copilot"


def _require_urn_component(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not _URN_COMPONENT.fullmatch(value):
        raise ValueError(f"{field_name} must be a non-empty URN component")


def _require_urn_local_id(value: str) -> None:
    if not isinstance(value, str) or not value or any(
        not _URN_COMPONENT.fullmatch(part) for part in value.split(":")
    ):
        raise ValueError("local_id must be a non-empty URN component")


@dataclass(frozen=True, slots=True)
class EntityURN:
    """Canonical entity identity: urn:study-copilot:<domain>:<scope>:<type>:<id>."""

    domain: DomainKind
    scope_id: str
    entity_type: str
    local_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.domain, DomainKind):
            raise TypeError("domain must be a DomainKind")
        _require_urn_component(self.scope_id, "scope_id")
        _require_urn_local_id(self.local_id)
        if self.entity_type not in ENTITY_TYPES:
            raise ValueError(f"unsupported entity_type: {self.entity_type}")

    def encode(self) -> str:
        return (
            f"{_URN_PREFIX}:{self.domain.value}:{self.scope_id}:{self.entity_type}:{self.local_id}"
        )

    @classmethod
    def decode(cls, value: str) -> EntityURN:
        if not isinstance(value, str):
            raise TypeError("URN value must be a string")
        parts = value.split(":", 5)
        if len(parts) != 6 or parts[0] != "urn" or parts[1] not in {"study", "study-copilot"}:
            raise ValueError(f"invalid EntityURN: {value}")
        try:
            domain = DomainKind("course" if parts[2] == "standard" else parts[2])
        except ValueError as exc:
            raise ValueError(f"invalid EntityURN domain: {parts[2]}") from exc
        return cls(
            domain=domain,
            scope_id=parts[3],
            entity_type=parts[4],
            local_id=parts[5],
        )

    def __str__(self) -> str:
        return self.encode()


@dataclass(frozen=True, slots=True)
class Namespace:
    """Logical namespace for a domain scope."""

    domain: DomainKind
    scope_id: str
    uri_base: str = "http://study-copilot.org/ontologies/"

    def __post_init__(self) -> None:
        if not isinstance(self.domain, DomainKind):
            raise TypeError("domain must be a DomainKind")
        _require_urn_component(self.scope_id, "scope_id")
        if not isinstance(self.uri_base, str) or not self.uri_base.strip():
            raise ValueError("uri_base must be a non-empty string")


@dataclass(frozen=True, slots=True)
class RelationImplementationSpec:
    """Decouple a relation's logical meaning from its physical implementation."""

    storage_kind: Literal["pg_table", "pg_json", "neo4j_rel", "owl_prop", "virtual_fn"]
    target_ref: str
    owl_property: str | None = None
    cypher_rel_type: str | None = None
    read_only: bool = False

    def __post_init__(self) -> None:
        allowed = {"pg_table", "pg_json", "neo4j_rel", "owl_prop", "virtual_fn"}
        if self.storage_kind not in allowed:
            raise ValueError(f"unsupported storage_kind: {self.storage_kind}")
        if not isinstance(self.target_ref, str) or not self.target_ref.strip():
            raise ValueError("target_ref must be a non-empty string")
        if not isinstance(self.read_only, bool):
            raise TypeError("read_only must be a bool")


@dataclass(frozen=True, slots=True)
class Provenance:
    """Evidence and derivation lineage for an ontology assertion."""

    source_kind: Literal[
        "seed",
        "rule_0llm",
        "llm_extracted",
        "inferred_r1",
        "inferred_r2",
        "inferred_r3",
        "human",
    ]
    evidence_chunk_ids: tuple[str, ...] = ()
    evidence_quote: str | None = None
    derived_from_keys: tuple[str, ...] = ()
    reviewed_by: str | None = None
    reviewed_at: str | None = None

    def __post_init__(self) -> None:
        allowed = {
            "seed",
            "rule_0llm",
            "llm_extracted",
            "inferred_r1",
            "inferred_r2",
            "inferred_r3",
            "human",
        }
        if self.source_kind not in allowed:
            raise ValueError(f"unsupported source_kind: {self.source_kind}")
        if not isinstance(self.evidence_chunk_ids, tuple):
            raise TypeError("evidence_chunk_ids must be a tuple")
        if not isinstance(self.derived_from_keys, tuple):
            raise TypeError("derived_from_keys must be a tuple")


@dataclass(frozen=True, slots=True)
class ConstraintSpec:
    """Versioned declaration for a deterministic closed-world constraint."""

    code: str
    version: str
    regime: SemanticRegime = SemanticRegime.DETERMINISTIC_CLOSED
    target_relation_types: tuple[str, ...] = ()
    description: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.code, str) or not self.code.strip():
            raise ValueError("code must be a non-empty string")
        if not isinstance(self.version, str) or not self.version.strip():
            raise ValueError("version must be a non-empty string")
        if not isinstance(self.regime, SemanticRegime):
            raise TypeError("regime must be a SemanticRegime")
        if not isinstance(self.target_relation_types, tuple):
            raise TypeError("target_relation_types must be a tuple")


@dataclass(frozen=True, slots=True)
class VersionStamp:
    """JSON-safe version marker for declarations and audit payloads."""

    version: str
    recorded_at: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.version, str) or not self.version.strip():
            raise ValueError("version must be a non-empty string")
        if self.recorded_at is not None and not self.recorded_at.strip():
            raise ValueError("recorded_at must be null or a non-empty string")


@dataclass(frozen=True, slots=True)
class ActionSpec:
    """Semantic card for one externally visible ontology action."""

    action_type: str
    name: str
    target_type: str
    allowed_roles: tuple[str, ...]
    preconditions: tuple[str, ...] = ()
    postconditions: tuple[str, ...] = ()
    effects: tuple[str, ...] = ()
    status: str = "active"
    version: str = "1.0"

    def __post_init__(self) -> None:
        for field in (self.action_type, self.name, self.target_type, self.version):
            if not isinstance(field, str) or not field.strip():
                raise ValueError("action fields must be non-empty strings")
        if not isinstance(self.allowed_roles, tuple) or not self.allowed_roles:
            raise ValueError("allowed_roles must be a non-empty tuple")
        for clause in (self.preconditions, self.postconditions, self.effects):
            if not isinstance(clause, tuple):
                raise TypeError("action clauses must be tuples")
        if self.status not in {"active", "draft", "deprecated"}:
            raise ValueError("unsupported action status")


@dataclass(frozen=True, slots=True)
class StateAssertion:
    """A time-bounded state assertion about an ontology subject."""

    subject_urn: str
    state_type: str
    value: str
    version: str = "1.0"
    source: str = "human"
    confidence: float = 1.0
    valid_from: str | None = None
    valid_to: str | None = None

    def __post_init__(self) -> None:
        for field in (self.subject_urn, self.state_type, self.value, self.version, self.source):
            if not isinstance(field, str) or not field.strip():
                raise ValueError("state fields must be non-empty strings")
        if not 0.0 <= float(self.confidence) <= 1.0:
            raise ValueError("confidence must be between 0 and 1")

    def is_active(self, now: str | None = None) -> bool:
        if now is None:
            return True
        if self.valid_from and now < self.valid_from:
            return False
        return not (self.valid_to and now >= self.valid_to)


"""Phase 1 ontology kernel and constraint compatibility tests."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

import pytest

from app.experimental.netqa import reasoning
from app.ontology.constraints import (
    RULE_VERSIONS,
    check_acyclic_and_asymmetric,
    check_property_disjointness,
    check_value_range_constraint,
    validate_all_constraints,
    validate_concept_type_change,
    validate_edge_addition,
)
from app.ontology.identity import IdentityResolver, decode_urn, encode_urn
from app.ontology.metamodel import (
    ConstraintSpec,
    DomainKind,
    EntityURN,
    Namespace,
    Provenance,
    RelationImplementationSpec,
    SemanticRegime,
    VersionStamp,
)


def _relation(
    source: str,
    target: str,
    relation_type: str,
    *,
    strength: str = "weak",
    status: str = "active",
) -> dict[str, Any]:
    return {
        "source_id": source,
        "target_id": target,
        "relation_type": relation_type,
        "strength": strength,
        "status": status,
    }


@pytest.mark.parametrize("domain", list(DomainKind))
def test_entity_urn_roundtrip_across_domains(domain: DomainKind) -> None:
    urn = EntityURN(
        domain=domain,
        scope_id="scope-1",
        entity_type="Concept",
        local_id="NET_CON_TCP",
    )

    encoded = urn.encode()

    assert encoded == f"urn:study-copilot:{domain.value}:scope-1:Concept:NET_CON_TCP"
    assert EntityURN.decode(encoded) == urn
    assert decode_urn(encoded) == urn
    assert encode_urn(urn) == encoded
    assert IdentityResolver.resolve(encoded) == urn
    assert IdentityResolver.resolve(urn) is urn
    assert str(urn) == encoded


@pytest.mark.parametrize(
    "value",
    [
        "",
        "urn:study-copilot:course:scope:Concept",
        "http://study-copilot:course:scope:Concept:id",
        "urn:study-copilot:unknown:scope:Concept:id",
        "urn:study-copilot:course::Concept:id",
        "urn:study-copilot:course:scope:Unknown:id",
        "urn:study-copilot:course:scope:Concept:",
        "urn:study-copilot:course:scope:Concept:bad id",
    ],
)
def test_entity_urn_rejects_invalid_values(value: str) -> None:
    with pytest.raises(ValueError):
        EntityURN.decode(value)


def test_entity_urn_accepts_legacy_namespace_and_colon_local_id() -> None:
    decoded = EntityURN.decode("urn:study:standard:scope-1:Chunk:doc:section:1")
    assert decoded.domain is DomainKind.COURSE
    assert decoded.local_id == "doc:section:1"
    assert EntityURN.decode(decoded.encode()) == decoded


def test_entity_urn_rejects_invalid_constructor_values() -> None:
    with pytest.raises(ValueError):
        EntityURN(DomainKind.COURSE, "bad scope", "Concept", "id")
    with pytest.raises(ValueError):
        EntityURN(DomainKind.COURSE, "scope", "concept", "id")
    with pytest.raises(TypeError):
        IdentityResolver.concept("course", "scope", "id")  # type: ignore[arg-type]


@pytest.mark.parametrize("domain", list(DomainKind))
def test_namespace_supports_multiple_domains_and_json(domain: DomainKind) -> None:
    namespace = Namespace(domain=domain, scope_id="scope-1")

    payload = json.loads(json.dumps(asdict(namespace)))

    assert payload["domain"] == domain.value
    assert payload["scope_id"] == "scope-1"
    assert payload["uri_base"] == "http://study-copilot.org/ontologies/"


def test_entity_urn_is_json_serializable() -> None:
    urn = EntityURN(DomainKind.APPLICATION, "course-generator", "Action", "build-1")

    payload = json.loads(json.dumps(asdict(urn)))

    assert payload == {
        "domain": "application",
        "scope_id": "course-generator",
        "entity_type": "Action",
        "local_id": "build-1",
    }


def test_relation_implementation_spec_serialization() -> None:
    spec = RelationImplementationSpec(
        storage_kind="pg_table",
        target_ref="ontology_relations",
        owl_property="strongPrerequisiteOf",
        cypher_rel_type="PREREQUISITE_OF",
        read_only=False,
    )

    payload = json.loads(json.dumps(asdict(spec)))

    assert payload == {
        "storage_kind": "pg_table",
        "target_ref": "ontology_relations",
        "owl_property": "strongPrerequisiteOf",
        "cypher_rel_type": "PREREQUISITE_OF",
        "read_only": False,
    }


def test_remaining_metamodel_values_are_json_serializable() -> None:
    values = [
        Provenance(
            source_kind="inferred_r2",
            evidence_chunk_ids=("chunk-1",),
            derived_from_keys=("PrerequisiteOf:A->B",),
        ),
        ConstraintSpec(
            code="C2",
            version="1.0.0",
            target_relation_types=("PrerequisiteOf",),
        ),
        VersionStamp(version="1.0.0", recorded_at="2026-12-08T00:00:00Z"),
    ]

    payload = json.loads(json.dumps([asdict(value) for value in values]))

    assert payload[0]["source_kind"] == "inferred_r2"
    assert payload[0]["evidence_chunk_ids"] == ["chunk-1"]
    assert payload[1]["regime"] == SemanticRegime.DETERMINISTIC_CLOSED.value
    assert payload[2]["version"] == "1.0.0"


@pytest.mark.parametrize(
    ("relations", "concepts"),
    [
        (
            [_relation("A", "T", "SolvesProblem")],
            {"T": {"type": "CONCEPT"}},
        ),
        (
            [_relation("A", "T", "SolvesProblem", status="pending")],
            {"T": {"type": " state "}},
        ),
        (
            [_relation("A", "MISSING", "SolvesProblem")],
            {},
        ),
    ],
)
def test_batch_c1_matches_legacy_reasoning(
    relations: list[dict[str, Any]],
    concepts: dict[str, dict[str, Any]],
) -> None:
    assert check_value_range_constraint(relations, concepts) == (
        reasoning.check_value_range_constraint(relations, concepts)
    )


@pytest.mark.parametrize(
    "relations",
    [
        [
            _relation("A", "B", "PrerequisiteOf", strength="strong"),
            _relation("B", "A", "PrerequisiteOf", strength="strong"),
            _relation("B", "C", "PrerequisiteOf", strength="strong"),
            _relation("C", "A", "PrerequisiteOf", strength="strong"),
        ],
        [
            _relation("A", "B", "PrerequisiteOf", strength="strong"),
            _relation("B", "C", "PrerequisiteOf", strength="strong"),
        ],
        [
            _relation("A", "B", "PrerequisiteOf", strength="weak"),
            _relation("B", "A", "PrerequisiteOf", strength="weak"),
        ],
        [
            _relation("A", "B", "ContrastsWith", strength="strong"),
        ],
    ],
)
def test_batch_c2_matches_legacy_reasoning(relations: list[dict[str, Any]]) -> None:
    assert check_acyclic_and_asymmetric(relations) == reasoning.check_acyclic_and_asymmetric(
        relations
    )


@pytest.mark.parametrize(
    "relations",
    [
        [
            _relation("A", "B", "PrerequisiteOf", strength="strong"),
            _relation("A", "B", "ContrastsWith"),
        ],
        [
            _relation("A", "B", "PrerequisiteOf", strength="strong"),
            _relation("B", "A", "ContrastsWith"),
        ],
        [
            _relation("A", "B", "PrerequisiteOf", strength="weak"),
            _relation("A", "B", "ContrastsWith"),
        ],
        [
            _relation("A", "B", "PrerequisiteOf", strength="strong", status="pending"),
            _relation("A", "B", "ContrastsWith"),
        ],
    ],
)
def test_batch_c3_matches_legacy_reasoning(relations: list[dict[str, Any]]) -> None:
    assert check_property_disjointness(relations) == reasoning.check_property_disjointness(
        relations
    )


def test_validate_all_matches_legacy_report_shape() -> None:
    relations = [
        _relation("A", "T", "SolvesProblem"),
        _relation("A", "B", "PrerequisiteOf", strength="strong"),
        _relation("B", "A", "PrerequisiteOf", strength="strong"),
        _relation("A", "B", "ContrastsWith"),
    ]
    concepts = {"T": {"type": "CONCEPT"}}

    report = validate_all_constraints(relations, concepts)

    assert report == reasoning.validate_all_constraints(relations, concepts)
    assert [rule["rule"] for rule in report["rules"]] == ["C1", "C2", "C3"]
    assert RULE_VERSIONS == {"C1": "1.0.0", "C2": "1.0.0", "C3": "1.0.0"}


def test_incremental_c1_preserves_exact_message_and_case_semantics() -> None:
    candidate = _relation("A", "T", "SolvesProblem")

    assert validate_edge_addition([], candidate, {"T": "STATE"}) is None
    assert validate_edge_addition([], candidate, {"T": " state "}) == (
        "C1 违例：SolvesProblem 的目标必须是 State 概念（当前 T= state ）"
    )
    assert validate_edge_addition([], candidate, {}) == (
        "C1 违例：SolvesProblem 的目标必须是 State 概念（当前 T=None）"
    )


def test_incremental_c2_uses_active_strong_edges_only() -> None:
    active = _relation("A", "B", "PrerequisiteOf", strength="strong")
    pending = _relation("A", "B", "PrerequisiteOf", strength="strong", status="pending")
    candidate = _relation("B", "A", "PrerequisiteOf", strength="strong")

    assert validate_edge_addition([active], candidate, {}) == (
        "C2 违例：强先修关系成环 ['A', 'B', 'A']"
    )
    assert validate_edge_addition([pending], candidate, {}) is None
    assert (
        validate_edge_addition(
            [active],
            _relation("B", "A", "PrerequisiteOf", strength="weak"),
            {},
        )
        is None
    )


def test_incremental_c3_active_and_weak_semantics_differ_from_batch() -> None:
    weak_active = _relation("A", "B", "PrerequisiteOf", strength="weak")
    strong_pending = _relation(
        "A",
        "B",
        "PrerequisiteOf",
        strength="strong",
        status="pending",
    )
    candidate = _relation("B", "A", "ContrastsWith")

    assert check_property_disjointness([weak_active, candidate])["passed"] is True
    assert validate_edge_addition([weak_active], candidate, {}) == (
        "C3 违例：同一对概念不可同时存在 active 的 ContrastsWith 与 PrerequisiteOf"
    )
    assert check_property_disjointness([strong_pending, candidate])["passed"] is False
    assert validate_edge_addition([strong_pending], candidate, {}) is None


def test_incremental_short_circuit_order_is_c1_then_c3_then_c2() -> None:
    existing = [
        _relation("A", "B", "ContrastsWith"),
        _relation("A", "B", "PrerequisiteOf", strength="strong"),
    ]
    candidate = _relation("B", "A", "PrerequisiteOf", strength="strong")

    assert validate_edge_addition(existing, candidate, {}).startswith("C3 违例：")

    c1_candidate = _relation("B", "T", "SolvesProblem")
    assert validate_edge_addition(existing, c1_candidate, {"T": "CONCEPT"}).startswith("C1 违例：")


def test_concept_type_change_guard_is_active_only() -> None:
    active = _relation("A", "T", "SolvesProblem")
    pending = _relation("A", "T", "SolvesProblem", status="pending")

    assert validate_concept_type_change([active], "T", "STATE") is None
    assert validate_concept_type_change([pending], "T", "CONCEPT") is None
    assert validate_concept_type_change([active], "T", "CONCEPT") == (
        "C1 违例：该概念被 active SolvesProblem 指向，必须保持 State 类型"
    )

"""Unified, storage-independent ontology kernel."""

from app.ontology.constraints import (
    RULE_VERSIONS,
    validate_all_constraints,
    validate_c1,
    validate_c2,
    validate_c3,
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

__all__ = [
    "RULE_VERSIONS",
    "ConstraintSpec",
    "DomainKind",
    "EntityURN",
    "IdentityResolver",
    "Namespace",
    "Provenance",
    "RelationImplementationSpec",
    "SemanticRegime",
    "VersionStamp",
    "decode_urn",
    "encode_urn",
    "validate_all_constraints",
    "validate_c1",
    "validate_c2",
    "validate_c3",
    "validate_concept_type_change",
    "validate_edge_addition",
]

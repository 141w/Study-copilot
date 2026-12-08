"""Strict EntityURN codec and small identity resolver."""

from __future__ import annotations

from app.ontology.metamodel import DomainKind, EntityURN


def encode_urn(value: EntityURN) -> str:
    """Encode a validated :class:`EntityURN`."""

    return value.encode()


def decode_urn(value: str) -> EntityURN:
    """Decode a URN, rejecting malformed or unsupported values."""

    return EntityURN.decode(value)


class IdentityResolver:
    """Resolve canonical identities without depending on a storage profile."""

    @staticmethod
    def resolve(value: str | EntityURN) -> EntityURN:
        if isinstance(value, EntityURN):
            return value
        return EntityURN.decode(value)

    @staticmethod
    def concept(domain: DomainKind, scope_id: str, local_id: str) -> EntityURN:
        return EntityURN(
            domain=domain,
            scope_id=scope_id,
            entity_type="Concept",
            local_id=local_id,
        )

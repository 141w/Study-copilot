"""Persistent inferred-edge materialization and dependency-aware invalidation."""

from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Sequence
from datetime import UTC, datetime
from time import perf_counter
from typing import Any

from sqlalchemy import delete, select, text, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.database import OntologyCacheState, OntologyInferredRelation, OntologyRelation
from app.experimental.netqa.models import ExpNetqaRelation
from app.experimental.netqa.reasoning import (
    INFERENCE_RULE_VERSIONS,
    infer_all,
    relation_edge_key,
)
from app.ontology.profiles import invalidate_profile_concept_cache

RULE_CODES = {
    "r1_contrast_symmetry": "R1",
    "r2_prerequisite_transitivity": "R2",
    "r3_mitigation_chain": "R3",
}


def _empty_result() -> dict[str, Any]:
    return {"invalidated_inferred": 0, "recomputed_inferred": 0, "elapsed_ms": 0.0}


def _finish(started: float, invalidated: int, recomputed: int) -> dict[str, Any]:
    return {
        "invalidated_inferred": invalidated,
        "recomputed_inferred": recomputed,
        "elapsed_ms": round((perf_counter() - started) * 1000, 2),
    }


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


async def _invalidate_profile_cache(
    db: AsyncSession, domain: str, scope_id: str
) -> None:
    invalidate_profile_concept_cache(
        "product_course" if domain == "product_course" else "netqa_readonly",
        scope_id if domain == "product_course" else None,
    )
    values = {"domain": domain, "scope_id": scope_id, "epoch": 1}
    stmt: Any
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert as pg_insert

        stmt = pg_insert(OntologyCacheState).values(**values)
    else:
        from sqlalchemy.dialects.sqlite import insert as sqlite_insert

        stmt = sqlite_insert(OntologyCacheState).values(**values)
    await db.execute(
        stmt.on_conflict_do_update(
            index_elements=[OntologyCacheState.domain, OntologyCacheState.scope_id],
            set_={"epoch": OntologyCacheState.epoch + 1},
        )
    )


async def _load_active_relations(
    db: AsyncSession, *, domain: str, scope_id: str
) -> list[dict[str, Any]]:
    if domain == "product_course":
        product_rows = (
            (
                await db.execute(
                    select(OntologyRelation).where(
                        OntologyRelation.course_space_id == scope_id,
                        OntologyRelation.status == "active",
                    )
                )
            )
            .scalars()
            .all()
        )
        return [
            {
                "source_id": row.source_id,
                "target_id": row.target_id,
                "relation_type": row.relation_type,
                "strength": row.strength,
                "status": row.status,
                "confidence": row.confidence,
                "evidence_chunk_ids": list(row.evidence_chunk_ids or []),
            }
            for row in product_rows
        ]
    if domain == "netqa_exp":
        netqa_rows = (
            (await db.execute(select(ExpNetqaRelation).where(ExpNetqaRelation.status == "active")))
            .scalars()
            .all()
        )
        return [
            {
                "source_id": row.source_id,
                "target_id": row.target_id,
                "relation_type": row.relation_type,
                "strength": row.strength,
                "status": row.status,
                "confidence": row.confidence,
                "evidence_chunk_ids": list(row.evidence_chunk_ids or []),
            }
            for row in netqa_rows
        ]
    return []


def _two_hop_neighborhood(
    relations: list[dict[str, Any]], seeds: set[str], *, hops: int = 2
) -> list[dict[str, Any]]:
    if not seeds:
        return []
    adjacency: dict[str, set[str]] = defaultdict(set)
    for relation in relations:
        source = relation.get("source_id") or ""
        target = relation.get("target_id") or ""
        if source and target:
            adjacency[source].add(target)
            adjacency[target].add(source)
    nodes = set(seeds)
    frontier = set(seeds)
    for _ in range(hops):
        next_frontier: set[str] = set()
        for node in frontier:
            next_frontier.update(adjacency.get(node, set()))
        next_frontier -= nodes
        nodes.update(next_frontier)
        frontier = next_frontier
        if not frontier:
            break
    return [
        relation
        for relation in relations
        if relation.get("source_id") in nodes or relation.get("target_id") in nodes
    ]


async def _dependent_rows(
    db: AsyncSession, *, domain: str, scope_id: str, edge_keys: list[str]
) -> list[OntologyInferredRelation]:
    if not edge_keys:
        return []
    stmt = select(OntologyInferredRelation).where(
        OntologyInferredRelation.domain == domain,
        OntologyInferredRelation.scope_id == scope_id,
        OntologyInferredRelation.status.in_(["inferred", "active"]),
    )
    if db.get_bind().dialect.name == "postgresql":
        stmt = stmt.where(text("depends_on_edge_keys ?| CAST(:edge_keys AS text[])"))
        rows = (await db.execute(stmt, {"edge_keys": edge_keys})).scalars().all()
        return list(rows)
    rows = (await db.execute(stmt)).scalars().all()
    wanted = set(edge_keys)
    return [row for row in rows if wanted.intersection(row.depends_on_edge_keys or [])]


async def _upsert_inferred(
    db: AsyncSession,
    *,
    domain: str,
    scope_id: str,
    source_build_id: str | None,
    inferred: dict[str, list[dict[str, Any]]],
) -> int:
    count = 0
    for group, edges in inferred.items():
        if not edges:
            continue
        rule_code = RULE_CODES[group]
        rows: list[OntologyInferredRelation] = []
        keys: list[tuple[str, str, str, str, str, str]] = []
        for edge in edges:
            natural = (
                domain,
                scope_id,
                edge["source_id"],
                edge["target_id"],
                edge["relation_type"],
                rule_code,
            )
            keys.append(natural)
            rows.append(
                OntologyInferredRelation(
                    domain=domain,
                    scope_id=scope_id,
                    source_id=edge["source_id"],
                    target_id=edge["target_id"],
                    relation_type=edge["relation_type"],
                    rule_code=rule_code,
                    rule_version=INFERENCE_RULE_VERSIONS[rule_code],
                    status="active",
                    confidence=float(edge.get("confidence") or 0.0),
                    depends_on_edge_keys=list(edge.get("depends_on_edge_keys") or []),
                    source_build_id=source_build_id,
                )
            )
        await db.execute(
            delete(OntologyInferredRelation).where(
                tuple_(
                    OntologyInferredRelation.domain,
                    OntologyInferredRelation.scope_id,
                    OntologyInferredRelation.source_id,
                    OntologyInferredRelation.target_id,
                    OntologyInferredRelation.relation_type,
                    OntologyInferredRelation.rule_code,
                ).in_(keys)
            )
        )
        db.add_all(rows)
        count += len(rows)
    return count


async def rebuild_inferred_relations(
    db: AsyncSession,
    *,
    domain: str,
    scope_id: str,
    source_build_id: str | None,
    relations: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    """Rebuild all inferred edges inside the caller's transaction."""

    started = perf_counter()
    await _invalidate_profile_cache(db, domain, scope_id)
    if not settings.ontology_inferred_storage_enabled:
        return _empty_result()
    await db.execute(
        delete(OntologyInferredRelation).where(
            OntologyInferredRelation.domain == domain,
            OntologyInferredRelation.scope_id == scope_id,
        )
    )
    recomputed = await _upsert_inferred(
        db,
        domain=domain,
        scope_id=scope_id,
        source_build_id=source_build_id,
        inferred=infer_all(relations),
    )
    return _finish(started, 0, recomputed)


async def rebuild_scope_inferred_relations(
    db: AsyncSession, *, domain: str, scope_id: str
) -> dict[str, Any]:
    relations = await _load_active_relations(db, domain=domain, scope_id=scope_id)
    return await rebuild_inferred_relations(
        db,
        domain=domain,
        scope_id=scope_id,
        source_build_id=None,
        relations=relations,
    )


async def invalidate_relation_change(
    db: AsyncSession,
    *,
    domain: str,
    scope_id: str,
    relation: dict[str, Any],
    new_status: str,
    source_build_id: str | None = None,
) -> dict[str, Any]:
    """Stale dependent edges, then recompute only the changed edge's 2-hop area."""

    started = perf_counter()
    await _invalidate_profile_cache(db, domain, scope_id)
    if not settings.ontology_inferred_storage_enabled:
        return _empty_result()
    rows = await _dependent_rows(
        db,
        domain=domain,
        scope_id=scope_id,
        edge_keys=[relation_edge_key(relation)],
    )
    for row in rows:
        row.status = "stale"
        row.invalidated_at = _now()
    active = await _load_active_relations(db, domain=domain, scope_id=scope_id)
    changed_key = relation_edge_key(relation)
    if new_status == "active":
        if all(relation_edge_key(item) != changed_key for item in active):
            active.append(relation)
    else:
        active = [item for item in active if relation_edge_key(item) != changed_key]
    neighborhood = _two_hop_neighborhood(
        active, {relation.get("source_id") or "", relation.get("target_id") or ""}
    )
    recomputed = await _upsert_inferred(
        db,
        domain=domain,
        scope_id=scope_id,
        source_build_id=source_build_id,
        inferred=infer_all(neighborhood),
    )
    return _finish(started, len(rows), recomputed)


async def invalidate_concept_change(
    db: AsyncSession,
    *,
    domain: str,
    scope_id: str,
    concept_id: str,
    concept_active: bool,
    source_build_id: str | None = None,
) -> dict[str, Any]:
    """Invalidate every asserted edge touching a changed concept."""

    started = perf_counter()
    await _invalidate_profile_cache(db, domain, scope_id)
    if not settings.ontology_inferred_storage_enabled:
        return _empty_result()
    active = await _load_active_relations(db, domain=domain, scope_id=scope_id)
    edge_keys = [
        relation_edge_key(relation)
        for relation in active
        if concept_id in {relation.get("source_id"), relation.get("target_id")}
    ]
    rows = await _dependent_rows(db, domain=domain, scope_id=scope_id, edge_keys=edge_keys)
    for row in rows:
        row.status = "stale"
        row.invalidated_at = _now()
    recomputed = 0
    if concept_active:
        neighborhood = _two_hop_neighborhood(active, {concept_id})
        recomputed = await _upsert_inferred(
            db,
            domain=domain,
            scope_id=scope_id,
            source_build_id=source_build_id,
            inferred=infer_all(neighborhood),
        )
    return _finish(started, len(rows), recomputed)

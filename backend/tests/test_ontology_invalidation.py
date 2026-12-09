"""Inferred-edge materialization, incremental invalidation and action audit tests."""

from __future__ import annotations

import time
import uuid
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import (
    ExpNetqaActionLog,
    OntologyCacheState,
    OntologyInferredRelation,
    User,
)
from app.experimental.netqa import actions
from app.experimental.netqa.models import ExpNetqaRelation
from app.ontology import invalidation
from app.ontology import profiles as profile_module


def _relation(
    relation_id: str,
    source: str,
    target: str,
    relation_type: str,
    *,
    strength: str = "strong",
    status: str = "active",
) -> ExpNetqaRelation:
    return ExpNetqaRelation(
        id=relation_id,
        source_id=source,
        target_id=target,
        relation_type=relation_type,
        strength=strength,
        status=status,
        confidence=0.9,
    )


async def _teacher(db: AsyncSession) -> User:
    user = User(
        id=str(uuid.uuid4()),
        username=f"inv-{uuid.uuid4().hex[:8]}",
        email=f"inv-{uuid.uuid4().hex[:8]}@test.local",
        password_hash="x" * 60,
        role="teacher",
    )
    db.add(user)
    await db.commit()
    return user


@pytest.fixture
def enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(invalidation.settings, "ontology_inferred_storage_enabled", True)


def _relation_dict(row: ExpNetqaRelation) -> dict:
    return {
        "source_id": row.source_id,
        "target_id": row.target_id,
        "relation_type": row.relation_type,
        "strength": row.strength,
        "status": row.status,
        "confidence": row.confidence,
    }


async def test_rebuild_and_incremental_invalidation(db_session: AsyncSession, enabled) -> None:
    relations = [
        _relation("ab", "A", "B", "PrerequisiteOf"),
        _relation("bc", "B", "C", "PrerequisiteOf"),
        _relation("cd", "C", "D", "ContrastsWith", strength="weak"),
        _relation("xy", "X", "Y", "ImplementedBy"),
        _relation("yz", "Y", "Z", "SolvesProblem"),
    ]
    db_session.add_all(relations)
    await db_session.commit()

    rebuilt = await invalidation.rebuild_inferred_relations(
        db_session,
        domain="netqa_exp",
        scope_id="netqa_v2_ed8",
        source_build_id="build-1",
        relations=[_relation_dict(row) for row in relations],
    )
    await db_session.commit()
    assert rebuilt["recomputed_inferred"] == 3
    rows = (await db_session.execute(select(OntologyInferredRelation))).scalars().all()
    assert {(row.source_id, row.target_id, row.rule_code) for row in rows} == {
        ("A", "C", "R2"),
        ("D", "C", "R1"),
        ("X", "Z", "R3"),
    }
    assert next(row for row in rows if row.rule_code == "R2").depends_on_edge_keys == [
        "PrerequisiteOf:A->B",
        "PrerequisiteOf:B->C",
    ]

    changed = await db_session.get(ExpNetqaRelation, "bc")
    assert changed is not None
    changed.status = "rejected"
    stats = await invalidation.invalidate_relation_change(
        db_session,
        domain="netqa_exp",
        scope_id="netqa_v2_ed8",
        relation=_relation_dict(changed),
        new_status="rejected",
    )
    await db_session.commit()
    assert stats["invalidated_inferred"] == 1
    assert stats["recomputed_inferred"] == 1
    stale = await db_session.get(
        OntologyInferredRelation, next(row.id for row in rows if row.rule_code == "R2")
    )
    assert stale is not None and stale.status == "stale" and stale.invalidated_at is not None

    changed.status = "active"
    stats = await invalidation.invalidate_relation_change(
        db_session,
        domain="netqa_exp",
        scope_id="netqa_v2_ed8",
        relation=_relation_dict(changed),
        new_status="active",
    )
    await db_session.commit()
    assert stats["recomputed_inferred"] == 2
    restored = (
        await db_session.execute(
            select(OntologyInferredRelation).where(
                OntologyInferredRelation.source_id == "A",
                OntologyInferredRelation.target_id == "C",
            )
        )
    ).scalar_one()
    assert restored.status == "active"


async def test_concept_change_invalidates_all_touching_edges(db_session: AsyncSession, enabled) -> None:
    db_session.add_all(
        [
            _relation("ab", "A", "B", "PrerequisiteOf"),
            _relation("bc", "B", "C", "PrerequisiteOf"),
        ]
    )
    await db_session.commit()
    await invalidation.rebuild_inferred_relations(
        db_session,
        domain="netqa_exp",
        scope_id="netqa_v2_ed8",
        source_build_id="build-1",
        relations=[
            _relation_dict(row)
            for row in (
                await db_session.execute(select(ExpNetqaRelation))
            ).scalars().all()
        ],
    )
    await db_session.commit()
    stats = await invalidation.invalidate_concept_change(
        db_session,
        domain="netqa_exp",
        scope_id="netqa_v2_ed8",
        concept_id="B",
        concept_active=False,
    )
    await db_session.commit()
    assert stats["invalidated_inferred"] == 1
    assert stats["recomputed_inferred"] == 0


async def test_review_action_audits_invalidation_stats(db_session: AsyncSession, enabled) -> None:
    teacher = await _teacher(db_session)
    relation = _relation("pending-ab", "A", "B", "PrerequisiteOf", status="pending")
    db_session.add(relation)
    await db_session.commit()
    result = await actions.review_relation_action(
        db_session, actor=teacher, relation_id=relation.id, action="approve"
    )
    assert result["ok"] is True
    log = (
        await db_session.execute(
            select(ExpNetqaActionLog)
            .where(ExpNetqaActionLog.action_type == "ReviewRelationAction")
            .order_by(ExpNetqaActionLog.created_at.desc())
        )
    ).scalar_one()
    assert {"invalidated_inferred", "recomputed_inferred", "elapsed_ms"} <= set(log.payload or {})


async def test_flag_off_is_noop(db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(invalidation.settings, "ontology_inferred_storage_enabled", False)
    stats = await invalidation.rebuild_inferred_relations(
        db_session,
        domain="netqa_exp",
        scope_id="netqa_v2_ed8",
        source_build_id=None,
        relations=[],
    )
    assert stats == {"invalidated_inferred": 0, "recomputed_inferred": 0, "elapsed_ms": 0.0}


@pytest.mark.asyncio
async def test_rejected_edge_recomputes_inferred_edge_with_alternate_path(
    db_session: AsyncSession, enabled
) -> None:
    relations = [
        _relation("ab", "A", "B", "PrerequisiteOf"),
        _relation("bd", "B", "D", "PrerequisiteOf"),
        _relation("ac", "A", "C", "PrerequisiteOf"),
        _relation("cd", "C", "D", "PrerequisiteOf"),
    ]
    db_session.add_all(relations)
    await db_session.commit()
    await invalidation.rebuild_inferred_relations(
        db_session,
        domain="netqa_exp",
        scope_id="netqa_v2_ed8",
        source_build_id="build-alt",
        relations=[_relation_dict(row) for row in relations],
    )
    await db_session.commit()

    changed = await db_session.get(ExpNetqaRelation, "ab")
    assert changed is not None
    changed.status = "rejected"
    stats = await invalidation.invalidate_relation_change(
        db_session,
        domain="netqa_exp",
        scope_id="netqa_v2_ed8",
        relation=_relation_dict(changed),
        new_status="rejected",
    )
    await db_session.commit()

    restored = (
        await db_session.execute(
            select(OntologyInferredRelation).where(
                OntologyInferredRelation.source_id == "A",
                OntologyInferredRelation.target_id == "D",
            )
        )
    ).scalar_one()
    assert stats["recomputed_inferred"] >= 1
    assert restored.status == "active"
    assert restored.depends_on_edge_keys == [
        "PrerequisiteOf:A->C",
        "PrerequisiteOf:C->D",
    ]


@pytest.mark.asyncio
async def test_flag_off_still_invalidates_profile_caches(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(invalidation.settings, "ontology_inferred_storage_enabled", False)
    cache_key = ("netqa_readonly", "netqa_v2_ed8", 0)

    def seed_cache() -> None:
        profile_module._CONCEPT_CACHE[cache_key] = (time.monotonic(), [])
        profile_module._INDEX_CACHE[cache_key] = (
            time.monotonic(),
            profile_module.ConceptIndex.from_concepts([]),
        )
        profile_module._RELATION_CACHE[cache_key] = (time.monotonic(), [])

    seed_cache()
    await invalidation.rebuild_inferred_relations(
        db_session,
        domain="netqa_exp",
        scope_id="netqa_v2_ed8",
        source_build_id=None,
        relations=[],
    )
    assert cache_key not in profile_module._CONCEPT_CACHE
    assert cache_key not in profile_module._INDEX_CACHE
    assert cache_key not in profile_module._RELATION_CACHE

    seed_cache()
    await invalidation.invalidate_relation_change(
        db_session,
        domain="netqa_exp",
        scope_id="netqa_v2_ed8",
        relation={"source_id": "A", "target_id": "B", "relation_type": "PrerequisiteOf"},
        new_status="rejected",
    )
    assert cache_key not in profile_module._CONCEPT_CACHE
    assert cache_key not in profile_module._RELATION_CACHE

    seed_cache()
    await invalidation.invalidate_concept_change(
        db_session,
        domain="netqa_exp",
        scope_id="netqa_v2_ed8",
        concept_id="A",
        concept_active=False,
    )
    assert cache_key not in profile_module._CONCEPT_CACHE
    assert cache_key not in profile_module._INDEX_CACHE
    assert cache_key not in profile_module._RELATION_CACHE


@pytest.mark.asyncio
async def test_cache_epoch_advances_for_cross_worker_invalidation(
    db_session: AsyncSession,
) -> None:
    await invalidation.rebuild_inferred_relations(
        db_session,
        domain="netqa_exp",
        scope_id="netqa_v2_ed8",
        source_build_id=None,
        relations=[],
    )
    await db_session.commit()
    state = await db_session.get(OntologyCacheState, ("netqa_exp", "netqa_v2_ed8"))
    assert state is not None and state.epoch == 1

    await invalidation.invalidate_relation_change(
        db_session,
        domain="netqa_exp",
        scope_id="netqa_v2_ed8",
        relation={"source_id": "A", "target_id": "B", "relation_type": "PrerequisiteOf"},
        new_status="rejected",
    )
    await db_session.commit()
    await db_session.refresh(state)
    assert state.epoch == 2


async def test_dependent_rows_uses_one_batch_query(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_session.add_all(
        [
            OntologyInferredRelation(
                id=str(uuid.uuid4()),
                domain="netqa_exp",
                scope_id="netqa_v2_ed8",
                source_id="A",
                target_id="C",
                relation_type="ancestralPrerequisiteOf",
                rule_code="R2",
                rule_version="1.0.0",
                status="active",
                depends_on_edge_keys=["PrerequisiteOf:A->B", "PrerequisiteOf:B->C"],
            ),
            OntologyInferredRelation(
                id=str(uuid.uuid4()),
                domain="netqa_exp",
                scope_id="netqa_v2_ed8",
                source_id="X",
                target_id="Z",
                relation_type="mitigatesState",
                rule_code="R3",
                rule_version="1.0.0",
                status="active",
                depends_on_edge_keys=["ImplementedBy:X->Y", "SolvesProblem:Y->Z"],
            ),
        ]
    )
    await db_session.commit()
    execute = AsyncMock(wraps=db_session.execute)
    monkeypatch.setattr(db_session, "execute", execute)

    rows = await invalidation._dependent_rows(
        db_session,
        domain="netqa_exp",
        scope_id="netqa_v2_ed8",
        edge_keys=["PrerequisiteOf:A->B", "ImplementedBy:X->Y"],
    )

    assert execute.await_count == 1
    assert {row.rule_code for row in rows} == {"R2", "R3"}


def test_profile_cache_is_bounded_and_lru() -> None:
    cache: profile_module._BoundedCache[str, int] = profile_module._BoundedCache(maxsize=2)
    cache["a"] = 1
    cache["b"] = 2
    assert cache.get("a") == 1
    cache["c"] = 3

    assert len(cache) == 2
    assert "b" not in cache
    assert list(cache) == ["a", "c"]

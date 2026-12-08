"""Inferred-edge materialization, incremental invalidation and action audit tests."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import ExpNetqaActionLog, OntologyInferredRelation, User
from app.experimental.netqa import actions
from app.experimental.netqa.models import ExpNetqaRelation
from app.ontology import invalidation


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
    assert stats["recomputed_inferred"] == 0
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
    assert restored.status == "inferred"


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
    assert {"invalidated_inferred", "recomputed_inferred", "elapsed_ms"} <= set(log.payload)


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

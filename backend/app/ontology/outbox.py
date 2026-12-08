"""Lightweight idempotent compensation for PostgreSQL-to-Neo4j ontology sync."""

from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import (
    AsyncTask,
    CourseSpace,
    OntologyConcept,
    OntologyRelation,
    OntologySyncState,
    User,
)

MAX_ATTEMPTS = 5
TASK_TYPE = "ontology_neo4j_sync"


def backoff_seconds(attempt: int) -> int:
    """Exponential delay after failed attempt 1..5: 1, 2, 4, 8, 16 seconds."""
    return 2 ** max(0, min(attempt, MAX_ATTEMPTS) - 1)


async def record_pg_revision(db: AsyncSession, *, domain: str, scope_id: str) -> OntologySyncState:
    """Advance the PG cursor after a committed ontology mutation.

    A new revision starts a fresh retry budget. Call this after the business
    transaction commits, then call enqueue_compensation with the actor user id.
    """
    state = await db.get(OntologySyncState, (domain, scope_id))
    if state is None:
        state = OntologySyncState(domain=domain, scope_id=scope_id)
        db.add(state)
    state.pg_revision = (state.pg_revision or 0) + 1
    state.attempts = 0
    state.last_error = None
    await db.commit()
    await db.refresh(state)
    return state


async def require_sync_actor(db: AsyncSession, *, user_id: str, domain: str, scope_id: str) -> User:
    """Authorize compensation writes for experimental and product scopes."""
    user = await db.get(User, user_id)
    if user is None:
        raise ValueError(f"task user not found: {user_id}")
    if domain == "product_course":
        course = await db.get(CourseSpace, scope_id)
        if course is None or (course.user_id != user_id and user.role != "teacher"):
            raise PermissionError("course not found or access denied")
    elif domain == "netqa_exp":
        if user.role != "teacher":
            raise PermissionError("teacher role required for experimental ontology sync")
    else:
        raise ValueError(f"unsupported ontology domain: {domain}")
    return user


def _task_id(domain: str, scope_id: str, revision: int) -> str:
    return str(
        uuid.uuid5(uuid.NAMESPACE_URL, f"ontology_neo4j_sync:{domain}:{scope_id}:{revision}")
    )


async def enqueue_compensation(
    db: AsyncSession,
    *,
    domain: str,
    scope_id: str,
    user_id: str,
    causation_id: str | None = None,
) -> AsyncTask | None:
    """Enqueue one idempotent compensation task for the current PG revision.

    Disabled outbox or missing NEO4J_URI is a zero-error no-op. The deterministic
    task id prevents duplicate pending/running jobs for the same scope revision.
    """
    if not settings.ontology_neo4j_outbox_enabled:
        return None
    from app.experimental.netqa import neo4j_store

    if not neo4j_store.is_configured():
        return None
    state = await db.get(OntologySyncState, (domain, scope_id))
    if state is None:
        raise ValueError("record_pg_revision must be called before enqueue_compensation")
    await require_sync_actor(db, user_id=user_id, domain=domain, scope_id=scope_id)

    task_id = _task_id(domain, scope_id, state.pg_revision)
    existing = await db.get(AsyncTask, task_id)
    if existing is not None:
        return existing
    payload = {
        "domain": domain,
        "scope_id": scope_id,
        "pg_revision": state.pg_revision,
        "causation_id": causation_id,
    }
    task = AsyncTask(
        id=task_id,
        user_id=user_id,
        task_type=TASK_TYPE,
        status="pending",
        progress=0.0,
        result=json.dumps(payload, ensure_ascii=False),
    )
    db.add(task)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        existing = await db.get(AsyncTask, task_id)
        if existing is None:
            raise
        return existing
    await db.refresh(task)
    return task


async def _load_snapshot(
    db: AsyncSession, *, domain: str, scope_id: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if domain == "netqa_exp":
        from app.experimental.netqa.service import load_ontology_from_db

        return await load_ontology_from_db(db)
    if domain != "product_course":
        raise ValueError(f"unsupported ontology domain: {domain}")

    concepts = (
        (
            await db.execute(
                select(OntologyConcept)
                .where(
                    OntologyConcept.course_space_id == scope_id,
                    OntologyConcept.status == "active",
                )
                .order_by(OntologyConcept.lexicon_id)
            )
        )
        .scalars()
        .all()
    )
    relations = (
        (
            await db.execute(
                select(OntologyRelation)
                .where(
                    OntologyRelation.course_space_id == scope_id,
                    OntologyRelation.status == "active",
                )
                .order_by(
                    OntologyRelation.source_id,
                    OntologyRelation.target_id,
                    OntologyRelation.relation_type,
                )
            )
        )
        .scalars()
        .all()
    )
    prefix = f"course:{scope_id}:"
    concept_rows = [
        {
            "id": prefix + row.lexicon_id,
            "name": row.name,
            "type": row.concept_type,
            "aliases": list(row.aliases or []),
            "section_path": row.section_path or "",
            "status": row.status,
        }
        for row in concepts
    ]
    relation_rows = [
        {
            "source_id": prefix + row.source_id,
            "target_id": prefix + row.target_id,
            "relation_type": row.relation_type,
            "strength": row.strength,
            "confidence": float(row.confidence or 0.0),
            "signal": row.signal or "",
            "status": row.status,
        }
        for row in relations
    ]
    return concept_rows, relation_rows


async def compensate(
    db: AsyncSession,
    *,
    domain: str,
    scope_id: str,
    expected_revision: int | None = None,
) -> dict[str, Any]:
    """Synchronize the current PG snapshot with at most five retries.

    The PG revision captured before the first attempt is the cursor committed on
    success. If PG advances during retries, the remaining lag stays visible and a
    later task can synchronize the newer revision.
    """
    from app.experimental.netqa import neo4j_store

    state = await db.get(OntologySyncState, (domain, scope_id))
    if state is None:
        return {"ok": False, "reason": "sync_state_missing", "degraded": True}
    if expected_revision is not None and state.neo4j_synced_revision >= expected_revision:
        return {
            "ok": True,
            "skipped": True,
            "reason": "revision_already_synced",
            "pg_revision": state.pg_revision,
            "neo4j_synced_revision": state.neo4j_synced_revision,
        }
    target_revision = state.pg_revision
    if state.neo4j_synced_revision >= target_revision:
        return {
            "ok": True,
            "skipped": True,
            "reason": "cursor_up_to_date",
            "pg_revision": state.pg_revision,
            "neo4j_synced_revision": state.neo4j_synced_revision,
        }
    if not neo4j_store.is_configured():
        return {
            "ok": False,
            "reason": "neo4j_not_configured",
            "degraded": True,
            "pg_revision": state.pg_revision,
            "neo4j_synced_revision": state.neo4j_synced_revision,
        }

    concepts, relations = await _load_snapshot(db, domain=domain, scope_id=scope_id)
    if not concepts:
        state.last_error = "no_active_concepts"
        await db.commit()
        return {
            "ok": False,
            "reason": "no_active_concepts",
            "degraded": True,
            "pg_revision": state.pg_revision,
            "neo4j_synced_revision": state.neo4j_synced_revision,
        }

    while state.attempts < MAX_ATTEMPTS:
        if not neo4j_store.is_configured():
            return {
                "ok": False,
                "reason": "neo4j_not_configured",
                "degraded": True,
                "pg_revision": state.pg_revision,
                "neo4j_synced_revision": state.neo4j_synced_revision,
            }
        state.attempts += 1
        result = await asyncio.to_thread(
            neo4j_store.sync_ontology, concepts, relations, only_active=True
        )
        if result.get("ok"):
            state.neo4j_synced_revision = max(state.neo4j_synced_revision, target_revision)
            state.attempts = 0
            state.last_error = None
            await db.commit()
            return {
                "ok": True,
                "skipped": False,
                "pg_revision": state.pg_revision,
                "neo4j_synced_revision": state.neo4j_synced_revision,
                "lag": max(0, state.pg_revision - state.neo4j_synced_revision),
                "result": result,
            }

        state.last_error = str(result.get("reason") or "neo4j_sync_failed")
        await db.commit()
        if state.attempts < MAX_ATTEMPTS:
            await asyncio.sleep(backoff_seconds(state.attempts))

    return {
        "ok": False,
        "reason": "retry_exhausted",
        "attempts": state.attempts,
        "last_error": state.last_error,
        "pg_revision": state.pg_revision,
        "neo4j_synced_revision": state.neo4j_synced_revision,
        "lag": max(0, state.pg_revision - state.neo4j_synced_revision),
    }


async def mark_neo4j_synced(
    db: AsyncSession, *, domain: str, scope_id: str, revision: int
) -> None:
    """Advance the Neo4j cursor after a successful immediate synchronization."""

    state = await db.get(OntologySyncState, (domain, scope_id))
    if state is None or state.neo4j_synced_revision >= revision:
        return
    state.neo4j_synced_revision = revision
    state.attempts = 0
    state.last_error = None
    await db.commit()


async def ontology_neo4j_lag(db: AsyncSession) -> int:
    """Return total unsynchronized PG revisions for the metrics endpoint."""
    from app.experimental.netqa import neo4j_store

    if not neo4j_store.is_configured():
        return 0
    rows = (await db.execute(select(OntologySyncState))).scalars().all()
    return sum(max(0, row.pg_revision - row.neo4j_synced_revision) for row in rows)

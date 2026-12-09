"""Lightweight idempotent compensation for PostgreSQL-to-Neo4j ontology sync."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import case, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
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


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _is_postgres(db: AsyncSession) -> bool:
    return db.bind is not None and db.bind.dialect.name == "postgresql"


async def record_pg_revision(db: AsyncSession, *, domain: str, scope_id: str) -> OntologySyncState:
    """Atomically advance the PG cursor after a committed ontology mutation.

    PostgreSQL and SQLite both use INSERT ... ON CONFLICT DO UPDATE, so concurrent
    first writers cannot collide on the composite primary key or lose increments.
    """
    now = _now()
    values = {
        "domain": domain,
        "scope_id": scope_id,
        "pg_revision": 1,
        "neo4j_synced_revision": 0,
        "attempts": 0,
        "last_error": None,
        "created_at": now,
        "updated_at": now,
    }
    stmt: Any
    if _is_postgres(db):
        stmt = pg_insert(OntologySyncState).values(**values)
        stmt = stmt.on_conflict_do_update(
            index_elements=[OntologySyncState.domain, OntologySyncState.scope_id],
            set_={
                "pg_revision": OntologySyncState.pg_revision + 1,
                "attempts": 0,
                "last_error": None,
                "updated_at": now,
            },
        )
    else:
        stmt = sqlite_insert(OntologySyncState).values(**values)
        stmt = stmt.on_conflict_do_update(
            index_elements=[OntologySyncState.domain, OntologySyncState.scope_id],
            set_={
                "pg_revision": OntologySyncState.pg_revision + 1,
                "attempts": 0,
                "last_error": None,
                "updated_at": now,
            },
        )
    await db.execute(stmt)
    await db.commit()
    state = await db.get(OntologySyncState, (domain, scope_id))
    if state is None:
        raise RuntimeError("ontology sync state missing after atomic upsert")
    await db.refresh(state)
    await db.commit()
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
    cascade_depth: int = 0,
) -> AsyncTask | None:
    """Enqueue one idempotent compensation task for the current PG revision."""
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
        "cascade_depth": cascade_depth,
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
        await db.execute(
            select(OntologyConcept)
            .where(
                OntologyConcept.course_space_id == scope_id,
                OntologyConcept.status == "active",
            )
            .order_by(OntologyConcept.lexicon_id)
        )
    ).scalars().all()
    relations = (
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
    ).scalars().all()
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


async def _read_state(db: AsyncSession, *, domain: str, scope_id: str) -> dict[str, Any] | None:
    row = (
        await db.execute(
            select(
                OntologySyncState.pg_revision,
                OntologySyncState.neo4j_synced_revision,
                OntologySyncState.attempts,
                OntologySyncState.last_error,
            ).where(OntologySyncState.domain == domain, OntologySyncState.scope_id == scope_id)
        )
    ).mappings().one_or_none()
    return dict(row) if row is not None else None


def _greatest_column(db: AsyncSession, column: Any, value: int) -> Any:
    return func.greatest(column, value) if _is_postgres(db) else func.max(column, value)


async def _mark_synced(db: AsyncSession, *, domain: str, scope_id: str, revision: int) -> None:
    """Atomically advance the cursor without resetting a newer revision's retry state."""
    unchanged = OntologySyncState.pg_revision == revision
    stmt = (
        update(OntologySyncState)
        .where(OntologySyncState.domain == domain, OntologySyncState.scope_id == scope_id)
        .values(
            neo4j_synced_revision=_greatest_column(
                db, OntologySyncState.neo4j_synced_revision, revision
            ),
            attempts=case((unchanged, 0), else_=OntologySyncState.attempts),
            last_error=case((unchanged, None), else_=OntologySyncState.last_error),
            updated_at=_now(),
        )
    )
    await db.execute(stmt)
    await db.commit()


async def _record_failure(
    db: AsyncSession, *, domain: str, scope_id: str, revision: int, error: str
) -> None:
    """Increment attempts only for the revision that actually failed."""
    stmt = (
        update(OntologySyncState)
        .where(OntologySyncState.domain == domain, OntologySyncState.scope_id == scope_id)
        .values(
            attempts=case(
                (OntologySyncState.pg_revision == revision, OntologySyncState.attempts + 1),
                else_=OntologySyncState.attempts,
            ),
            last_error=case(
                (OntologySyncState.pg_revision == revision, error),
                else_=OntologySyncState.last_error,
            ),
            updated_at=_now(),
        )
    )
    await db.execute(stmt)
    await db.commit()


def _skipped(state: dict[str, Any], reason: str) -> dict[str, Any]:
    return {
        "ok": True,
        "skipped": True,
        "reason": reason,
        "pg_revision": state["pg_revision"],
        "neo4j_synced_revision": state["neo4j_synced_revision"],
    }


def _degraded(state: dict[str, Any] | None, reason: str) -> dict[str, Any]:
    return {
        "ok": False,
        "reason": reason,
        "degraded": True,
        "pg_revision": state["pg_revision"] if state else None,
        "neo4j_synced_revision": state["neo4j_synced_revision"] if state else None,
    }


async def compensate(
    db: AsyncSession,
    *,
    domain: str,
    scope_id: str,
    expected_revision: int | None = None,
) -> dict[str, Any]:
    """Synchronize one scope with bounded retries and no transaction held during I/O.

    Each attempt reads a fresh cursor, commits/rolls back before Neo4j network I/O,
    and updates the cursor with a revision-guarded atomic statement. Sleep happens
    only after the transaction has ended, so concurrent PG revisions cannot be
    overwritten by a stale retry state.
    """
    from app.experimental.netqa import neo4j_store

    attempts_used = 0
    while True:
        state = await _read_state(db, domain=domain, scope_id=scope_id)
        await db.rollback()
        if state is None:
            return _degraded(None, "sync_state_missing")
        if expected_revision is not None and state["neo4j_synced_revision"] >= expected_revision:
            return _skipped(state, "revision_already_synced")
        target_revision = int(state["pg_revision"])
        if state["neo4j_synced_revision"] >= target_revision:
            return _skipped(state, "cursor_up_to_date")
        if not neo4j_store.is_configured():
            return _degraded(state, "neo4j_not_configured")

        attempts_used = max(attempts_used, int(state["attempts"] or 0))
        if attempts_used >= MAX_ATTEMPTS:
            return {
                "ok": False,
                "reason": "retry_exhausted",
                "attempts": attempts_used,
                "last_error": state["last_error"],
                "pg_revision": state["pg_revision"],
                "neo4j_synced_revision": state["neo4j_synced_revision"],
                "lag": max(0, state["pg_revision"] - state["neo4j_synced_revision"]),
            }

        concepts, relations = await _load_snapshot(db, domain=domain, scope_id=scope_id)
        await db.rollback()  # Neo4j I/O and backoff must not hold a PG transaction.
        attempts_used += 1
        result = await asyncio.to_thread(
            neo4j_store.sync_ontology,
            concepts,
            relations,
            only_active=True,
            scope_id=scope_id,
            replace_scope=True,
        )
        if result.get("ok"):
            await _mark_synced(db, domain=domain, scope_id=scope_id, revision=target_revision)
            fresh = await _read_state(db, domain=domain, scope_id=scope_id)
            await db.rollback()
            if fresh is None:
                return _degraded(None, "sync_state_missing")
            return {
                "ok": True,
                "skipped": False,
                "pg_revision": fresh["pg_revision"],
                "neo4j_synced_revision": fresh["neo4j_synced_revision"],
                "lag": max(0, fresh["pg_revision"] - fresh["neo4j_synced_revision"]),
                "result": result,
            }

        error = str(result.get("reason") or "neo4j_sync_failed")
        await _record_failure(
            db, domain=domain, scope_id=scope_id, revision=target_revision, error=error
        )
        fresh = await _read_state(db, domain=domain, scope_id=scope_id)
        await db.rollback()  # End the read transaction before sleeping.
        if fresh is None:
            return _degraded(None, "sync_state_missing")
        if fresh["neo4j_synced_revision"] >= fresh["pg_revision"]:
            return _skipped(fresh, "cursor_up_to_date")
        attempts_used = max(attempts_used, int(fresh["attempts"] or 0))
        if attempts_used >= MAX_ATTEMPTS:
            return {
                "ok": False,
                "reason": "retry_exhausted",
                "attempts": attempts_used,
                "last_error": fresh["last_error"],
                "pg_revision": fresh["pg_revision"],
                "neo4j_synced_revision": fresh["neo4j_synced_revision"],
                "lag": max(0, fresh["pg_revision"] - fresh["neo4j_synced_revision"]),
            }
        await asyncio.sleep(backoff_seconds(attempts_used))


async def mark_neo4j_synced(
    db: AsyncSession, *, domain: str, scope_id: str, revision: int
) -> None:
    """Atomically advance the Neo4j cursor after a successful immediate sync."""
    unchanged = OntologySyncState.pg_revision == revision
    stmt = (
        update(OntologySyncState)
        .where(OntologySyncState.domain == domain, OntologySyncState.scope_id == scope_id)
        .values(
            neo4j_synced_revision=_greatest_column(
                db, OntologySyncState.neo4j_synced_revision, revision
            ),
            attempts=case((unchanged, 0), else_=OntologySyncState.attempts),
            last_error=case((unchanged, None), else_=OntologySyncState.last_error),
            updated_at=_now(),
        )
    )
    await db.execute(stmt)
    await db.commit()


async def ontology_neo4j_lag(db: AsyncSession) -> int:
    """Return total unsynchronized PG revisions for the metrics endpoint."""
    from app.experimental.netqa import neo4j_store

    if not neo4j_store.is_configured():
        return 0
    rows = (await db.execute(select(OntologySyncState))).scalars().all()
    return sum(max(0, row.pg_revision - row.neo4j_synced_revision) for row in rows)

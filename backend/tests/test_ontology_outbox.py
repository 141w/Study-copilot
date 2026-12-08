"""M3 ontology sync cursor, outbox retry and worker regression tests."""

from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import task_worker
from app.db import AsyncTask, OntologySyncState, User
from app.ontology import outbox

BACKEND = Path(__file__).resolve().parents[1]
MIGRATION = BACKEND / "alembic/versions/f5a6b7c8d9e0_ontology_sync_state.py"


def _load_migration():
    spec = importlib.util.spec_from_file_location("ontology_m3_migration", MIGRATION)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _test_migration_upgrade_and_downgrade():
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        migration = _load_migration()
        migration.op = Operations(MigrationContext.configure(conn))
        migration.upgrade()
        columns = {column["name"] for column in sa.inspect(conn).get_columns("ontology_sync_state")}
        assert columns == {
            "domain",
            "scope_id",
            "pg_revision",
            "neo4j_synced_revision",
            "attempts",
            "last_error",
            "created_at",
            "updated_at",
        }
        conn.execute(
            sa.text(
                "INSERT INTO ontology_sync_state (domain, scope_id) "
                "VALUES ('netqa_exp', 'netqa_v2_ed8')"
            )
        )
        row = (
            conn.execute(
                sa.text(
                    "SELECT pg_revision, neo4j_synced_revision, attempts FROM ontology_sync_state"
                )
            )
            .mappings()
            .one()
        )
        assert dict(row) == {"pg_revision": 0, "neo4j_synced_revision": 0, "attempts": 0}
        migration.downgrade()
        assert "ontology_sync_state" not in sa.inspect(conn).get_table_names()


def test_m3_migration_upgrade_and_downgrade():
    _test_migration_upgrade_and_downgrade()


async def _user(db: AsyncSession) -> User:
    user = User(
        id="outbox-user",
        username="outbox-user",
        email="outbox@example.com",
        password_hash="x" * 60,
        role="teacher",
    )
    db.add(user)
    await db.commit()
    return user


def test_backoff_is_exponential_and_capped():
    assert [outbox.backoff_seconds(attempt) for attempt in range(1, 6)] == [1, 2, 4, 8, 16]
    assert outbox.backoff_seconds(99) == 16


@pytest.mark.asyncio
async def test_record_pg_revision_increments_and_resets_retry_budget(db_session: AsyncSession):
    first = await outbox.record_pg_revision(db_session, domain="netqa_exp", scope_id="netqa_v2_ed8")
    assert (first.pg_revision, first.neo4j_synced_revision, first.attempts) == (1, 0, 0)
    first.attempts = 3
    first.last_error = "temporary"
    await db_session.commit()

    second = await outbox.record_pg_revision(
        db_session, domain="netqa_exp", scope_id="netqa_v2_ed8"
    )
    assert (second.pg_revision, second.neo4j_synced_revision, second.attempts) == (2, 0, 0)
    assert second.last_error is None


@pytest.mark.asyncio
async def test_record_pg_revision_is_atomic_under_concurrent_first_writers(test_engine):
    maker = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)
    async with maker() as first_db, maker() as second_db:
        first, second = await asyncio.gather(
            outbox.record_pg_revision(
                first_db, domain="netqa_exp", scope_id="concurrent-scope"
            ),
            outbox.record_pg_revision(
                second_db, domain="netqa_exp", scope_id="concurrent-scope"
            ),
        )
    assert first.pg_revision in {1, 2}
    assert second.pg_revision in {1, 2}
    async with maker() as check_db:
        state = await check_db.get(OntologySyncState, ("netqa_exp", "concurrent-scope"))
        assert state is not None and state.pg_revision == 2


@pytest.mark.asyncio
async def test_enqueue_compensation_is_idempotent(db_session: AsyncSession, monkeypatch):
    user = await _user(db_session)
    await outbox.record_pg_revision(db_session, domain="netqa_exp", scope_id="netqa_v2_ed8")
    monkeypatch.setattr(outbox.settings, "ontology_neo4j_outbox_enabled", True)
    from app.experimental.netqa import neo4j_store

    monkeypatch.setattr(neo4j_store, "is_configured", lambda: True)

    first = await outbox.enqueue_compensation(
        db_session,
        domain="netqa_exp",
        scope_id="netqa_v2_ed8",
        user_id=user.id,
        causation_id="action-1",
    )
    second = await outbox.enqueue_compensation(
        db_session,
        domain="netqa_exp",
        scope_id="netqa_v2_ed8",
        user_id=user.id,
        causation_id="action-1",
    )
    assert first is not None and second is not None
    assert first.id == second.id
    rows = (await db_session.execute(sa.select(AsyncTask))).scalars().all()
    assert len(rows) == 1
    assert rows[0].task_type == outbox.TASK_TYPE


@pytest.mark.asyncio
async def test_enqueue_compensation_is_noop_when_disabled_or_unconfigured(
    db_session: AsyncSession, monkeypatch
):
    user = await _user(db_session)
    await outbox.record_pg_revision(db_session, domain="netqa_exp", scope_id="netqa_v2_ed8")
    from app.experimental.netqa import neo4j_store

    monkeypatch.setattr(outbox.settings, "ontology_neo4j_outbox_enabled", False)
    monkeypatch.setattr(neo4j_store, "is_configured", lambda: True)
    assert (
        await outbox.enqueue_compensation(
            db_session, domain="netqa_exp", scope_id="netqa_v2_ed8", user_id=user.id
        )
        is None
    )

    monkeypatch.setattr(outbox.settings, "ontology_neo4j_outbox_enabled", True)
    monkeypatch.setattr(neo4j_store, "is_configured", lambda: False)
    assert (
        await outbox.enqueue_compensation(
            db_session, domain="netqa_exp", scope_id="netqa_v2_ed8", user_id=user.id
        )
        is None
    )


@pytest.mark.asyncio
async def test_compensate_advances_cursor_and_is_idempotent(db_session: AsyncSession, monkeypatch):
    state = OntologySyncState(domain="netqa_exp", scope_id="netqa_v2_ed8", pg_revision=2)
    db_session.add(state)
    await db_session.commit()
    from app.experimental.netqa import neo4j_store

    monkeypatch.setattr(neo4j_store, "is_configured", lambda: True)
    monkeypatch.setattr(
        outbox,
        "_load_snapshot",
        AsyncMock(return_value=([{"id": "C1"}], [])),
    )
    monkeypatch.setattr(neo4j_store, "sync_ontology", lambda *args, **kwargs: {"ok": True})

    result = await outbox.compensate(
        db_session, domain="netqa_exp", scope_id="netqa_v2_ed8", expected_revision=2
    )
    assert result["ok"] is True
    await db_session.refresh(state)
    assert (state.pg_revision, state.neo4j_synced_revision, state.attempts) == (2, 2, 0)

    skipped = await outbox.compensate(
        db_session, domain="netqa_exp", scope_id="netqa_v2_ed8", expected_revision=2
    )
    assert skipped["skipped"] is True


@pytest.mark.asyncio
async def test_compensate_does_not_overwrite_newer_revision(db_session: AsyncSession, monkeypatch):
    state = OntologySyncState(domain="netqa_exp", scope_id="netqa_v2_ed8", pg_revision=1)
    db_session.add(state)
    await db_session.commit()
    from app.experimental.netqa import neo4j_store

    monkeypatch.setattr(neo4j_store, "is_configured", lambda: True)
    monkeypatch.setattr(
        outbox, "_load_snapshot", AsyncMock(return_value=([{"id": "C1"}], []))
    )
    calls = 0

    async def fake_to_thread(_fn, *_args, **_kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            await outbox.record_pg_revision(
                db_session, domain="netqa_exp", scope_id="netqa_v2_ed8"
            )
        return {"ok": True}

    monkeypatch.setattr(outbox.asyncio, "to_thread", fake_to_thread)
    result = await outbox.compensate(
        db_session, domain="netqa_exp", scope_id="netqa_v2_ed8"
    )
    assert result["ok"] is True
    assert result["pg_revision"] == 2
    assert result["neo4j_synced_revision"] == 1
    assert result["lag"] == 1
    await db_session.refresh(state)
    assert state.attempts == 0


@pytest.mark.asyncio
async def test_compensate_retries_at_most_five_times(db_session: AsyncSession, monkeypatch):
    state = OntologySyncState(domain="netqa_exp", scope_id="netqa_v2_ed8", pg_revision=1)
    db_session.add(state)
    await db_session.commit()
    from app.experimental.netqa import neo4j_store

    monkeypatch.setattr(neo4j_store, "is_configured", lambda: True)
    monkeypatch.setattr(
        outbox,
        "_load_snapshot",
        AsyncMock(return_value=([{"id": "C1"}], [])),
    )
    calls = []

    def fail_sync(*args, **kwargs):
        calls.append(1)
        return {"ok": False, "reason": "unreachable", "degraded": True}

    monkeypatch.setattr(neo4j_store, "sync_ontology", fail_sync)
    async def fake_sleep(_seconds: float) -> None:
        assert db_session.in_transaction() is False

    sleep = AsyncMock(side_effect=fake_sleep)
    monkeypatch.setattr(outbox.asyncio, "sleep", sleep)

    result = await outbox.compensate(db_session, domain="netqa_exp", scope_id="netqa_v2_ed8")
    assert result["reason"] == "retry_exhausted"
    assert result["attempts"] == 5
    assert len(calls) == 5
    assert [call.args[0] for call in sleep.await_args_list] == [1, 2, 4, 8]


@pytest.mark.asyncio
async def test_compensate_gracefully_degrades_without_neo4j(db_session: AsyncSession, monkeypatch):
    state = OntologySyncState(domain="netqa_exp", scope_id="netqa_v2_ed8", pg_revision=1)
    db_session.add(state)
    await db_session.commit()
    from app.experimental.netqa import neo4j_store

    monkeypatch.setattr(neo4j_store, "is_configured", lambda: False)
    snapshot = AsyncMock()
    monkeypatch.setattr(outbox, "_load_snapshot", snapshot)

    result = await outbox.compensate(db_session, domain="netqa_exp", scope_id="netqa_v2_ed8")
    assert result["degraded"] is True
    assert result["reason"] == "neo4j_not_configured"
    snapshot.assert_not_awaited()


@pytest.mark.asyncio
async def test_ontology_neo4j_lag_sums_scope_revisions(db_session: AsyncSession, monkeypatch):
    db_session.add_all(
        [
            OntologySyncState(
                domain="netqa_exp", scope_id="netqa_v2_ed8", pg_revision=3, neo4j_synced_revision=1
            ),
            OntologySyncState(
                domain="product_course", scope_id="course-1", pg_revision=2, neo4j_synced_revision=2
            ),
        ]
    )
    await db_session.commit()
    from app.experimental.netqa import neo4j_store

    monkeypatch.setattr(neo4j_store, "is_configured", lambda: True)
    assert await outbox.ontology_neo4j_lag(db_session) == 2
    monkeypatch.setattr(neo4j_store, "is_configured", lambda: False)
    assert await outbox.ontology_neo4j_lag(db_session) == 0


@pytest.mark.asyncio
async def test_worker_runs_ontology_compensation(monkeypatch):
    compensate = AsyncMock(return_value={"ok": True})
    authorize = AsyncMock(return_value=AsyncMock())
    monkeypatch.setattr(outbox, "compensate", compensate)
    monkeypatch.setattr(outbox, "require_sync_actor", authorize)
    job = task_worker.TaskJob(
        "task-1",
        "user-1",
        outbox.TASK_TYPE,
        {"domain": "netqa_exp", "scope_id": "netqa_v2_ed8", "pg_revision": 3},
    )
    db = AsyncMock()
    result = await task_worker._run_ontology_neo4j_sync(job, db)
    assert result == {"ok": True}
    authorize.assert_awaited_once_with(
        db, user_id="user-1", domain="netqa_exp", scope_id="netqa_v2_ed8"
    )
    compensate.assert_awaited_once_with(
        db,
        domain="netqa_exp",
        scope_id="netqa_v2_ed8",
        expected_revision=3,
    )

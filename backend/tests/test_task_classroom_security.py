"""Cross-tenant and internal-task boundary regressions."""

import asyncio
import json
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api import classroom_api
from app.core import task_worker
from app.db import AsyncTask, Base, CourseSpace, Document, OntologyBuild, User
from app.services import task_service
from app.utils.auth import create_access_token


@pytest.fixture
async def security_user(db_session):
    user = User(id="security-user", username="security_user", email="security@example.com", password_hash="x" * 60)
    db_session.add(user)
    await db_session.commit()
    return user


def _auth(user):
    return {"Authorization": f"Bearer {create_access_token({'sub': user.id, 'username': user.username})}"}


async def test_fetch_payload_rejects_non_uuid_before_db_or_disk(monkeypatch):
    db = AsyncMock()
    monkeypatch.setattr(classroom_api.settings, "classroom_enabled", True)
    with pytest.raises(HTTPException) as exc:
        await classroom_api._fetch_classroom_payload("../secret", db, SimpleNamespace(id="u1"))
    assert exc.value.status_code == 422
    db.execute.assert_not_awaited()


def _disk_root(tmp_path, monkeypatch, target_id, *, symlink=False):
    root = tmp_path / "backend"
    classrooms = root / "classroom" / "data" / "classrooms"
    classrooms.mkdir(parents=True)
    path = classrooms / f"{target_id}.json"
    if symlink:
        outside = tmp_path / "outside.json"
        outside.write_text(json.dumps({"title": "secret"}))
        path.symlink_to(outside)
    else:
        path.write_text(json.dumps({"title": "owned"}))
    monkeypatch.setattr(classroom_api, "__file__", str(root / "backend" / "app" / "api" / "classroom_api.py"))
    monkeypatch.setattr(classroom_api.settings, "classroom_enabled", True)


async def test_fetch_payload_requires_owned_course_before_disk(db_session, security_user, monkeypatch, tmp_path):
    target_id = str(uuid.uuid4())
    _disk_root(tmp_path, monkeypatch, target_id)
    with pytest.raises(HTTPException) as exc:
        await classroom_api._fetch_classroom_payload(target_id, db_session, security_user)
    assert exc.value.status_code == 404


async def test_fetch_payload_rejects_symlink_escape(db_session, security_user, monkeypatch, tmp_path):
    target_id = str(uuid.uuid4())
    _disk_root(tmp_path, monkeypatch, target_id, symlink=True)
    db_session.add(CourseSpace(id=target_id, user_id=security_user.id, name="owned"))
    await db_session.commit()
    with pytest.raises(HTTPException) as exc:
        await classroom_api._fetch_classroom_payload(target_id, db_session, security_user)
    assert exc.value.status_code == 404


async def test_fetch_payload_reads_owned_file_inside_classrooms(db_session, security_user, monkeypatch, tmp_path):
    target_id = str(uuid.uuid4())
    _disk_root(tmp_path, monkeypatch, target_id)
    db_session.add(CourseSpace(id=target_id, user_id=security_user.id, name="owned"))
    await db_session.commit()
    result = await classroom_api._fetch_classroom_payload(target_id, db_session, security_user)
    assert result["classroom"]["title"] == "owned"


async def test_status_rejects_invalid_job_id(client, security_user, monkeypatch):
    monkeypatch.setattr(classroom_api.settings, "classroom_enabled", True)
    poll = AsyncMock()
    monkeypatch.setattr(classroom_api.classroom_service, "poll_generation_status", poll)
    response = await client.get("/api/classroom/not-a-uuid/status", headers=_auth(security_user))
    assert response.status_code == 422
    poll.assert_not_awaited()


async def test_status_rejects_foreign_job(client, db_session, security_user, monkeypatch):
    job_id = str(uuid.uuid4())
    db_session.add(CourseSpace(id=str(uuid.uuid4()), user_id="other-user", name="foreign", description=json.dumps({"job_id": job_id})))
    await db_session.commit()
    monkeypatch.setattr(classroom_api.settings, "classroom_enabled", True)
    poll = AsyncMock()
    monkeypatch.setattr(classroom_api.classroom_service, "poll_generation_status", poll)
    response = await client.get(f"/api/classroom/{job_id}/status", headers=_auth(security_user))
    assert response.status_code == 404
    poll.assert_not_awaited()


@pytest.mark.parametrize("ownership_source", ["course", "task"])
async def test_status_allows_owned_job(client, db_session, security_user, monkeypatch, ownership_source):
    job_id = str(uuid.uuid4())
    if ownership_source == "course":
        db_session.add(CourseSpace(id=str(uuid.uuid4()), user_id=security_user.id, name="owned", description=json.dumps({"job_id": job_id})))
    else:
        db_session.add(AsyncTask(id=str(uuid.uuid4()), user_id=security_user.id, task_type="classroom_generate", status="pending", result=json.dumps({"job_id": job_id})))
    await db_session.commit()
    monkeypatch.setattr(classroom_api.settings, "classroom_enabled", True)
    poll = AsyncMock(return_value={"status": "running", "done": False})
    sync = AsyncMock(return_value=None)
    monkeypatch.setattr(classroom_api.classroom_service, "poll_generation_status", poll)
    monkeypatch.setattr(classroom_api.classroom_service, "sync_completed_classroom_job", sync)
    response = await client.get(f"/api/classroom/{job_id}/status", headers=_auth(security_user))
    assert response.status_code == 200
    poll.assert_awaited_once_with(job_id)
    sync.assert_awaited_once()


@pytest.mark.parametrize("task_type", ["document_process", "quiz_generate"])
async def test_public_task_whitelist_allows_user_tasks(client, security_user, monkeypatch, task_type):
    enqueue = AsyncMock()
    monkeypatch.setattr(task_worker, "enqueue", enqueue)
    response = await client.post("/api/tasks", json={"task_type": task_type, "payload": {}}, headers=_auth(security_user))
    assert response.status_code == 201
    assert response.json()["task_type"] == task_type
    enqueue.assert_awaited_once()


@pytest.mark.parametrize("task_type", ["classroom_generate", "document_auto_tag", "course_ontology_build", "ontology_neo4j_sync", "unknown_internal_task"])
async def test_public_task_whitelist_rejects_internal_tasks(client, db_session, security_user, monkeypatch, task_type):
    enqueue = AsyncMock()
    monkeypatch.setattr(task_worker, "enqueue", enqueue)
    response = await client.post("/api/tasks", json={"task_type": task_type, "payload": {}}, headers=_auth(security_user))
    assert response.status_code == 400
    enqueue.assert_not_awaited()
    assert (await db_session.execute(select(AsyncTask))).scalars().all() == []


@pytest.fixture
async def worker_engine(tmp_path, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/worker.db")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(task_worker, "AsyncSessionLocal", maker)
    yield maker
    await engine.dispose()


async def _seed_worker_case(maker, task_type, owned):
    record_owner = "attacker" if owned else "victim"
    record_id = str(uuid.uuid4())
    async with maker() as db:
        db.add_all([
            User(id="attacker", username="attacker", email="attacker@example.com", password_hash="x"),
            User(id="victim", username="victim", email="victim@example.com", password_hash="x"),
        ])
        if task_type == "document_process":
            db.add(Document(id=record_id, user_id=record_owner, filename="doc.pdf", file_path="/tmp/doc.pdf", status="processing"))
            payload = {"doc_id": record_id}
        else:
            course_id = str(uuid.uuid4())
            db.add(CourseSpace(id=course_id, user_id=record_owner, name="course"))
            db.add(OntologyBuild(id=record_id, course_space_id=course_id, user_id=record_owner, status="running"))
            payload = {"course_space_id": course_id, "build_id": record_id}
        task = await task_service.create_task(db, "attacker", task_type, payload)
        job = task_worker.TaskJob(task.id, "attacker", task_type, payload)
    return job, record_id


@pytest.mark.parametrize("failure_mode", ["exception", "timeout"])
@pytest.mark.parametrize("owned", [False, True])
@pytest.mark.parametrize("task_type", ["document_process", "course_ontology_build"])
async def test_worker_failure_cleanup_respects_record_owner(worker_engine, monkeypatch, failure_mode, owned, task_type):
    job, record_id = await _seed_worker_case(worker_engine, task_type, owned)
    if failure_mode == "exception":
        monkeypatch.setattr(task_worker, f"_run_{task_type}", AsyncMock(side_effect=RuntimeError("boom")))
    else:
        async def hang(*_args):
            await asyncio.sleep(60)
        monkeypatch.setattr(task_worker, f"_run_{task_type}", hang)
        monkeypatch.setattr(task_worker, "TASK_TIMEOUT_SEC", 0.01)
        monkeypatch.setattr(task_worker, "COURSE_ONTOLOGY_TASK_TIMEOUT_SEC", 0.01)
    await task_worker._execute_job(job)
    model = Document if task_type == "document_process" else OntologyBuild
    expected = ("error" if task_type == "document_process" else "failed") if owned else ("processing" if task_type == "document_process" else "running")
    async with worker_engine() as db:
        assert (await db.get(model, record_id)).status == expected

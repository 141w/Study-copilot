"""Wave-A2 覆盖：api/teacher.py 全 17 路由（依赖覆盖 + 服务层 mock，不触真实 DB 写）。"""

from __future__ import annotations

import uuid
from contextlib import ExitStack
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.api.auth import require_teacher
from app.db import get_db
from app.db.database import CourseSpace, User
from app.main import app


class _Teacher:
    id = "t1"
    role = "teacher"


@pytest.fixture
async def tclient(db_session):
    async def _get_db():
        yield db_session

    app.dependency_overrides[get_db] = _get_db
    app.dependency_overrides[require_teacher] = lambda: _Teacher()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_students_endpoints(tclient):
    with patch("app.services.dual_role_service.list_students", new=AsyncMock(return_value={"ok": True, "count": 0, "items": []})):
        r = await tclient.get("/api/teacher/students")
        assert r.status_code == 200
    with patch("app.services.dual_role_service.set_student_status", new=AsyncMock(return_value={"ok": True, "id": "s1"})):
        r = await tclient.patch("/api/teacher/students/s1", json={"is_active": False})
        assert r.status_code == 200
    with patch("app.services.dual_role_service.set_student_status", new=AsyncMock(return_value={"ok": False})):
        r = await tclient.patch("/api/teacher/students/none", json={})
        assert r.status_code == 404
    with patch("app.services.dual_role_service.get_student_profile", new=AsyncMock(return_value={"ok": True})):
        assert (await tclient.get("/api/teacher/students/s1/profile")).status_code == 200
    with patch("app.services.dual_role_service.get_student_profile", new=AsyncMock(return_value={"ok": False})):
        assert (await tclient.get("/api/teacher/students/x/profile")).status_code == 404


@pytest.mark.asyncio
async def test_analytics_endpoints(tclient):
    with ExitStack() as st:
        st.enter_context(patch("app.services.dual_role_service.question_concepts_analytics", new=AsyncMock(return_value={"ok": True})))
        st.enter_context(patch("app.services.dual_role_service.class_wrong_questions", new=AsyncMock(return_value={"ok": True})))
        st.enter_context(patch("app.services.dual_role_service.weak_alerts", new=AsyncMock(return_value={"ok": True})))
        assert (await tclient.get("/api/teacher/analytics/question-concepts")).status_code == 200
        assert (await tclient.get("/api/teacher/analytics/wrong-questions")).status_code == 200
        assert (await tclient.get("/api/teacher/analytics/weak-alerts")).status_code == 200


@pytest.mark.asyncio
async def test_tbox_endpoints(tclient):
    with patch("app.experimental.netqa.tbox_service.list_extensions", new=AsyncMock(return_value={"ok": True, "items": []})):
        assert (await tclient.get("/api/teacher/tbox-extensions")).status_code == 200
    with patch("app.experimental.netqa.actions.propose_and_approve_tbox_action", new=AsyncMock(return_value={"ok": True, "id": "e1", "status": "approved"})):
        r = await tclient.post("/api/teacher/tbox-extensions", json={"kind": "class", "code_name": "Xx", "display_name": "n"})
        assert r.status_code == 200
    from app.experimental.netqa.actions import ActionError
    with patch("app.experimental.netqa.actions.propose_and_approve_tbox_action", new=AsyncMock(side_effect=ActionError("bad"))):
        r = await tclient.post("/api/teacher/tbox-extensions", json={"kind": "class", "code_name": "Xx", "display_name": "n"})
        assert r.status_code == 422
    with ExitStack() as st:
        st.enter_context(patch("app.experimental.netqa.tbox_service.review_extension", new=AsyncMock(return_value={"ok": True, "status": "approved"})))
        st.enter_context(patch("app.experimental.netqa.actions.write_audit", new=AsyncMock(return_value=None)))
        assert (await tclient.patch("/api/teacher/tbox-extensions/e1/review", json={"action": "approve"})).status_code == 200
    with patch("app.experimental.netqa.tbox_service.review_extension", new=AsyncMock(return_value={"ok": False})):
        assert (await tclient.patch("/api/teacher/tbox-extensions/e9/review", json={"action": "reject"})).status_code == 404


@pytest.mark.asyncio
async def test_concept_curate_endpoints(tclient):
    with patch("app.experimental.netqa.actions.curate_concept_action", new=AsyncMock(return_value={"ok": True})):
        assert (await tclient.patch("/api/teacher/concepts/c1", json={"status": "active"})).status_code == 200
    with patch("app.experimental.netqa.actions.curate_concept_action", new=AsyncMock(return_value={"ok": False})):
        assert (await tclient.patch("/api/teacher/concepts/x", json={})).status_code == 404
    from app.experimental.netqa.actions import ActionError
    with patch("app.experimental.netqa.actions.curate_concept_action", new=AsyncMock(side_effect=ActionError("c1"))):
        assert (await tclient.patch("/api/teacher/concepts/c1", json={"concept_type": "CONCEPT"})).status_code == 422


@pytest.mark.asyncio
async def test_actions_and_publish(tclient):
    with patch("app.experimental.netqa.actions.list_action_logs", new=AsyncMock(return_value={"ok": True, "items": []})):
        assert (await tclient.get("/api/teacher/actions")).status_code == 200
    with patch("app.experimental.netqa.actions.publish_ontology_action", new=AsyncMock(return_value={"ok": True})):
        assert (await tclient.post("/api/teacher/ontology/publish")).status_code == 200
    from app.experimental.netqa.actions import ActionError
    with patch("app.experimental.netqa.actions.publish_ontology_action", new=AsyncMock(side_effect=ActionError("v"))):
        assert (await tclient.post("/api/teacher/ontology/publish")).status_code == 422


@pytest.mark.asyncio
async def test_quiz_endpoints(tclient):
    with patch("app.services.dual_role_service.assign_quizzes", new=AsyncMock(return_value={"ok": True, "assigned": []})):
        r = await tclient.post("/api/teacher/quizzes/assign", json={"quiz_ids": ["q1"], "assigned_class": "c"})
        assert r.status_code == 200
    with patch("app.services.dual_role_service.quiz_stats", new=AsyncMock(return_value={"ok": True})):
        assert (await tclient.get("/api/teacher/quizzes/stats")).status_code == 200


@pytest.mark.asyncio
async def test_course_engine_endpoint(tclient, db_session):
    u = User(id="t1", username="tt1", email="tt1@e.com", password_hash="x", role="teacher")
    db_session.add(u)
    db_session.add(CourseSpace(id="crs1", user_id="t1", name="网络", ontology_engine="netqa_v2_ed8", is_public_course=True))
    await db_session.commit()
    r = await tclient.get("/api/teacher/courses/crs1/ontology-engine")
    assert r.status_code == 200
    assert r.json()["ontology_engine"] == "netqa_v2_ed8"
    assert (await tclient.get("/api/teacher/courses/none/ontology-engine")).status_code == 404


@pytest.mark.asyncio
async def test_ingest_endpoints(tclient):
    with patch("app.experimental.netqa.ingest_service.ingest_supported_meta", return_value={"source_types": ["textbook"], "extensions": ["txt"]}):
        assert (await tclient.get("/api/teacher/ingest/meta")).status_code == 200
    ok_res = {"ok": True, "filename": "f.txt", "document_ids": ["d1"], "chunks": 1}
    with ExitStack() as st:
        st.enter_context(patch("app.experimental.netqa.ingest_service.ingest_upload", new=AsyncMock(return_value=ok_res)))
        st.enter_context(patch("app.experimental.netqa.actions.write_audit", new=AsyncMock(return_value=None)))
        files = {"file": ("f.txt", b"hello", "text/plain")}
        r = await tclient.post("/api/teacher/ingest", params={"source_type": "textbook"}, files=files)
        assert r.status_code == 200
    with patch("app.experimental.netqa.ingest_service.ingest_upload", new=AsyncMock(side_effect=ValueError("bad type"))):
        files = {"file": ("f.txt", b"hello", "text/plain")}
        r = await tclient.post("/api/teacher/ingest", params={"source_type": "textbook"}, files=files)
        assert r.status_code == 422

@pytest.mark.asyncio
async def test_ingest_profile_param_passthrough(tclient):
    captured: dict = {}

    async def _fake(**kwargs):
        captured.update(kwargs)
        return {"ok": True, "document_ids": ["d1"], "chunks": 1, "profile": kwargs.get("profile")}

    with ExitStack() as st:
        st.enter_context(patch("app.experimental.netqa.ingest_service.ingest_upload", new=_fake))
        st.enter_context(patch("app.experimental.netqa.actions.write_audit", new=AsyncMock(return_value=None)))
        files = {"file": ("b.pdf", b"x", "application/pdf")}
        r = await tclient.post(
            "/api/teacher/ingest",
            params={"source_type": "textbook", "profile": "ed8", "page_offset": "3", "qa_isolation": "true"},
            files=files,
        )
    assert r.status_code == 200
    assert captured.get("profile") == "ed8"
    assert captured.get("page_offset") == 3
    assert captured.get("qa_isolation") is True
    files2 = {"file": ("b.pdf", b"x", "application/pdf")}
    r2 = await tclient.post("/api/teacher/ingest", params={"source_type": "textbook", "profile": "bogus"}, files=files2)
    assert r2.status_code == 422


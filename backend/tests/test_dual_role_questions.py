"""三问到端联调细节的后端回归：公共课程只读访问、五源上传入库、本体报告别名。"""

from __future__ import annotations

import uuid
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.db.database import CourseSpace, Document, User
from app.experimental.netqa import ingest_service
from app.services import course_service


async def _mk_user(db, *, username, role="student", class_name=None):
    u = User(id=str(uuid.uuid4()), username=username, email=f"{username}@e.com",
             password_hash="x", role=role, class_name=class_name)
    db.add(u)
    await db.commit()
    return u


# ── Q1：公共课程学生只读访问 ────────────────────────────────────────────


@pytest.mark.asyncio
async def test_student_can_read_public_course_but_not_private(db_session):
    teacher = await _mk_user(db_session, username="q_t1", role="teacher")
    student = await _mk_user(db_session, username="q_s1", role="student")
    public = CourseSpace(id=str(uuid.uuid4()), user_id=teacher.id, name="网络公共课",
                         ontology_engine="netqa_v2_ed8", is_public_course=True)
    private = CourseSpace(id=str(uuid.uuid4()), user_id=teacher.id, name="教师私有课",
                          ontology_engine="standard", is_public_course=False)
    db_session.add_all([public, private])
    await db_session.commit()

    # 公共课可读
    c = await course_service.get_accessible_course(db_session, student, public.id)
    assert c.id == public.id

    # 私有课 404（不泄露存在性）
    from app.exceptions import NotFoundError

    with pytest.raises(NotFoundError):
        await course_service.get_accessible_course(db_session, student, private.id)

    # 可见列表含公共课、不含他人私有课
    visible = await course_service.list_accessible_courses(db_session, student)
    ids = {x.id for x in visible}
    assert public.id in ids and private.id not in ids


@pytest.mark.asyncio
async def test_public_course_documents_do_not_leak_private_docs(db_session):
    teacher = await _mk_user(db_session, username="q_t2", role="teacher")
    student = await _mk_user(db_session, username="q_s2", role="student")
    public = CourseSpace(id=str(uuid.uuid4()), user_id=teacher.id, name="公课",
                         ontology_engine="netqa_v2_ed8", is_public_course=True)
    db_session.add(public)
    await db_session.commit()
    # 教师私有 document 挂在公共课程上
    db_session.add(Document(id=str(uuid.uuid4()), user_id=teacher.id, course_space_id=public.id,
                            filename="t.pdf", file_path="/tmp/t.pdf", status="ready", chunk_count=1))
    await db_session.commit()
    docs = await course_service.get_course_documents(db_session, student, public.id)
    assert docs == []  # 学生看不到教师私有标准资料


# ── Q2：五源上传入库 ────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_ingest_meta_and_validation():
    meta = ingest_service.ingest_supported_meta()
    assert "textbook" in meta["source_types"]
    assert "slides" in meta["source_types"]
    assert "pdf" in meta["extensions"]
    assert ingest_service.is_allowed("x.PDF") is True
    assert ingest_service.is_allowed("x.exe") is False
    with pytest.raises(ValueError):
        await ingest_service.ingest_upload(
            filename="a.txt", content=b"hi", source_type="exam", corpus_version="v"
        )
    with pytest.raises(ValueError):
        await ingest_service.ingest_upload(
            filename="a.exe", content=b"hi", source_type="textbook", corpus_version="v"
        )


# ── Q3：本体报告字段别名 ────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_ontology_report_exposes_flat_aliases():
    from app.experimental.netqa import router as netqa_router

    fake_report = {
        "ok": True,
        "concepts": 3,
        "relations": 1,
        "validation": {"rules": [], "total_violations": 2, "passed": False},
        "inference": {"r1": 5, "r2": 3, "r3": 1},
        "inferred_total": 9,
        "cq": [{"status": "pass"}],
        "cq_summary": {"total": 20, "pass": 11, "partial": 7, "fail": 2},
    }

    class _FakeSess:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    with patch.object(netqa_router.netqa_service, "build_ontology_report", return_value=fake_report), \
         patch.object(netqa_router, "AsyncSessionLocal", lambda: _FakeSess()):
        out = await netqa_router.get_ontology_report()

    assert out["cq_total"] == 20
    assert out["cq_passed"] == 11
    assert out["cq_fail"] == 2
    assert out["violations_count"] == 2
    assert out["constraints"]["total_violations"] == 2
    assert out["reasoning"]["inferred_count"] == 9
    assert out["inferred_count"] == 9
    # canonical 未破坏
    assert out["validation"]["total_violations"] == 2
    assert out["inferred_total"] == 9

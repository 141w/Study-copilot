"""Wave-A2 覆盖：dual_role_service 教师端/学生端聚合分支（sqlite 直测）。"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest

from app.db.database import ExpNetqaQaLog, Quiz, QuizResult, User
from app.experimental.netqa.models import ExpNetqaConcept
from app.services import dual_role_service as drs


def _now():
    return datetime.now(UTC).replace(tzinfo=None)


async def _mk(db, username, role="student", class_name=None):
    u = User(id=str(uuid.uuid4()), username=username, email=username + "@e.com", password_hash="x", role=role, class_name=class_name)
    db.add(u)
    await db.commit()
    return u


@pytest.mark.asyncio
async def test_list_students_and_search(db_session):
    await _mk(db_session, "stu_a", class_name="23计科1班")
    await _mk(db_session, "stu_b", class_name="23计科2班")
    await _mk(db_session, "teacher_x", role="teacher")
    res = await drs.list_students(db_session, class_name="23计科1班")
    assert res["ok"] and all(i["class_name"] == "23计科1班" for i in res["items"])
    res2 = await drs.list_students(db_session, search="stu_")
    assert res2["count"] >= 2
    assert all(i["role"] == "student" for i in res2["items"])


@pytest.mark.asyncio
async def test_set_student_status_and_profile(db_session):
    s = await _mk(db_session, "stu_c", class_name="X")
    r = await drs.set_student_status(db_session, s.id, is_active=False, class_name="Y")
    assert r["ok"] and r["is_active"] is False and r["class_name"] == "Y"
    assert (await drs.set_student_status(db_session, "nope", is_active=True))["ok"] is False
    t = await _mk(db_session, "t_c", role="teacher")
    assert (await drs.set_student_status(db_session, t.id))["ok"] is False
    db_session.add(ExpNetqaConcept(id="NET_C1", name="C1", concept_type="CONCEPT", aliases=[], status="active"))
    db_session.add(ExpNetqaQaLog(id=str(uuid.uuid4()), user_id=s.id, query="q", mode="full", matched_concept_ids=["NET_C1"]))
    q = Quiz(id=str(uuid.uuid4()), question_type="choice", question="Q", options="[]", answer="A", concept_ids=["NET_C1"])
    db_session.add(q)
    await db_session.commit()
    db_session.add(QuizResult(id=str(uuid.uuid4()), quiz_id=q.id, user_id=s.id, user_answer="B", is_correct=False))
    await db_session.commit()
    prof = await drs.get_student_profile(db_session, s.id)
    assert prof["ok"] and prof["stats"]["quiz_total"] == 1 and prof["stats"]["quiz_wrong"] == 1
    assert prof["recent_question_concepts"]
    assert (await drs.get_student_profile(db_session, "nope"))["ok"] is False


@pytest.mark.asyncio
async def test_class_wrong_quiz_stats_assign(db_session):
    s = await _mk(db_session, "stu_d", class_name="23计科1班")
    t = await _mk(db_session, "t_d", role="teacher")
    q = Quiz(id=str(uuid.uuid4()), question_type="choice", question="Q?", options="[]", answer="A", concept_ids=["C"])
    db_session.add(q)
    await db_session.commit()
    db_session.add(QuizResult(id=str(uuid.uuid4()), quiz_id=q.id, user_id=s.id, user_answer="B", is_correct=False, submitted_at=_now()))
    await db_session.commit()
    ar = await drs.assign_quizzes(db_session, quiz_ids=[q.id, "missing-id"], assigned_class="23计科1班", teacher_id=t.id)
    assert q.id in ar["assigned"] and "missing-id" in ar["missing"]
    wr = await drs.class_wrong_questions(db_session, class_name="23计科1班")
    assert any(it["quiz_id"] == q.id for it in wr["items"])
    st = await drs.quiz_stats(db_session, class_name="23计科1班")
    assert st["total_quizzes"] >= 1
    assert any(it["submissions"] >= 1 for it in st["items"])
    empty = await drs.quiz_stats(db_session, class_name="无此班")
    assert empty["total_quizzes"] == 0

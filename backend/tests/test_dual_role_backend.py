"""双端（教师/学生）后端底座测试：角色鉴权、T-Box 扩展、Action 护栏、
问答日志、模型配置回退链与学情聚合。覆盖 18 号计划 Wave 1 + Wave 3 后端新增面。
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.db.database import (
    CourseSpace,
    ExpNetqaActionLog,
    ExpNetqaQaLog,
    ExpNetqaTboxExtension,
    Quiz,
    QuizResult,
    User,
)
from app.experimental.netqa import actions as netqa_actions
from app.experimental.netqa import qa_log, tbox_service
from app.experimental.netqa.models import ExpNetqaConcept, ExpNetqaRelation
from app.services import dual_role_service, llm_fallback


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


async def _mk_user(db, *, username: str, role: str = "student", class_name: str | None = None) -> User:
    u = User(
        id=str(uuid.uuid4()),
        username=username,
        email=f"{username}@example.com",
        password_hash="x",
        role=role,
        class_name=class_name,
    )
    db.add(u)
    await db.commit()
    return u


# ── 角色鉴权 ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_require_teacher_dependency_flags():
    from fastapi import HTTPException

    from app.api.auth import require_student, require_teacher

    teacher = User(id="t1", username="t", email="t@x.com", password_hash="x", role="teacher")
    student = User(id="s1", username="s", email="s@x.com", password_hash="x", role="student")

    assert await require_teacher(current_user=teacher) is teacher
    assert await require_student(current_user=student) is student
    with pytest.raises(HTTPException) as exc_info:
        await require_teacher(current_user=student)
    assert exc_info.value.status_code == 403
    with pytest.raises(HTTPException) as exc_info2:
        await require_student(current_user=teacher)
    assert exc_info2.value.status_code == 403


@pytest.mark.asyncio
async def test_register_and_login_carry_role(db_session):
    from app.services import auth_service

    u = await auth_service.register_user(
        db_session, "stu_role", "stu_role@example.com", "Passw0rd!123", class_name="23计科1班"
    )
    assert u.role == "student"
    assert u.class_name == "23计科1班"
    tokens = await auth_service.authenticate_user(db_session, "stu_role", "Passw0rd!123")
    assert tokens["role"] == "student"
    assert tokens["access_token"]


# ── T-Box 受控扩展 ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_tbox_propose_and_approve(db_session):
    ext = await tbox_service.propose_extension(
        db_session,
        kind="class",
        code_name="ProtocolHeader",
        display_name="协议首部",
        reason="第8版新增",
        parent_class="TeachingEntity",
    )
    assert ext.status == "pending"
    res = await tbox_service.review_extension(db_session, ext.id, action="approve", reviewer_id="t1")
    assert res["status"] == "approved"
    approved = await tbox_service.get_approved_extensions(db_session)
    assert any(c["code_name"] == "ProtocolHeader" for c in approved["classes"])


@pytest.mark.asyncio
async def test_tbox_rejects_core_name_and_bad_ncname(db_session):
    with pytest.raises(tbox_service.TboxValidationError):
        await tbox_service.propose_extension(
            db_session, kind="class", code_name="Concept", display_name="冲突核心类", reason=None
        )
    with pytest.raises(tbox_service.TboxValidationError):
        await tbox_service.propose_extension(
            db_session, kind="class", code_name="1bad name", display_name="坏名", reason=None
        )


@pytest.mark.asyncio
async def test_tbox_relation_axiom_conflict(db_session):
    with pytest.raises(tbox_service.TboxValidationError):
        await tbox_service.propose_extension(
            db_session,
            kind="relation",
            code_name="mutualRelation",
            display_name="互斥公理",
            reason=None,
            domain_class="Concept",
            range_class="Concept",
            axioms=["SymmetricProperty", "AsymmetricProperty"],
        )


# ── Action 护栏 ─────────────────────────────────────────────────────────────


async def _mk_concept(db, cid: str, ctype: str = "CONCEPT") -> ExpNetqaConcept:
    c = ExpNetqaConcept(id=cid, name=cid, concept_type=ctype, aliases=[], status="active")
    db.add(c)
    await db.commit()
    return c


async def _mk_relation(db, sid: str, tid: str, rtype: str, strength: str = "strong") -> ExpNetqaRelation:
    r = ExpNetqaRelation(
        id=f"{sid}->{tid}:{rtype}",
        source_id=sid,
        target_id=tid,
        relation_type=rtype,
        strength=strength,
        status="pending",
        confidence=0.9,
    )
    db.add(r)
    await db.commit()
    return r


@pytest.mark.asyncio
async def test_action_c1_guard_blocks_non_state_target(db_session):
    teacher = await _mk_user(db_session, username="t_c1", role="teacher")
    await _mk_concept(db_session, "NET_CON_A", "CONCEPT")
    rel = await _mk_relation(db_session, "NET_CON_A", "NET_CON_B", "SolvesProblem")
    await _mk_concept(db_session, "NET_CON_B", "CONCEPT")  # 非 STATE
    with pytest.raises(netqa_actions.ActionError):
        await netqa_actions.review_relation_action(
            db_session, actor=teacher, relation_id=rel.id, action="approve"
        )
    # 审计留痕：validation_passed=False
    logs = (await db_session.execute(select(ExpNetqaActionLog))).scalars().all()
    assert any(l.validation_passed is False for l in logs)


@pytest.mark.asyncio
async def test_action_c2_cycle_guard(db_session):
    teacher = await _mk_user(db_session, username="t_c2", role="teacher")
    await _mk_concept(db_session, "C_A", "CONCEPT")
    await _mk_concept(db_session, "C_B", "CONCEPT")
    # 现有 active 强先修 A->B
    r1 = await _mk_relation(db_session, "C_A", "C_B", "PrerequisiteOf", "strong")
    r1.status = "active"
    await db_session.commit()
    # 拟批准 B->A 将成环
    r2 = await _mk_relation(db_session, "C_B", "C_A", "PrerequisiteOf", "strong")
    with pytest.raises(netqa_actions.ActionError):
        await netqa_actions.review_relation_action(
            db_session, actor=teacher, relation_id=r2.id, action="approve"
        )


@pytest.mark.asyncio
async def test_action_approve_ok_and_audited(db_session):
    teacher = await _mk_user(db_session, username="t_ok", role="teacher")
    await _mk_concept(db_session, "K_A", "CONCEPT")
    await _mk_concept(db_session, "K_B", "CONCEPT")
    rel = await _mk_relation(db_session, "K_A", "K_B", "PrerequisiteOf", "weak")
    res = await netqa_actions.review_relation_action(
        db_session, actor=teacher, relation_id=rel.id, action="approve"
    )
    assert res["new_status"] == "active"
    logs = (await db_session.execute(select(ExpNetqaActionLog))).scalars().all()
    assert any(l.validation_passed for l in logs)


# ── 问答日志 ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_qa_log_records_concepts(db_session):
    stu = await _mk_user(db_session, username="s_qa", role="student", class_name="23计科1班")
    row = await qa_log.record_qa(
        db_session,
        user=stu,
        query="TCP 三次握手",
        mode="full",
        llm_only=False,
        retrieval_res={
            "query_concepts": ["NET_ALG_TCP"],
            "graph_concepts": ["NET_CON_Transport"],
            "scaffold_concepts": ["NET_CON_IP"],
            "has_contrast": True,
        },
        latency_ms=123,
    )
    assert row.id
    assert "NET_ALG_TCP" in row.matched_concept_ids
    assert row.has_contrast is True
    assert row.class_name == "23计科1班"


# ── 模型配置回退链 ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_llm_fallback_user_config_wins(db_session, monkeypatch):
    from app.services import config_service

    stu = await _mk_user(db_session, username="s_fb", role="student")

    async def fake_own(db, user):
        return {"api_key": "sk-own", "base_url": "b", "model_name": "m", "temperature": 0.3}

    monkeypatch.setattr(llm_fallback, "get_llm_config_with_secret", fake_own)
    cfg = await llm_fallback.resolve_netqa_llm_config(db_session, stu, None)
    assert cfg["source"] == "user"
    assert cfg["api_key"] == "sk-own"
    _ = config_service


@pytest.mark.asyncio
async def test_llm_fallback_teacher_then_none(db_session, monkeypatch):
    teacher = await _mk_user(db_session, username="t_fb", role="teacher")
    stu = await _mk_user(db_session, username="s_fb2", role="student")
    course = CourseSpace(id=str(uuid.uuid4()), user_id=teacher.id, name="网络课",
                         ontology_engine="netqa_v2_ed8", is_public_course=True)
    db_session.add(course)
    await db_session.commit()

    async def fake_cfg(db, user):
        if user.id == teacher.id:
            return {"api_key": "sk-teacher", "base_url": "b", "model_name": "tm", "temperature": 0.3}
        return {"api_key": None, "base_url": None, "model_name": None, "temperature": 0.7}

    monkeypatch.setattr(llm_fallback, "get_llm_config_with_secret", fake_cfg)
    monkeypatch.setattr(llm_fallback.settings, "openai_api_key", "", raising=False)
    cfg = await llm_fallback.resolve_netqa_llm_config(db_session, stu, course.id)
    assert cfg["source"] == "teacher"
    assert cfg["api_key"] == "sk-teacher"


# ── 学情聚合 ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_question_concepts_analytics(db_session):
    stu = await _mk_user(db_session, username="s_an", role="student", class_name="23计科1班")
    await _mk_concept(db_session, "NET_ALG_TCP", "ALGORITHM")
    await db_session.execute(
        ExpNetqaConcept.__table__.update().where(ExpNetqaConcept.id == "NET_ALG_TCP").values(
            section_path="第5章 运输层/5.1 TCP"
        )
    )
    await db_session.commit()
    for _ in range(3):
        db_session.add(
            ExpNetqaQaLog(
                id=str(uuid.uuid4()), user_id=stu.id, class_name="23计科1班",
                query="TCP", mode="full", matched_concept_ids=["NET_ALG_TCP"],
            )
        )
    await db_session.commit()
    res = await dual_role_service.question_concepts_analytics(db_session, class_name="23计科1班")
    assert res["total_questions"] == 3
    assert res["by_concept"][0]["concept_id"] == "NET_ALG_TCP"
    assert res["by_chapter"][0]["chapter"].startswith("第5章")


@pytest.mark.asyncio
async def test_weak_alerts_and_assign_and_assignments(db_session):
    teacher = await _mk_user(db_session, username="t_q", role="teacher")
    stu = await _mk_user(db_session, username="s_q", role="student", class_name="23计科1班")
    quiz = Quiz(
        id=str(uuid.uuid4()), question_type="choice", question="Q?", options="[]",
        answer="A", concept_ids=["NET_ALG_TCP"],
    )
    db_session.add(quiz)
    await db_session.commit()
    db_session.add(QuizResult(id=str(uuid.uuid4()), quiz_id=quiz.id, user_id=stu.id,
                              user_answer="B", is_correct=False))
    await db_session.commit()

    # 发布给班级
    ar = await dual_role_service.assign_quizzes(
        db_session, quiz_ids=[quiz.id], assigned_class="23计科1班", teacher_id=teacher.id
    )
    assert quiz.id in ar["assigned"]

    # 学生待办
    asg = await dual_role_service.list_assignments(db_session, stu)
    assert asg["class_name"] == "23计科1班"
    assert asg["items"][0]["quiz_id"] == quiz.id

    # 薄弱点预警（含 quiz 错误率维度）
    wa = await dual_role_service.weak_alerts(db_session, class_name="23计科1班")
    assert any(i["concept_id"] == "NET_ALG_TCP" and i["wrong_count"] >= 1 for i in wa["items"])


@pytest.mark.asyncio
async def test_student_qa_archive(db_session):
    stu = await _mk_user(db_session, username="s_arch", role="student")
    await _mk_concept(db_session, "NET_CON_X", "CONCEPT")
    db_session.add(
        ExpNetqaQaLog(
            id=str(uuid.uuid4()), user_id=stu.id, query="X 是什么", mode="full",
            matched_concept_ids=["NET_CON_X"],
        )
    )
    await db_session.commit()
    res = await dual_role_service.student_qa_archive(db_session, stu)
    assert res["total"] == 1
    assert res["by_chapter"]

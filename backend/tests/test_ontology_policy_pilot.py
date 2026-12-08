"""Wave 2 Step 3.2：A1 对象策略、真实鉴权路径与发布回归。"""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import CourseSpace, OntologyConcept, OntologyRelation, User
from app.db.database import ExpNetqaActionLog
from app.experimental.netqa import actions as netqa_actions
from app.experimental.netqa.models import ExpNetqaRelation
from app.ontology.policy import PolicyEngine
from app.services.auth_service import create_access_token


async def _user(db: AsyncSession, name: str, role: str) -> User:
    user = User(
        id=str(uuid.uuid4()),
        username=f"{name}_{uuid.uuid4().hex[:8]}",
        email=f"{uuid.uuid4().hex}@policy.test",
        password_hash="x",
        role=role,
    )
    db.add(user)
    await db.commit()
    return user


async def _course(db: AsyncSession, owner: User, *, public: bool = False) -> CourseSpace:
    course = CourseSpace(
        id=str(uuid.uuid4()),
        user_id=owner.id,
        name="policy-course",
        is_public_course=public,
    )
    db.add(course)
    await db.commit()
    return course


def _auth(user: User) -> dict[str, str]:
    token = create_access_token({"sub": user.id, "username": user.username})
    return {"Authorization": f"Bearer {token}"}


def _product_relation(course: CourseSpace, owner: User, relation_type: str = "PartOf") -> OntologyRelation:
    return OntologyRelation(
        course_space_id=course.id,
        source_id="A",
        target_id="B",
        relation_type=relation_type,
        strength="weak",
        status="pending",
        user_id=owner.id,
        build_id="policy-build",
        confidence=0.9,
    )


def _netqa_relation() -> ExpNetqaRelation:
    return ExpNetqaRelation(
        id=f"policy-{uuid.uuid4().hex}",
        source_id="A",
        target_id="B",
        relation_type="PartOf",
        strength="weak",
        status="pending",
        confidence=0.9,
    )


def _review_body(relation_type: str = "PartOf", *, source_id: str = "A") -> dict[str, str]:
    return {
        "source_id": source_id,
        "target_id": "B",
        "relation_type": relation_type,
        "action": "reject",
    }


@pytest.mark.asyncio
async def test_three_entrypoints_share_policy_and_audit_student_denials(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "ontology_object_policy_enabled", True)
    owner = await _user(db_session, "owner", "student")
    student = await _user(db_session, "student", "student")
    course = await _course(db_session, owner)
    product_relation = _product_relation(course, owner)
    netqa_relation = _netqa_relation()
    db_session.add_all([product_relation, netqa_relation])
    await db_session.commit()
    headers = _auth(student)

    product = await client.patch(
        f"/api/courses/{course.id}/ontology/relations/review",
        json=_review_body(),
        headers=headers,
    )
    experimental = await client.patch(
        f"/api/experimental/netqa/relations/{netqa_relation.id}/review",
        json={"action": "reject"},
        headers=headers,
    )
    teacher = await client.patch(
        f"/api/teacher/relations/{netqa_relation.id}/review",
        json={"action": "reject"},
        headers=headers,
    )
    product_missing = await client.patch(
        f"/api/courses/{course.id}/ontology/relations/review",
        json=_review_body(source_id="MISSING"),
        headers=headers,
    )
    experimental_missing = await client.patch(
        "/api/experimental/netqa/relations/missing/review",
        json={"action": "reject"},
        headers=headers,
    )
    teacher_missing = await client.patch(
        "/api/teacher/relations/missing/review",
        json={"action": "reject"},
        headers=headers,
    )

    assert [
        product.status_code,
        experimental.status_code,
        teacher.status_code,
        product_missing.status_code,
        experimental_missing.status_code,
        teacher_missing.status_code,
    ] == [403] * 6
    assert product_relation.status == netqa_relation.status == "pending"
    logs = (
        await db_session.execute(
            select(ExpNetqaActionLog).where(
                ExpNetqaActionLog.action_type == "ReviewRelationAction"
            )
        )
    ).scalars().all()
    assert len(logs) == 6
    assert all(log.validation_passed is False for log in logs)
    assert {log.payload["policy_id"] for log in logs} == {
        "A1.private_course.owner_or_teacher",
        "A1.netqa_exp.teacher",
    }


@pytest.mark.asyncio
async def test_private_course_owner_and_teacher_are_allowed(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "ontology_object_policy_enabled", True)
    owner = await _user(db_session, "owner", "student")
    teacher = await _user(db_session, "teacher", "teacher")
    course = await _course(db_session, owner)
    relation = _product_relation(course, owner)
    db_session.add(relation)
    await db_session.commit()

    owned = await client.patch(
        f"/api/courses/{course.id}/ontology/relations/review",
        json=_review_body(),
        headers=_auth(owner),
    )
    assert owned.status_code == 200
    assert owned.json()["new_status"] == "rejected"
    assert relation.reviewed_by == owner.id

    taught = await client.patch(
        f"/api/courses/{course.id}/ontology/relations/review",
        json={**_review_body(), "action": "defer"},
        headers=_auth(teacher),
    )
    assert taught.status_code == 200
    assert taught.json()["new_status"] == "pending"
    assert relation.reviewed_by == teacher.id


@pytest.mark.asyncio
async def test_public_course_requires_teacher_even_for_owner(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "ontology_object_policy_enabled", True)
    owner = await _user(db_session, "owner", "student")
    teacher = await _user(db_session, "teacher", "teacher")
    course = await _course(db_session, owner, public=True)
    relation = _product_relation(course, owner)
    db_session.add(relation)
    await db_session.commit()

    denied = await client.patch(
        f"/api/courses/{course.id}/ontology/relations/review",
        json=_review_body(),
        headers=_auth(owner),
    )
    assert denied.status_code == 403
    assert relation.status == "pending"

    allowed = await client.patch(
        f"/api/courses/{course.id}/ontology/relations/review",
        json=_review_body(),
        headers=_auth(teacher),
    )
    assert allowed.status_code == 200
    assert relation.status == "rejected"


@pytest.mark.asyncio
async def test_netqa_teacher_allowed_through_experimental_and_teacher_routes(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "ontology_object_policy_enabled", True)
    teacher = await _user(db_session, "teacher", "teacher")
    relation = _netqa_relation()
    db_session.add(relation)
    await db_session.commit()
    headers = _auth(teacher)

    experimental = await client.patch(
        f"/api/experimental/netqa/relations/{relation.id}/review",
        json={"action": "defer"},
        headers=headers,
    )
    teacher_route = await client.patch(
        f"/api/teacher/relations/{relation.id}/review",
        json={"action": "reject"},
        headers=headers,
    )

    assert experimental.status_code == teacher_route.status_code == 200
    assert relation.status == "rejected"
    assert relation.reviewed_by == teacher.id


@pytest.mark.asyncio
async def test_policy_flag_off_keeps_experimental_legacy_path(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "ontology_object_policy_enabled", False)
    teacher = await _user(db_session, "teacher", "teacher")
    relation = _netqa_relation()
    db_session.add(relation)
    await db_session.commit()
    action_mock = AsyncMock(side_effect=AssertionError("policy action should not run"))

    with patch("app.experimental.netqa.router.netqa_actions.review_relation_action", new=action_mock):
        response = await client.patch(
            f"/api/experimental/netqa/relations/{relation.id}/review",
            json={"action": "reject"},
            headers=_auth(teacher),
        )

    assert response.status_code == 200
    action_mock.assert_not_awaited()
    assert relation.status == "rejected"


@pytest.mark.asyncio
async def test_flag_off_students_stop_at_teacher_guard_without_policy_audit(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "ontology_object_policy_enabled", False)
    student = await _user(db_session, "student", "student")
    relation = _netqa_relation()
    db_session.add(relation)
    await db_session.commit()
    headers = _auth(student)

    experimental = await client.patch(
        f"/api/experimental/netqa/relations/{relation.id}/review",
        json={"action": "reject"},
        headers=headers,
    )
    teacher = await client.patch(
        f"/api/teacher/relations/{relation.id}/review",
        json={"action": "reject"},
        headers=headers,
    )
    teacher_students = await client.get("/api/teacher/students", headers=headers)

    assert experimental.status_code == teacher.status_code == teacher_students.status_code == 403
    logs = (
        await db_session.execute(
            select(ExpNetqaActionLog).where(
                ExpNetqaActionLog.action_type == "ReviewRelationAction"
            )
        )
    ).scalars().all()
    assert logs == []


@pytest.mark.asyncio
async def test_product_review_is_scoped_to_course_composite_key(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "ontology_object_policy_enabled", True)
    owner = await _user(db_session, "owner", "student")
    first = await _course(db_session, owner)
    second = await _course(db_session, owner)
    db_session.add(_product_relation(first, owner))
    await db_session.commit()

    response = await client.patch(
        f"/api/courses/{second.id}/ontology/relations/review",
        json=_review_body(),
        headers=_auth(owner),
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_product_approve_runs_c1_guard(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "ontology_object_policy_enabled", True)
    owner = await _user(db_session, "owner", "student")
    course = await _course(db_session, owner)
    relation = _product_relation(course, owner, "SolvesProblem")
    concept = OntologyConcept(
        course_space_id=course.id,
        lexicon_id="B",
        user_id=owner.id,
        build_id="policy-build",
        name="B",
        concept_type="CONCEPT",
    )
    db_session.add_all([relation, concept])
    await db_session.commit()

    response = await client.patch(
        f"/api/courses/{course.id}/ontology/relations/review",
        json={**_review_body("SolvesProblem"), "action": "approve"},
        headers=_auth(owner),
    )

    assert response.status_code == 422
    assert relation.status == "pending"
    log = (
        await db_session.execute(
            select(ExpNetqaActionLog)
            .where(ExpNetqaActionLog.action_type == "ReviewRelationAction")
            .order_by(ExpNetqaActionLog.created_at.desc())
        )
    ).scalar_one()
    assert log.validation_passed is False
    assert "C1" in (log.error_msg or "")


def test_policy_engine_requires_known_action_and_domain() -> None:
    teacher = User(id="teacher", role="teacher")

    assert PolicyEngine.require(teacher, "OtherAction", {"domain": "netqa_exp"}).allowed is False
    assert PolicyEngine.require(teacher, "ReviewRelationAction", {"domain": "unknown"}).allowed is False


@pytest.mark.asyncio
async def test_disabled_policy_does_not_change_direct_action_behavior(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "ontology_object_policy_enabled", False)
    student = await _user(db_session, "student", "student")
    relation = _netqa_relation()
    db_session.add(relation)
    await db_session.commit()

    with patch.object(PolicyEngine, "require", side_effect=AssertionError("policy should be skipped")):
        result = await netqa_actions.review_relation_action(
            db_session, actor=student, relation_id=relation.id, action="reject"
        )

    assert result["ok"] is True


@pytest.mark.asyncio
async def test_publish_without_neo4j_does_not_advance_pg_revision(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "ontology_neo4j_outbox_enabled", True)
    monkeypatch.delenv("NEO4J_URI", raising=False)
    monkeypatch.delenv("NEO4J_PASSWORD", raising=False)
    teacher = await _user(db_session, "teacher", "teacher")
    report = {
        "concepts": 1,
        "relations": 0,
        "validation": {"rules": [], "total_violations": 0, "passed": True},
        "inference": {"r1": 1},
        "inferred_total": 1,
        "cq_summary": {"fail": 0},
    }
    sync_mock = AsyncMock(return_value={"status": "ok"})
    revision_mock = AsyncMock()

    with (
        patch("app.experimental.netqa.service.build_ontology_report", return_value=report),
        patch("app.experimental.netqa.service.export_ontology_files", return_value={"ok": True}),
        patch("app.experimental.netqa.service.sync_ontology_to_neo4j", new=sync_mock),
        patch("app.ontology.outbox.record_pg_revision", new=revision_mock),
    ):
        result = await netqa_actions.publish_ontology_action(db_session, actor=teacher)

    assert result["ok"] is True
    assert result["neo4j"]["reason"] == "neo4j_not_configured"
    sync_mock.assert_not_awaited()
    revision_mock.assert_not_awaited()

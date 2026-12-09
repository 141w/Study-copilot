"""Metric registry, catalog, and consumer contract tests."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.course_ontology import OverviewResponse
from app.db import (
    CourseSpace,
    Document,
    OntologyBuild,
    Quiz,
    QuizResult,
    User,
)
from app.db.database import ExpNetqaQaLog
from app.ontology.metrics_registry import (
    METRIC_SPECS,
    build_metric_result,
    get_metric_spec,
    list_metric_specs,
    metric_catalog,
)
from app.services import analysis_service, course_ontology_service, dual_role_service
from app.services.auth_service import create_access_token


def _user(name: str, *, role: str = "student", class_name: str | None = None) -> User:
    return User(
        id=str(uuid.uuid4()),
        username=name,
        email=f"{name}@example.com",
        password_hash="x" * 60,
        role=role,
        class_name=class_name,
    )


def _auth_headers(user: User) -> dict[str, str]:
    token = create_access_token({"sub": user.id, "username": user.username})
    return {"Authorization": f"Bearer {token}"}


def test_registry_contains_six_versioned_metric_specs() -> None:
    assert list(METRIC_SPECS) == [
        "student_doc_weakness",
        "class_concept_weak_alert",
        "course_ontology_coverage",
        "ontology_cq_pass_rate",
        "rag_scaffold_hit_rate",
        "rag_scaffold_gain_hit_at_k",
    ]
    assert get_metric_spec("student_doc_weakness").grain == ("user_id", "document_id")
    assert get_metric_spec("class_concept_weak_alert").fanout_policy == "proportional_weight"
    assert get_metric_spec("course_ontology_coverage").fanout_policy == "dedup_by_asset"
    assert all(spec.visibility_scope for spec in list_metric_specs())
    assert len(json.loads(json.dumps(metric_catalog()))) == 6


def test_metric_result_freshness_and_json_contract() -> None:
    spec = get_metric_spec("student_doc_weakness")
    now = datetime(2026, 12, 8, tzinfo=UTC)

    fresh = build_metric_result(
        spec,
        grain=("user", "doc"),
        value=0.75,
        data_as_of=now,
        computed_at=now + timedelta(seconds=10),
        visibility_scope="private_user:user",
    )
    stale = build_metric_result(
        spec,
        grain=("user", "doc"),
        value=0.5,
        data_as_of=now,
        computed_at=now + timedelta(seconds=spec.freshness_sla_sec + 1),
        visibility_scope="private_user:user",
    )

    assert fresh.freshness_ok is True
    assert stale.freshness_ok is False
    payload = json.loads(json.dumps(fresh.as_dict()))
    assert payload["grain"] == ["user", "doc"]
    assert payload["visibility_scope"] == "private_user:user"
    assert payload["computed_at"].endswith("+00:00")


@pytest.mark.asyncio
async def test_metrics_catalog_endpoint(client: AsyncClient, db_session: AsyncSession) -> None:
    user = _user("catalog-user")
    db_session.add(user)
    await db_session.commit()

    response = await client.get("/api/metrics/catalog", headers=_auth_headers(user))

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 6
    assert [item["code"] for item in payload["items"]] == list(METRIC_SPECS)


@pytest.mark.asyncio
async def test_weak_alerts_use_proportional_weight_and_distinct_quiz_count(
    db_session: AsyncSession,
) -> None:
    teacher = _user("metric-teacher", role="teacher")
    student = _user("metric-student", class_name="23计科1班")
    db_session.add_all([teacher, student])
    await db_session.commit()

    multi = Quiz(
        id=str(uuid.uuid4()),
        question_type="choice",
        question="multi",
        options="[]",
        answer="A",
        concept_ids=["A", "A", "B"],
        assigned_class="23计科1班",
    )
    single = Quiz(
        id=str(uuid.uuid4()),
        question_type="choice",
        question="single",
        options="[]",
        answer="A",
        concept_ids=["A"],
        assigned_class="23计科1班",
    )
    db_session.add_all([multi, single])
    await db_session.commit()
    db_session.add_all(
        [
            QuizResult(
                id=str(uuid.uuid4()),
                quiz_id=multi.id,
                user_id=student.id,
                user_answer="B",
                is_correct=False,
            ),
            QuizResult(
                id=str(uuid.uuid4()),
                quiz_id=single.id,
                user_id=student.id,
                user_answer="A",
                is_correct=True,
            ),
        ]
    )
    await db_session.commit()

    result = await dual_role_service.weak_alerts(db_session, class_name="23计科1班")
    items = {item["concept_id"]: item for item in result["items"]}

    assert items["A"]["quiz_distinct_count"] == 2
    assert items["A"]["total_count"] == 2
    assert items["A"]["wrong_count"] == 1
    assert items["A"]["error_rate"] == 33.3
    assert items["B"]["quiz_distinct_count"] == 1
    assert items["B"]["error_rate"] == 100.0
    assert items["A"]["metric"]["code"] == "class_concept_weak_alert"
    assert items["A"]["metric"]["visibility_scope"] == "class:23计科1班"


@pytest.mark.asyncio
async def test_analysis_weak_area_contains_registered_metric_result(
    db_session: AsyncSession,
) -> None:
    user = _user("analysis-metric-user")
    document = Document(
        id=str(uuid.uuid4()),
        user_id=user.id,
        filename="metric.pdf",
        file_path="/tmp/metric.pdf",
        status="ready",
    )
    db_session.add_all([user, document])
    await db_session.commit()
    quiz = Quiz(
        id=str(uuid.uuid4()),
        document_id=document.id,
        question_type="choice",
        question="Q",
        options="[]",
        answer="A",
    )
    db_session.add(quiz)
    await db_session.commit()
    submitted_at = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=2)
    db_session.add(
        QuizResult(
            id=str(uuid.uuid4()),
            quiz_id=quiz.id,
            user_id=user.id,
            user_answer="B",
            is_correct=False,
            submitted_at=submitted_at,
        )
    )
    await db_session.commit()

    result = await analysis_service.analyze_wrong_questions(db_session, user)

    metric = result["weak_areas"][0]["metric"]
    assert metric["code"] == "student_doc_weakness"
    assert metric["value"] == 0.0
    assert metric["visibility_scope"] == f"private_user:{user.id}"
    assert metric["data_as_of"] == submitted_at.replace(tzinfo=UTC).isoformat()


@pytest.mark.asyncio
async def test_graph_overview_contains_coverage_and_cq_metric_results(
    db_session: AsyncSession,
) -> None:
    teacher = _user("graph-metric-teacher", role="teacher")
    course = CourseSpace(
        id=str(uuid.uuid4()),
        user_id=teacher.id,
        name="metric-course",
        ontology_engine="standard",
        is_public_course=False,
    )
    db_session.add_all([teacher, course])
    await db_session.commit()
    build = OntologyBuild(
        id=str(uuid.uuid4()),
        course_space_id=course.id,
        user_id=teacher.id,
        status="succeeded",
        doc_set_hash="hash",
        coverage=0.5,
        cq_passed=1,
        cq_total=2,
        finished_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(build)
    await db_session.commit()

    result = await course_ontology_service.graph_overview(db_session, teacher, course)

    assert "metric_results" in OverviewResponse(**result).model_dump()
    metrics = {item["code"]: item for item in result["metric_results"]}
    assert metrics["course_ontology_coverage"]["value"] == 0.5
    assert metrics["ontology_cq_pass_rate"]["value"] == 0.5
    assert all(
        item["visibility_scope"] == f"private_user:{teacher.id}" for item in metrics.values()
    )


@pytest.mark.asyncio
async def test_weak_alerts_keep_answer_count_when_many_students_share_one_quiz(
    db_session: AsyncSession,
) -> None:
    teacher = _user("shared-quiz-teacher", role="teacher")
    students = [_user(f"shared-student-{index}", class_name="23计科1班") for index in range(20)]
    db_session.add_all([teacher, *students])
    await db_session.commit()
    quiz = Quiz(
        id=str(uuid.uuid4()),
        question_type="choice",
        question="shared",
        options="[]",
        answer="A",
        concept_ids=["A"],
        assigned_class="23计科1班",
    )
    db_session.add(quiz)
    await db_session.commit()
    db_session.add_all(
        [
            QuizResult(
                id=str(uuid.uuid4()),
                quiz_id=quiz.id,
                user_id=student.id,
                user_answer="B" if index == 0 else "A",
                is_correct=index != 0,
            )
            for index, student in enumerate(students)
        ]
    )
    await db_session.commit()

    result = await dual_role_service.weak_alerts(db_session, class_name="23计科1班")
    item = result["items"][0]

    assert item["total_count"] == 20
    assert item["wrong_count"] == 1
    assert item["quiz_distinct_count"] == 1
    assert item["error_rate"] == 5.0


@pytest.mark.asyncio
async def test_weak_alerts_data_as_of_uses_latest_source_timestamp(
    db_session: AsyncSession,
) -> None:
    teacher = _user("freshness-teacher", role="teacher")
    student = _user("freshness-student", class_name="23计科1班")
    db_session.add_all([teacher, student])
    await db_session.commit()
    quiz = Quiz(
        id=str(uuid.uuid4()),
        question_type="choice",
        question="freshness",
        options="[]",
        answer="A",
        concept_ids=["A"],
        assigned_class="23计科1班",
    )
    db_session.add(quiz)
    await db_session.commit()
    submitted_at = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=2)
    asked_at = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=1)
    db_session.add_all(
        [
            QuizResult(
                id=str(uuid.uuid4()),
                quiz_id=quiz.id,
                user_id=student.id,
                user_answer="A",
                is_correct=True,
                submitted_at=submitted_at,
            ),
            ExpNetqaQaLog(
                id=str(uuid.uuid4()),
                user_id=student.id,
                class_name="23计科1班",
                query="A",
                matched_concept_ids=["A"],
                created_at=asked_at,
            ),
        ]
    )
    await db_session.commit()

    result = await dual_role_service.weak_alerts(db_session, class_name="23计科1班")

    assert result["items"][0]["metric"]["data_as_of"] == asked_at.replace(tzinfo=UTC).isoformat()

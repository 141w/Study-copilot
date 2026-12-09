"""Wave 3 thin IR, impact analysis and cross-engine cycle guard tests."""

from __future__ import annotations

import pytest
from sqlalchemy import Column, Integer, MetaData, String, Table, create_engine, select

from app.ontology.ir.ast import And, Eq, Gt, HasRelation, In, Lt, Not, Or, StatusIs
from app.ontology.ir.evaluator import evaluate, failure_paths, to_sql
from app.ontology.ir.impact import (
    CascadeDepthError,
    DependencyGraph,
    EngineCycleError,
    EngineCycleGuard,
    analyze_impact,
    assert_cascade_depth,
)


def test_ast_python_evaluator_covers_all_predicate_families() -> None:
    record = {"id": "A", "status": "active", "score": 8, "kind": "concept", "is_parent": False}
    relations = [
        {"source_id": "A", "target_id": "B", "relation_type": "ContrastsWith"},
    ]
    expr = And(
        StatusIs("active"),
        Not(Eq("is_parent", True)),
        In("kind", ("concept", "algorithm")),
        Gt("score", 5),
        Lt("score", 10),
        Or(Eq("kind", "other"), HasRelation("ContrastsWith", symmetric=True)),
    )
    assert evaluate(expr, record, relations) is True
    assert evaluate(expr, {**record, "status": "pending"}, relations) is False
    assert failure_paths(expr, {**record, "status": "pending"}, relations) == [
        "status != 'active'"
    ]
    assert evaluate(HasRelation("ContrastsWith"), {}, relations) is False
    assert evaluate(Not(Eq("status", "active")), {"status": None}) is False
    assert evaluate(In("kind", ("concept", None)), {"kind": None}) is False
    assert evaluate(And(), {}) is True
    assert evaluate(Or(), {}) is False
    assert "true" in str(to_sql(And(), {}).compile(compile_kwargs={"literal_binds": True})).lower()
    assert "false" in str(to_sql(Or(), {}).compile(compile_kwargs={"literal_binds": True})).lower()


def test_ast_sqlalchemy_translation_matches_python_on_sqlite() -> None:
    engine = create_engine("sqlite://")
    metadata = MetaData()
    items = Table(
        "items",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("status", String),
        Column("score", Integer),
        Column("kind", String),
        Column("is_parent", String),
    )
    metadata.create_all(engine)
    rows = [
        {"id": 1, "status": "active", "score": 8, "kind": "concept", "is_parent": "0"},
        {"id": 2, "status": "pending", "score": 8, "kind": "concept", "is_parent": "0"},
        {"id": 3, "status": "active", "score": 2, "kind": "algorithm", "is_parent": "0"},
        {"id": 4, "status": "active", "score": 9, "kind": "concept", "is_parent": "1"},
    ]
    with engine.begin() as conn:
        conn.execute(items.insert(), rows)
    expr = And(
        StatusIs("active"),
        Eq("is_parent", "0"),
        In("kind", ("concept", "algorithm")),
        Gt("score", 5),
        Lt("score", 10),
    )
    columns = {name: items.c[name] for name in ("status", "is_parent", "kind", "score")}
    with engine.connect() as conn:
        sql_ids = set(conn.execute(select(items.c.id).where(to_sql(expr, columns))).scalars())
    python_ids = {
        row["id"]
        for row in rows
        if evaluate(expr, row)
    }
    assert sql_ids == python_ids == {1}
    engine.dispose()


def test_ir_null_negation_matches_sql_where_on_sqlite() -> None:
    engine = create_engine("sqlite://")
    metadata = MetaData()
    items = Table(
        "nullable_items",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("status", String),
    )
    metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(items.insert(), [{"id": 1, "status": "active"}, {"id": 2, "status": None}])
    expr = Not(Eq("status", "active"))
    with engine.connect() as conn:
        sql_ids = set(
            conn.execute(select(items.c.id).where(to_sql(expr, {"status": items.c.status}))).scalars()
        )
    python_ids = {
        row["id"]
        for row in [{"id": 1, "status": "active"}, {"id": 2, "status": None}]
        if evaluate(expr, row)
    }
    assert sql_ids == python_ids == set()
    engine.dispose()


def test_dependency_graph_rejects_cycle_and_lists_dependents() -> None:
    graph = DependencyGraph()
    graph.add_node("ActionType", "Review")
    graph.add_node("OntologyMutation", "Publish")
    graph.add_node("AutoRebuild", "Graph")
    graph.add_node("MetricSpec", "Coverage")
    graph.add_edge("ActionType:Review", "OntologyMutation:Publish")
    graph.add_edge("OntologyMutation:Publish", "AutoRebuild:Graph")
    graph.add_edge("AutoRebuild:Graph", "MetricSpec:Coverage")
    graph.add_edge("MetricSpec:Coverage", "ActionType:Review")
    assert graph.has_cycle() is True
    guard = EngineCycleGuard()
    guard.graph.add_node("ActionType", "Review")
    guard.graph.add_node("OntologyMutation", "Publish")
    guard.register_edge("ActionType:Review", "OntologyMutation:Publish")
    with pytest.raises(EngineCycleError):
        guard.register_edge("OntologyMutation:Publish", "ActionType:Review")


def test_cascade_depth_limit_is_two() -> None:
    assert assert_cascade_depth("root", 0) is None
    assert assert_cascade_depth("root", 2) is None
    with pytest.raises(CascadeDepthError):
        assert_cascade_depth("root", 3)


@pytest.mark.asyncio
async def test_impact_counts_active_edges_and_lists_dependents(db_session) -> None:
    from app.experimental.netqa.models import ExpNetqaConcept, ExpNetqaRelation

    db_session.add_all(
        [
            ExpNetqaConcept(id="A", name="A", concept_type="Concept", status="active"),
            ExpNetqaConcept(id="B", name="B", concept_type="Concept", status="active"),
            ExpNetqaConcept(id="C", name="C", concept_type="Concept", status="active"),
            ExpNetqaRelation(
                id="active", source_id="A", target_id="B", relation_type="ContrastsWith",
                strength="weak", status="active", confidence=0.9,
            ),
            ExpNetqaRelation(
                id="pending", source_id="B", target_id="C", relation_type="ContrastsWith",
                strength="weak", status="pending", confidence=0.9,
            ),
        ]
    )
    await db_session.commit()
    result = await analyze_impact(db_session, kind="relation", code_name="ContrastsWith")
    assert result["active_edge_count"] == 1
    assert "R1" in result["inference_rules"]
    assert result["metrics"] and result["actions"]
    assert "contrast" in result["retrieval_modes"]
    assert result["graph_acyclic"] is True


@pytest.mark.asyncio
async def test_impact_custom_extension_uses_hierarchy(db_session) -> None:
    relation = await analyze_impact(
        db_session,
        kind="relation",
        code_name="CustomRel",
        domain_class="Concept",
        range_class="Algorithm",
        axioms=["SymmetricProperty"],
    )
    assert relation["metrics"]
    assert "CurateConceptAction" in relation["actions"]
    assert "R1" in relation["inference_rules"]
    assert relation["graph_acyclic"] is True

    extension = await analyze_impact(
        db_session,
        kind="class",
        code_name="CustomClass",
        parent_class="Algorithm",
    )
    assert extension["metrics"]
    assert "CurateConceptAction" in extension["actions"]


@pytest.mark.asyncio
async def test_impact_class_names_are_case_sensitive(db_session) -> None:
    from app.experimental.netqa.models import ExpNetqaConcept, ExpNetqaRelation

    db_session.add_all(
        [
            ExpNetqaConcept(id="core-a", name="core-a", concept_type="CONCEPT", status="active"),
            ExpNetqaConcept(id="core-b", name="core-b", concept_type="CONCEPT", status="active"),
            ExpNetqaConcept(id="custom-a", name="custom-a", concept_type="concept", status="active"),
            ExpNetqaConcept(id="custom-b", name="custom-b", concept_type="concept", status="active"),
            ExpNetqaRelation(
                id="core-edge", source_id="core-a", target_id="core-b",
                relation_type="PartOf", strength="weak", status="active", confidence=0.9,
            ),
            ExpNetqaRelation(
                id="custom-edge", source_id="custom-a", target_id="custom-b",
                relation_type="PartOf", strength="weak", status="active", confidence=0.9,
            ),
        ]
    )
    await db_session.commit()
    core = await analyze_impact(db_session, kind="class", code_name="Concept")
    custom = await analyze_impact(db_session, kind="class", code_name="concept")
    assert core["active_edge_count"] == 1
    assert custom["active_edge_count"] == 1


@pytest.mark.asyncio
async def test_impact_reports_candidate_cycle(db_session, monkeypatch) -> None:
    from app.ontology.ir import impact as impact_module

    graph = DependencyGraph()
    graph.add_node("TBoxClass", "Parent")
    graph.add_node("TBoxClass", "Child")
    graph.add_edge("TBoxClass:Child", "TBoxClass:Parent")
    monkeypatch.setattr(impact_module, "build_default_graph", lambda: graph)
    result = await analyze_impact(
        db_session, kind="class", code_name="Child", parent_class="Parent"
    )
    assert result["graph_acyclic"] is False
    assert result["cycle_error"]


@pytest.mark.asyncio
async def test_worker_denies_before_cascade_audit(db_session, monkeypatch) -> None:
    from types import SimpleNamespace

    from sqlalchemy import select

    from app.config import settings
    from app.core.task_worker import _run_ontology_neo4j_sync
    from app.db.database import ExpNetqaActionLog
    from tests.test_ontology_policy_pilot import _user

    student = await _user(db_session, "ir-worker-student", "student")
    monkeypatch.setattr(settings, "ontology_ir_guard_enabled", True)
    job = SimpleNamespace(
        task_id="unauthorized-task", user_id=student.id, task_type="ontology_neo4j_sync",
        payload={"domain": "netqa_exp", "scope_id": "netqa_v2_ed8", "cascade_depth": 3},
    )
    with pytest.raises(PermissionError):
        await _run_ontology_neo4j_sync(job, db_session)
    rows = (await db_session.execute(select(ExpNetqaActionLog))).scalars().all()
    assert rows == []


def test_agent_binds_trusted_course_scope() -> None:
    from app.agent.engine import _bind_trusted_tool_args

    bound = _bind_trusted_tool_args(
        {"course_space_id": "model-guess", "concept_id": "A"},
        user_id="trusted-user",
        doc_ids=["doc-1"],
        course_space_id="trusted-course",
    )
    assert bound["course_space_id"] == "trusted-course"
    assert bound["user_id"] == "trusted-user"
    assert bound["doc_ids"] == ["doc-1"]


@pytest.mark.asyncio
async def test_worker_blocks_deep_cascade_and_writes_audit(db_session, monkeypatch) -> None:
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from sqlalchemy import select

    from app.config import settings
    from app.core.task_worker import _run_ontology_neo4j_sync
    from app.db.database import ExpNetqaActionLog
    from app.ontology import outbox
    from tests.test_ontology_policy_pilot import _user

    teacher = await _user(db_session, "ir-worker-teacher", "teacher")
    monkeypatch.setattr(settings, "ontology_ir_guard_enabled", True)
    compensate = AsyncMock()
    monkeypatch.setattr(outbox, "compensate", compensate)
    job = SimpleNamespace(
        task_id="deep-task", user_id=teacher.id, task_type="ontology_neo4j_sync",
        payload={"domain": "netqa_exp", "scope_id": "netqa_v2_ed8", "cascade_depth": 3},
    )
    with pytest.raises(RuntimeError, match="cascade_depth"):
        await _run_ontology_neo4j_sync(job, db_session)
    compensate.assert_not_awaited()
    row = (await db_session.execute(select(ExpNetqaActionLog))).scalar_one()
    assert row.validation_passed is False
    assert row.target_id == "deep-task"
    assert "cascade_depth" in (row.error_msg or "")


@pytest.mark.asyncio
async def test_impact_preview_is_teacher_only_and_read_only(client, db_session) -> None:
    from sqlalchemy import func, select

    from app.db.database import ExpNetqaTboxExtension
    from tests.test_ontology_policy_pilot import _auth, _user

    teacher = await _user(db_session, "ir-teacher", "teacher")
    student = await _user(db_session, "ir-student", "student")
    body = {
        "kind": "relation",
        "code_name": "ContrastsWith",
        "display_name": "ContrastsWith",
        "domain_class": "Concept",
        "range_class": "Concept",
        "axioms": ["SymmetricProperty"],
    }
    response = await client.post(
        "/api/teacher/tbox-extensions/impact-preview", json=body, headers=_auth(teacher)
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["active_edge_count"] == 0
    assert "R1" in payload["inference_rules"]
    assert payload["graph_acyclic"] is True
    denied = await client.post(
        "/api/teacher/tbox-extensions/impact-preview", json=body, headers=_auth(student)
    )
    assert denied.status_code == 403
    count = await db_session.scalar(select(func.count()).select_from(ExpNetqaTboxExtension))
    assert count == 0


@pytest.mark.asyncio
async def test_ontology_lookup_tool_is_registered_read_only_and_scoped(db_session, monkeypatch) -> None:
    from unittest.mock import AsyncMock

    from app.agent.engine import AgentEngine
    from app.agent.tools import definitions
    from app.agent.tools.policy import can_run_concurrently
    from app.ontology.profiles import ConceptView, RelationView
    from tests.test_ontology_policy_pilot import _user
    from tests.test_ontology_profiles import _course

    owner = await _user(db_session, "ontology-owner", "student")
    stranger = await _user(db_session, "ontology-stranger", "student")
    course = await _course(db_session, owner, "ontology-course")

    class Reader:
        read_only = True

        async def get_concepts(self):
            return [
                ConceptView(id="A", name="Alpha", type="CONCEPT", aliases=("Alpha",)),
                ConceptView(id="B", name="Beta", type="CONCEPT", aliases=("Beta",)),
                ConceptView(id="C", name="Gamma", type="CONCEPT", aliases=("Gamma",)),
            ]

        async def get_relations(self, concept_ids):
            return [
                RelationView("B", "A", "PrerequisiteOf", "strong", "active", 0.9),
                RelationView("A", "C", "PrerequisiteOf", "strong", "active", 0.9),
                RelationView("A", "C", "ContrastsWith", "weak", "active", 0.9),
            ]

    async def fake_resolve(db, user, course_space_id, doc_ids):
        if user.id == stranger.id:
            from app.exceptions import NotFoundError

            raise NotFoundError("课程空间不存在")
        return Reader()

    monkeypatch.setattr(definitions, "AsyncSessionLocal", lambda: db_session)
    monkeypatch.setattr(definitions, "resolve_for_chat", fake_resolve)
    engine = AgentEngine()
    tool = engine.registry.get("ontology_lookup")
    assert tool is not None
    assert tool.parameters_schema["required"] == ["concept_id"]
    assert can_run_concurrently("ontology_lookup") is True
    result = await tool.execute(
        user_id=owner.id, course_space_id=course.id, concept_id="Alpha"
    )
    assert result.success is True
    assert result.data["prerequisites"] == ["Beta"]
    assert result.data["unlocks"] == ["Gamma"]
    assert result.data["contrasts"] == ["Gamma"]
    denied = await tool.execute(
        user_id=stranger.id, course_space_id=course.id, concept_id="Alpha"
    )
    assert denied.success is False and denied.error == "not_found"
    fallback = await tool.execute(
        user_id=owner.id, doc_ids=["doc-1"], concept_id="Alpha"
    )
    assert fallback.success is True
    assert not db_session.new and not db_session.dirty and not db_session.deleted

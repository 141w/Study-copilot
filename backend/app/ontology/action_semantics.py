"""Action semantics: semantic cards and precondition checks (pure).

The registry is deliberately storage-independent; API/DB layers may use it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from app.ontology.metamodel import ActionSpec

DEFAULT_ACTIONS: tuple[ActionSpec, ...] = (
    ActionSpec(
        "publish_quiz", "发布班级测验", "Quiz", ("teacher",),
        preconditions=("course_exists", "quiz_ready", "questions_active"),
        postconditions=("assigned_class_set", "action_logged"),
        effects=("学生端出现待办测验",),
    ),
    ActionSpec(
        "submit_quiz", "提交测验作答", "QuizResult", ("student",),
        preconditions=("student_in_class", "quiz_assigned", "quiz_not_closed"),
        postconditions=("quiz_result_written", "analysis_updated"),
        effects=("写入答题记录并更新学情",),
    ),
    ActionSpec(
        "query_weak_points", "查询薄弱点", "Class", ("teacher",),
        preconditions=("course_exists", "class_exists"),
        postconditions=("weak_points_returned", "query_logged"),
        effects=("返回双维薄弱点清单",),
    ),
    ActionSpec(
        "tbox_extend", "扩展 T-Box", "OntologyRelation", ("teacher",),
        preconditions=("course_exists", "relation_not_exists", "constraints_ok"),
        postconditions=("relation_written", "audit_logged"),
        effects=("新增关系并触发审计/同步",),
    ),
    ActionSpec(
        "export_ontology", "导出本体", "Ontology", ("teacher",),
        preconditions=("course_exists", "ontology_stable"),
        postconditions=("export_created", "version_recorded"),
        effects=("生成 OWL/TTL 与版本记录",),
    ),
)


@dataclass(frozen=True, slots=True)
class ActionDecision:
    allowed: bool
    action_type: str
    failures: tuple[str, ...] = ()


def get_action_spec(action_type: str) -> ActionSpec | None:
    for spec in DEFAULT_ACTIONS:
        if spec.action_type == action_type and spec.status == "active":
            return spec
    return None


def check_action(
    action_type: str,
    *,
    actor_role: str | None,
    context: Mapping[str, Any] | None = None,
) -> ActionDecision:
    """Check role and named context predicates; no side effects."""
    spec = get_action_spec(action_type)
    if spec is None:
        return ActionDecision(False, action_type, ("unknown_or_inactive_action",))
    failures: list[str] = []
    if actor_role not in spec.allowed_roles:
        failures.append("role_not_allowed")
    ctx = context or {}
    for key in spec.preconditions:
        if key not in ctx:
            failures.append(f"missing_context:{key}")
        elif not bool(ctx.get(key)):
            failures.append(f"failed_precondition:{key}")
    return ActionDecision(not failures, action_type, tuple(failures))

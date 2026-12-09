"""Minimal versioned metric semantics shared by services and APIs."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any, Literal

FanoutPolicy = Literal["dedup_by_asset", "proportional_weight", "raw_occurrence"]


@dataclass(frozen=True, slots=True)
class MetricSpec:
    code: str
    display_name: str
    version: str
    grain: tuple[str, ...]
    entity_refs: tuple[str, ...]
    formula_desc: str
    filters: tuple[str, ...]
    fanout_policy: FanoutPolicy
    freshness_sla_sec: int
    policy_id: str
    visibility_scope: str

    def __post_init__(self) -> None:
        if not self.code.strip() or not self.version.strip():
            raise ValueError("metric code and version must be non-empty")
        if not self.grain:
            raise ValueError("metric grain must not be empty")
        if self.fanout_policy not in {"dedup_by_asset", "proportional_weight", "raw_occurrence"}:
            raise ValueError(f"unsupported fanout_policy: {self.fanout_policy}")
        if self.freshness_sla_sec < 0:
            raise ValueError("freshness_sla_sec must be non-negative")
        if not self.policy_id.strip() or not self.visibility_scope.strip():
            raise ValueError("policy_id and visibility_scope must be non-empty")

    def as_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["grain"] = list(self.grain)
        payload["entity_refs"] = list(self.entity_refs)
        payload["filters"] = list(self.filters)
        return payload


@dataclass(frozen=True, slots=True)
class MetricResult:
    code: str
    version: str
    grain: tuple[str, ...]
    value: float | int | dict[str, Any]
    computed_at: datetime
    data_as_of: datetime
    freshness_ok: bool
    security_tags: tuple[str, ...]
    visibility_scope: str

    def __post_init__(self) -> None:
        if not self.code.strip() or not self.version.strip():
            raise ValueError("metric result code and version must be non-empty")
        if not self.visibility_scope.strip():
            raise ValueError("visibility_scope must be non-empty")

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "version": self.version,
            "grain": list(self.grain),
            "value": self.value,
            "computed_at": self.computed_at.isoformat(),
            "data_as_of": self.data_as_of.isoformat(),
            "freshness_ok": self.freshness_ok,
            "security_tags": list(self.security_tags),
            "visibility_scope": self.visibility_scope,
        }


STUDENT_DOC_WEAKNESS_THRESHOLD = 0.7
CLASS_CONCEPT_WEIGHTS: dict[str, float] = {
    "error_rate": 0.6,
    "ask_frequency": 0.4,
}

METRIC_SPECS: dict[str, MetricSpec] = {
    "student_doc_weakness": MetricSpec(
        code="student_doc_weakness",
        display_name="学生文档薄弱度",
        version="1.0.0",
        grain=("user_id", "document_id"),
        entity_refs=("quiz_result", "quiz", "document"),
        formula_desc="accuracy = 1 - wrong/total; weak when accuracy < 0.7",
        filters=("quiz_results.user_id = :user_id",),
        fanout_policy="dedup_by_asset",
        freshness_sla_sec=300,
        policy_id="student_doc_weakness_v1",
        visibility_scope="private_user:{user_id}",
    ),
    "class_concept_weak_alert": MetricSpec(
        code="class_concept_weak_alert",
        display_name="班级概念薄弱预警",
        version="1.0.0",
        grain=("class_name", "concept_id", "window_days"),
        entity_refs=("quiz", "quiz_result", "exp_netqa_qa_log", "concept"),
        formula_desc=(
            "0.6 * normalized_error_rate + 0.4 * normalized_ask_frequency; "
            "each quiz contributes 1/k to each of its k distinct concepts"
        ),
        filters=(
            "quiz_results.submitted_at >= :since",
            "exp_netqa_qa_logs.created_at >= :since",
            "quizzes.assigned_class = :class_name",
        ),
        fanout_policy="proportional_weight",
        freshness_sla_sec=300,
        policy_id="class_concept_weak_alert_v1",
        visibility_scope="class:{class_name}",
    ),
    "course_ontology_coverage": MetricSpec(
        code="course_ontology_coverage",
        display_name="课程本体切片覆盖率",
        version="1.0.0",
        grain=("course_space_id", "build_id"),
        entity_refs=("document_chunk", "ontology_chunk_concept", "ontology_build"),
        formula_desc="distinct annotated ready leaf chunks / distinct ready leaf chunks",
        filters=(
            "document_chunks.is_parent IS FALSE",
            "document_chunks.index_status = 'ready'",
            "ontology_chunk_concepts.course_space_id = :course_space_id",
        ),
        fanout_policy="dedup_by_asset",
        freshness_sla_sec=600,
        policy_id="course_ontology_coverage_v1",
        visibility_scope="course:{course_space_id}",
    ),
    "ontology_cq_pass_rate": MetricSpec(
        code="ontology_cq_pass_rate",
        display_name="本体能力问题通过率",
        version="1.0.0",
        grain=("scope_id", "build_id"),
        entity_refs=("ontology_build", "cq_report"),
        formula_desc="cq_passed / cq_total",
        filters=("ontology_builds.status = 'succeeded'",),
        fanout_policy="dedup_by_asset",
        freshness_sla_sec=600,
        policy_id="ontology_cq_pass_rate_v1",
        visibility_scope="course:{scope_id}",
    ),
    "rag_scaffold_hit_rate": MetricSpec(
        code="rag_scaffold_hit_rate",
        display_name="RAG 先修支架命中率",
        version="1.0.0",
        grain=("entry_channel", "course_space_id", "window_days"),
        entity_refs=("exp_netqa_qa_log",),
        formula_desc=(
            "count(distinct qa_log.id where scaffold_concept_ids is non-empty) / "
            "count(distinct qa_log.id)"
        ),
        filters=("exp_netqa_qa_logs.created_at >= :since",),
        fanout_policy="dedup_by_asset",
        freshness_sla_sec=300,
        policy_id="rag_scaffold_hit_rate_v1",
        visibility_scope="course:{course_space_id}",
    ),
    "rag_scaffold_gain_hit_at_k": MetricSpec(
        code="rag_scaffold_gain_hit_at_k",
        display_name="RAG 先修支架 Hit@K 增益",
        version="1.0.0",
        grain=("eval_run_id", "top_k"),
        entity_refs=("eval_question",),
        formula_desc="hit@k(scaffold_hit) - hit@k(scaffold_miss)",
        filters=("eval_run_id = :eval_run_id",),
        fanout_policy="dedup_by_asset",
        freshness_sla_sec=600,
        policy_id="rag_scaffold_gain_hit_at_k_v1",
        visibility_scope="eval:{eval_run_id}",
    ),
}


def get_metric_spec(code: str) -> MetricSpec:
    return METRIC_SPECS[code]


def list_metric_specs() -> tuple[MetricSpec, ...]:
    return tuple(METRIC_SPECS.values())


def metric_catalog() -> list[dict[str, Any]]:
    return [spec.as_dict() for spec in list_metric_specs()]


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def build_metric_result(
    spec: MetricSpec,
    *,
    grain: tuple[str, ...],
    value: float | int | dict[str, Any],
    data_as_of: datetime,
    computed_at: datetime | None = None,
    security_tags: tuple[str, ...] = (),
    visibility_scope: str | None = None,
) -> MetricResult:
    if len(grain) != len(spec.grain):
        raise ValueError(f"grain for {spec.code} must have {len(spec.grain)} components")
    computed = _as_utc(computed_at or datetime.now(UTC))
    data_time = _as_utc(data_as_of)
    return MetricResult(
        code=spec.code,
        version=spec.version,
        grain=grain,
        value=value,
        computed_at=computed,
        data_as_of=data_time,
        freshness_ok=(computed - data_time).total_seconds() <= spec.freshness_sla_sec,
        security_tags=security_tags,
        visibility_scope=visibility_scope or spec.visibility_scope,
    )

"""Palantir 动能层：6 个一等公民 Action Type + 统一审计（18 号计划 §2.3）。

每个 Action 走「鉴权(API require_teacher 或对象级 PolicyEngine) → 参数与业务前置校验 →
本体公理护栏(C1-C3 / Kahn 无环) → 原子写回 → 缓存失效 → 审计落库」流水线。
护栏拦截时同样落审计（validation_passed=False + error_msg），构成审计时间线。

6 个 Action：
  A1 ReviewRelationAction         教师审核候选关系（approve/reject/defer）
  A2 CurateConceptAction          教师治理概念（改类型/合别名/改状态）
  A3 ProposeAndApproveTBoxAction   教师提议并审批 T-Box 受控扩展
  A4 PublishOntologyAction         教师发布本体（CQ/C1-C3 校验 → OWL/Neo4j）
  A5 AskAndLogQAAction            问答并落 qa_logs（A5 的实际执行在 router /ask）
  A6 SubmitQuizAndTrackAction     提交测验并联动薄弱点统计
"""

from __future__ import annotations

import hashlib
from typing import Any

from sqlalchemy import and_, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.database import (
    CourseSpace,
    ExpNetqaActionLog,
    OntologyConcept,
    OntologyRelation,
    User,
)
from app.experimental.netqa.models import ExpNetqaConcept, ExpNetqaRelation
from app.ontology.constraints import (
    RULE_VERSIONS,
    validate_c1,
    validate_c2,
    validate_c3,
    validate_concept_type_change,
)
from app.ontology.invalidation import (
    invalidate_concept_change,
    invalidate_relation_change,
    rebuild_scope_inferred_relations,
)
from app.ontology.policy import PolicyEngine


class ActionError(Exception):
    """Action 护栏拦截（映射 HTTP 400/422，携带可读原因）。"""

    def __init__(self, message: str, *, reason: str = "validation_failed"):
        self.message = message
        self.reason = reason
        super().__init__(message)


async def write_audit(
    db: AsyncSession,
    *,
    actor: User | None,
    action_type: str,
    target_type: str | None = None,
    target_id: str | None = None,
    payload: dict[str, Any] | None = None,
    validation_passed: bool = True,
    error_msg: str | None = None,
) -> ExpNetqaActionLog:
    row = ExpNetqaActionLog(
        actor_id=getattr(actor, "id", None) if actor else None,
        actor_role=getattr(actor, "role", None) if actor else None,
        action_type=action_type,
        target_type=target_type,
        target_id=target_id,
        payload={**(payload or {}), "constraint_versions": dict(RULE_VERSIONS)},
        validation_passed=validation_passed,
        error_msg=error_msg,
    )
    db.add(row)
    await db.commit()
    return row


async def _record_and_enqueue_sync(
    db: AsyncSession,
    *,
    actor: User,
    domain: str,
    scope_id: str,
    causation_id: str | None = None,
) -> None:
    if not settings.ontology_neo4j_outbox_enabled:
        return
    from app.ontology.outbox import enqueue_compensation, record_pg_revision

    await record_pg_revision(db, domain=domain, scope_id=scope_id)
    await enqueue_compensation(
        db,
        domain=domain,
        scope_id=scope_id,
        user_id=actor.id,
        causation_id=causation_id,
    )


# ── C1-C3 公理护栏 ────────────────────────────────────────────────────────


async def _concept_type_map(
    db: AsyncSession, ids: list[str], *, course_id: str | None = None
) -> dict[str, str]:
    if not ids:
        return {}
    if course_id is None:
        stmt = select(ExpNetqaConcept.id, ExpNetqaConcept.concept_type).where(
            ExpNetqaConcept.id.in_(ids)
        )
    else:
        stmt = select(OntologyConcept.lexicon_id, OntologyConcept.concept_type).where(
            OntologyConcept.course_space_id == course_id,
            OntologyConcept.lexicon_id.in_(ids),
        )
    rows = (await db.execute(stmt)).all()
    return {r[0]: r[1] for r in rows}


async def _active_prereq_relations(
    db: AsyncSession, *, course_id: str | None = None
) -> list[dict[str, Any]]:
    if course_id is None:
        stmt = select(
            ExpNetqaRelation.source_id,
            ExpNetqaRelation.target_id,
            ExpNetqaRelation.relation_type,
            ExpNetqaRelation.strength,
            ExpNetqaRelation.confidence,
        ).where(
            ExpNetqaRelation.status == "active",
            ExpNetqaRelation.relation_type == "PrerequisiteOf",
        )
    else:
        stmt = select(
            OntologyRelation.source_id,
            OntologyRelation.target_id,
            OntologyRelation.relation_type,
            OntologyRelation.strength,
            OntologyRelation.confidence,
        ).where(
            OntologyRelation.course_space_id == course_id,
            OntologyRelation.status == "active",
            OntologyRelation.relation_type == "PrerequisiteOf",
        )
    rows = (await db.execute(stmt)).mappings().all()
    return [dict(r) for r in rows]


async def check_c1(
    db: AsyncSession,
    relation_type: str,
    target_id: str,
    *,
    course_id: str | None = None,
) -> str | None:
    if relation_type != "SolvesProblem":
        return None
    return validate_c1(
        {"relation_type": relation_type, "target_id": target_id},
        await _concept_type_map(db, [target_id], course_id=course_id),
    )


async def check_c3(
    db: AsyncSession,
    source_id: str,
    target_id: str,
    *,
    candidate_type: str | None = None,
    course_id: str | None = None,
) -> str | None:
    model = ExpNetqaRelation if course_id is None else OntologyRelation
    filters = [
        model.status == "active",
        or_(
            and_(model.source_id == source_id, model.target_id == target_id),
            and_(model.source_id == target_id, model.target_id == source_id),
        ),
        model.relation_type.in_(["ContrastsWith", "PrerequisiteOf"]),
    ]
    if course_id is not None:
        filters.append(OntologyRelation.course_space_id == course_id)
    rows = (
        (
            await db.execute(
                select(model.source_id, model.target_id, model.relation_type).where(*filters)
            )
        )
        .mappings()
        .all()
    )
    candidate = {
        "source_id": source_id,
        "target_id": target_id,
        "relation_type": candidate_type,
    }
    return validate_c3([dict(row) for row in rows], candidate)


async def check_c2_no_cycle(
    db: AsyncSession,
    *,
    candidate: dict[str, Any] | None = None,
    course_id: str | None = None,
) -> str | None:
    return validate_c2(await _active_prereq_relations(db, course_id=course_id), candidate)


# ── A1 · ReviewRelationAction ─────────────────────────────────────────────


async def review_relation_action(
    db: AsyncSession,
    *,
    actor: User,
    relation_id: str | None = None,
    action: str,
    note: str | None = None,
    course_id: str | None = None,
    source_id: str | None = None,
    target_id: str | None = None,
    relation_type: str | None = None,
) -> dict[str, Any]:
    if action not in ("approve", "reject", "defer"):
        await write_audit(
            db,
            actor=actor,
            action_type="ReviewRelationAction",
            target_type="relation",
            target_id=relation_id,
            payload={"action": action},
            validation_passed=False,
            error_msg="非法审核动作",
        )
        raise ActionError("非法审核动作（approve/reject/defer）")

    target_key = relation_id
    resource: dict[str, Any]
    course: CourseSpace | None = None
    if course_id is not None:
        course = await db.get(CourseSpace, course_id)
        resource = {"domain": "product_course", "course": course}
        if None not in (source_id, target_id, relation_type):
            resource_key = f"{course_id}\0{source_id}\0{target_id}\0{relation_type}"
            target_key = "course_relation:" + hashlib.sha256(resource_key.encode()).hexdigest()[:32]
    else:
        resource = {"domain": "netqa_exp"}

    # 先判定域/课程权限，再读取具体关系，避免用 404/403 差异枚举对象。
    if settings.ontology_object_policy_enabled:
        decision = PolicyEngine.require(actor, "ReviewRelationAction", resource)
        if not decision.allowed:
            await write_audit(
                db,
                actor=actor,
                action_type="ReviewRelationAction",
                target_type="relation",
                target_id=target_key,
                payload={"action": action, "policy_id": decision.policy_id},
                validation_passed=False,
                error_msg=decision.reason,
            )
            raise ActionError(decision.reason, reason="policy_denied")

    rel: ExpNetqaRelation | OntologyRelation | None
    if course_id is not None:
        if course is None or None in (source_id, target_id, relation_type):
            rel = None
        else:
            rel = (
                await db.execute(
                    select(OntologyRelation).where(
                        OntologyRelation.course_space_id == course_id,
                        OntologyRelation.source_id == source_id,
                        OntologyRelation.target_id == target_id,
                        OntologyRelation.relation_type == relation_type,
                    )
                )
            ).scalar_one_or_none()
    else:
        rel = await db.get(ExpNetqaRelation, relation_id) if relation_id else None

    if rel is None:
        await write_audit(
            db,
            actor=actor,
            action_type="ReviewRelationAction",
            target_type="relation",
            target_id=target_key,
            payload={"action": action},
            validation_passed=False,
            error_msg="关系不存在",
        )
        return {"ok": False, "reason": "not_found"}

    domain = "product_course" if course_id is not None else "netqa_exp"
    scope_id = course_id or "netqa_v2_ed8"

    if action == "approve":
        err = await check_c1(db, rel.relation_type, rel.target_id, course_id=course_id)
        if err is None:
            err = await check_c3(
                db,
                rel.source_id,
                rel.target_id,
                candidate_type=rel.relation_type,
                course_id=course_id,
            )
        if err is None and rel.strength == "strong" and rel.relation_type == "PrerequisiteOf":
            err = await check_c2_no_cycle(
                db,
                candidate={
                    "source_id": rel.source_id,
                    "target_id": rel.target_id,
                    "relation_type": "PrerequisiteOf",
                    "strength": "strong",
                    "confidence": rel.confidence,
                },
                course_id=course_id,
            )
        if err is not None:
            await write_audit(
                db,
                actor=actor,
                action_type="ReviewRelationAction",
                target_type="relation",
                target_id=target_key,
                payload={"action": action},
                validation_passed=False,
                error_msg=err,
            )
            raise ActionError(err)

    new_status = {"approve": "active", "reject": "rejected", "defer": "pending"}[action]
    rel.status = new_status
    rel.reviewed_by = actor.id
    from datetime import UTC, datetime

    rel.reviewed_at = datetime.now(UTC).replace(tzinfo=None)
    if note:
        rel.llm_reason = ((rel.llm_reason or "") + "\n[人工终审:" + action + "] " + note).strip()
    invalidation_stats = await invalidate_relation_change(
        db,
        domain=domain,
        scope_id=scope_id,
        relation={
            "source_id": rel.source_id,
            "target_id": rel.target_id,
            "relation_type": rel.relation_type,
            "strength": rel.strength,
            "status": rel.status,
        },
        new_status=new_status,
    )
    await db.commit()
    await _record_and_enqueue_sync(
        db,
        actor=actor,
        domain=domain,
        scope_id=scope_id,
        causation_id=target_key,
    )

    from app.experimental.netqa.concept_index import invalidate_concept_index

    invalidate_concept_index("db")

    await write_audit(
        db,
        actor=actor,
        action_type="ReviewRelationAction",
        target_type="relation",
        target_id=target_key,
        payload={"action": action, "new_status": new_status, **invalidation_stats},
        validation_passed=True,
    )
    return {"ok": True, "id": target_key, "action": action, "new_status": new_status}


# ── A2 · CurateConceptAction ──────────────────────────────────────────────


async def curate_concept_action(
    db: AsyncSession,
    *,
    actor: User,
    concept_id: str,
    concept_type: str | None = None,
    aliases: list[str] | None = None,
    status: str | None = None,
) -> dict[str, Any]:
    concept = await db.get(ExpNetqaConcept, concept_id)
    if concept is None:
        await write_audit(
            db,
            actor=actor,
            action_type="CurateConceptAction",
            target_type="concept",
            target_id=concept_id,
            payload={"concept_type": concept_type, "status": status},
            validation_passed=False,
            error_msg="概念不存在",
        )
        return {"ok": False, "reason": "not_found"}

    payload: dict[str, Any] = {}
    if concept_type is not None:
        valid_types = {"CONCEPT", "ALGORITHM", "HARDWARE", "DATASTRUCTURE", "STATE"}
        if concept_type not in valid_types:
            await write_audit(
                db,
                actor=actor,
                action_type="CurateConceptAction",
                target_type="concept",
                target_id=concept_id,
                payload={"concept_type": concept_type},
                validation_passed=False,
                error_msg=f"非法概念类型：{concept_type}",
            )
            raise ActionError(f"非法概念类型：{concept_type}")
        # C1 前置护栏：先校验再改（避免「先改后回滚」导致 ORM 对象过期 / 异步 IO 失效）
        incoming = (
            (
                await db.execute(
                    select(
                        ExpNetqaRelation.source_id,
                        ExpNetqaRelation.target_id,
                        ExpNetqaRelation.relation_type,
                        ExpNetqaRelation.status,
                    ).where(
                        ExpNetqaRelation.status == "active",
                        ExpNetqaRelation.relation_type == "SolvesProblem",
                        ExpNetqaRelation.target_id == concept_id,
                    )
                )
            )
            .mappings()
            .all()
        )
        msg = validate_concept_type_change(
            [dict(row) for row in incoming], concept_id, concept_type
        )
        if msg is not None:
            await write_audit(
                db,
                actor=actor,
                action_type="CurateConceptAction",
                target_type="concept",
                target_id=concept_id,
                payload={"concept_type": concept_type},
                validation_passed=False,
                error_msg=msg,
            )
            raise ActionError(msg)

        concept.concept_type = concept_type
        payload["concept_type"] = concept_type

    if aliases is not None:
        concept.aliases = aliases
        payload["aliases"] = aliases
    if status is not None:
        if status not in ("active", "pending", "rejected"):
            await write_audit(
                db,
                actor=actor,
                action_type="CurateConceptAction",
                target_type="concept",
                target_id=concept_id,
                payload={"status": status},
                validation_passed=False,
                error_msg="非法概念状态",
            )
            raise ActionError("非法概念状态（active/pending/rejected）")
        concept.status = status
        payload["status"] = status

    invalidation_stats = {"invalidated_inferred": 0, "recomputed_inferred": 0, "elapsed_ms": 0.0}
    if concept_type is not None or status is not None:
        invalidation_stats = await invalidate_concept_change(
            db,
            domain="netqa_exp",
            scope_id="netqa_v2_ed8",
            concept_id=concept_id,
            concept_active=concept.status == "active",
        )
    await db.commit()
    await _record_and_enqueue_sync(
        db,
        actor=actor,
        domain="netqa_exp",
        scope_id="netqa_v2_ed8",
        causation_id=concept_id,
    )

    from app.experimental.netqa.concept_index import invalidate_concept_index

    invalidate_concept_index("db")

    await write_audit(
        db,
        actor=actor,
        action_type="CurateConceptAction",
        target_type="concept",
        target_id=concept_id,
        payload={**payload, **invalidation_stats},
        validation_passed=True,
    )
    return {"ok": True, "id": concept_id, "curated": payload}


# ── A3 · ProposeAndApproveTBoxAction ──────────────────────────────────────


async def propose_and_approve_tbox_action(
    db: AsyncSession,
    *,
    actor: User,
    kind: str,
    code_name: str,
    display_name: str,
    reason: str | None = None,
    parent_class: str | None = None,
    domain_class: str | None = None,
    range_class: str | None = None,
    axioms: list[str] | None = None,
    auto_approve: bool = False,
) -> dict[str, Any]:
    from app.experimental.netqa import tbox_service

    try:
        ext = await tbox_service.propose_extension(
            db,
            kind=kind,
            code_name=code_name,
            display_name=display_name,
            reason=reason,
            parent_class=parent_class,
            domain_class=domain_class,
            range_class=range_class,
            axioms=axioms,
            proposed_by=actor.id,
        )
    except tbox_service.TboxValidationError as exc:
        await write_audit(
            db,
            actor=actor,
            action_type="ProposeAndApproveTBoxAction",
            target_type="tbox_extension",
            target_id=code_name,
            payload={"kind": kind, "code_name": code_name},
            validation_passed=False,
            error_msg=str(exc),
        )
        raise ActionError(str(exc)) from exc

    invalidation_stats = {"invalidated_inferred": 0, "recomputed_inferred": 0, "elapsed_ms": 0.0}
    if auto_approve:
        await tbox_service.review_extension(db, ext.id, action="approve", reviewer_id=actor.id)
        invalidation_stats = await rebuild_scope_inferred_relations(
            db, domain="netqa_exp", scope_id="netqa_v2_ed8"
        )

    await write_audit(
        db,
        actor=actor,
        action_type="ProposeAndApproveTBoxAction",
        target_type="tbox_extension",
        target_id=ext.id,
        payload={
            "kind": kind,
            "code_name": code_name,
            "auto_approve": auto_approve,
            **invalidation_stats,
        },
        validation_passed=True,
    )
    return {"ok": True, "id": ext.id, "status": "approved" if auto_approve else "pending"}


# ── A4 · PublishOntologyAction ────────────────────────────────────────────


async def publish_ontology_action(db: AsyncSession, *, actor: User) -> dict[str, Any]:
    """发布本体：跑 CQ/C1-C3 校验，零违例才导出 OWL/TTL 并幂等同步 Neo4j。

    复用 netqa_service.build_ontology_report 的约束统计 + export/sync 能力。
    """
    from app.experimental.netqa import service as netqa_service

    report = await netqa_service.build_ontology_report(db)
    violations = _extract_violations(report)
    if violations:
        await write_audit(
            db,
            actor=actor,
            action_type="PublishOntologyAction",
            target_type="ontology",
            target_id=None,
            payload={"violations": violations[:10]},
            validation_passed=False,
            error_msg="本体约束未通过，已阻止发布",
        )
        raise ActionError("本体存在 C1-C3 违例，已阻止发布：" + "；".join(violations[:3]))

    export_res: dict[str, Any] = {}
    sync_res: dict[str, Any] = {}
    sync_state = None
    try:
        from app.experimental.netqa.router import ARTIFACT_DIR

        out_dir = ARTIFACT_DIR / "netqa_owl_v2"
        export_res = await netqa_service.export_ontology_files(db, out_dir, include_pending=False)
        from app.experimental.netqa.neo4j_store import is_configured

        neo4j_configured = is_configured()
        if settings.ontology_neo4j_outbox_enabled and neo4j_configured:
            from app.ontology.outbox import record_pg_revision

            sync_state = await record_pg_revision(
                db, domain="netqa_exp", scope_id="netqa_v2_ed8"
            )
        if neo4j_configured:
            try:
                sync_res = await netqa_service.sync_ontology_to_neo4j(db)
            except Exception as sync_exc:
                if not settings.ontology_neo4j_outbox_enabled:
                    raise
                sync_res = {
                    "ok": False,
                    "degraded": True,
                    "reason": "neo4j_sync_failed",
                    "error": str(sync_exc),
                }
        else:
            sync_res = {"ok": False, "degraded": True, "reason": "neo4j_not_configured"}
        if sync_state is not None:
            from app.ontology.outbox import enqueue_compensation, mark_neo4j_synced

            if sync_res.get("ok"):
                await mark_neo4j_synced(
                    db,
                    domain="netqa_exp",
                    scope_id="netqa_v2_ed8",
                    revision=sync_state.pg_revision,
                )
            else:
                await enqueue_compensation(
                    db,
                    domain="netqa_exp",
                    scope_id="netqa_v2_ed8",
                    user_id=actor.id,
                    causation_id="publish_ontology",
                )
    except Exception as exc:  # 导出/同步失败不改变「校验已过」的事实，但审计留痕
        await write_audit(
            db,
            actor=actor,
            action_type="PublishOntologyAction",
            target_type="ontology",
            target_id=None,
            payload={"export": export_res},
            validation_passed=False,
            error_msg=f"发布导出/同步失败：{exc}",
        )
        raise ActionError(f"本体发布导出/同步失败：{exc}") from exc

    await write_audit(
        db,
        actor=actor,
        action_type="PublishOntologyAction",
        target_type="ontology",
        target_id=None,
        payload={
            "export_ok": bool(export_res.get("ok")),
            "neo4j": sync_res.get("status") or sync_res.get("reason"),
        },
        validation_passed=True,
    )
    return {"ok": True, "export": export_res, "neo4j": sync_res, "report": _report_summary(report)}


def _extract_violations(report: dict[str, Any]) -> list[str]:
    """从 build_ontology_report 结构提取 C1-C3 与 CQ 违例文本。

    实际结构：
      report["validation"]["rules"] = [{rule, checked, violations, passed}, ...]
      report["validation"]["passed"] / ["total_violations"]
      report["cq_summary"] = {total, pass, partial, fail, note}
    """
    out: list[str] = []
    validation = report.get("validation") or {}
    for rule in validation.get("rules", []) or []:
        if isinstance(rule, dict) and not rule.get("passed", True):
            out.append(f"{rule.get('rule')}: {rule.get('violations')} 处违例")
    cq = report.get("cq_summary") or {}
    if isinstance(cq, dict) and int(cq.get("fail", 0) or 0) > 0:
        out.append(f"CQ 能力问题存在 {cq.get('fail')} 项失败")
    return out


def _report_summary(report: dict[str, Any]) -> dict[str, Any]:
    validation = report.get("validation") or {}
    cq = report.get("cq_summary") or {}
    return {
        "concepts": report.get("concepts"),
        "relations": report.get("relations"),
        "total_violations": validation.get("total_violations"),
        "constraints_passed": validation.get("passed"),
        "cq": cq,
    }


# ── A5 · AskAndLogQAAction ────────────────────────────────────────────────


async def ask_and_log_qa_action(
    db: AsyncSession,
    *,
    actor: User,
    query: str,
    mode: str,
    llm_only: bool,
    retrieval_res: dict[str, Any] | None = None,
    course_space_id: str | None = None,
    corpus_version: str | None = None,
    latency_ms: int = 0,
) -> dict[str, Any]:
    """A5 的落库/审计入口（问答生成本身在 router /ask 完成，A5 负责结构化留痕）。"""
    from app.experimental.netqa import qa_log

    row = await qa_log.record_qa(
        db,
        user=actor,
        query=query,
        mode=mode,
        llm_only=llm_only,
        retrieval_res=retrieval_res,
        corpus_version=corpus_version,
        course_space_id=course_space_id,
        latency_ms=latency_ms,
    )
    await write_audit(
        db,
        actor=actor,
        action_type="AskAndLogQAAction",
        target_type="qa_log",
        target_id=row.id,
        payload={"mode": mode, "llm_only": llm_only, "query": query[:200]},
        validation_passed=True,
    )
    return {"ok": True, "qa_log_id": row.id}


# ── A6 · SubmitQuizAndTrackAction ─────────────────────────────────────────


async def submit_quiz_and_track_action(
    db: AsyncSession,
    *,
    actor: User,
    quiz_id: str,
    user_answer: str,
) -> dict[str, Any]:
    """A6：提交测验 + 联动薄弱点统计（错题已由 quiz_results 承载，此处补审计）。"""
    from app.services import quiz_service

    try:
        res = await quiz_service.submit_answer(db, actor, quiz_id, user_answer)
    except Exception as exc:
        await write_audit(
            db,
            actor=actor,
            action_type="SubmitQuizAndTrackAction",
            target_type="quiz",
            target_id=quiz_id,
            payload={"user_answer": user_answer[:200]},
            validation_passed=False,
            error_msg=str(exc),
        )
        raise

    await write_audit(
        db,
        actor=actor,
        action_type="SubmitQuizAndTrackAction",
        target_type="quiz",
        target_id=quiz_id,
        payload={"is_correct": res.get("is_correct")},
        validation_passed=True,
    )
    return res


# ── 审计流水查询（Tab 4 时间线用）─────────────────────────────────────────


async def list_action_logs(
    db: AsyncSession,
    *,
    action_type: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    stmt = select(ExpNetqaActionLog)
    if action_type:
        stmt = stmt.where(ExpNetqaActionLog.action_type == action_type)
    stmt = stmt.order_by(ExpNetqaActionLog.created_at.desc()).limit(limit).offset(offset)
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "ok": True,
        "count": len(rows),
        "items": [
            {
                "id": r.id,
                "actor_id": r.actor_id,
                "actor_role": r.actor_role,
                "action_type": r.action_type,
                "target_type": r.target_type,
                "target_id": r.target_id,
                "payload": r.payload or {},
                "validation_passed": r.validation_passed,
                "error_msg": r.error_msg,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }

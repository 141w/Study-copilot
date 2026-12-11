"""Ontology action semantics API: catalog, preview, execute (allowlisted)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import get_current_user
from app.db.database import AsyncSessionLocal, OntologyActionRun, OntologyActionSpec, User
from app.ontology.action_semantics import DEFAULT_ACTIONS, get_action_spec

router = APIRouter(prefix="/ontology/actions", tags=["ontology-actions"])


class PreviewRequest(BaseModel):
    action_type: str
    context: dict[str, Any] = Field(default_factory=dict)


class ExecuteRequest(BaseModel):
    action_type: str
    target_urn: str | None = None
    input: dict[str, Any] = Field(default_factory=dict)


def _catalog() -> list[dict[str, Any]]:
    return [
        {
            "action_type": s.action_type,
            "name": s.name,
            "target_type": s.target_type,
            "allowed_roles": list(s.allowed_roles),
            "preconditions": list(s.preconditions),
            "postconditions": list(s.postconditions),
            "effects": list(s.effects),
            "status": s.status,
            "version": s.version,
        }
        for s in DEFAULT_ACTIONS
    ]


async def _get_or_create_spec(db: AsyncSession, action_type: str) -> OntologyActionSpec | None:
    spec = get_action_spec(action_type)
    if spec is None:
        return None
    row = (
        await db.execute(
            select(OntologyActionSpec).where(OntologyActionSpec.action_type == action_type)
        )
    ).scalar_one_or_none()
    if row is None:
        row = OntologyActionSpec(
            id="action:" + action_type,
            action_type=spec.action_type,
            name=spec.name,
            target_type=spec.target_type,
            input_schema={},
            output_schema={},
            preconditions=list(spec.preconditions),
            postconditions=list(spec.postconditions),
            effects=list(spec.effects),
            allowed_roles=list(spec.allowed_roles),
            status="active",
            version=spec.version,
        )
        try:
            async with db.begin_nested():
                db.add(row)
                await db.flush()
        except IntegrityError:
            row = (
                await db.execute(
                    select(OntologyActionSpec).where(OntologyActionSpec.action_type == action_type)
                )
            ).scalar_one_or_none()
    return row


@router.get("/catalog")
async def catalog() -> dict[str, Any]:
    return {"ok": True, "items": _catalog()}


@router.post("/preview")
async def preview(
    req: PreviewRequest, current_user: User = Depends(get_current_user)
) -> dict[str, Any]:
    from app.ontology.action_semantics import check_action

    decision = check_action(req.action_type, actor_role=current_user.role, context=req.context)
    return {
        "ok": decision.allowed,
        "action_type": req.action_type,
        "failures": list(decision.failures),
    }


async def _dispatch(db: AsyncSession, user: User, req: ExecuteRequest) -> dict[str, Any]:
    from app.experimental.netqa import actions as netqa_actions
    from app.services import dual_role_service

    a = req.action_type
    if a == "publish_quiz":
        return await dual_role_service.assign_quizzes(
            db,
            quiz_ids=list(req.input.get("quiz_ids") or []),
            assigned_class=str(req.input.get("assigned_class") or ""),
            teacher_id=user.id,
        )
    if a == "submit_quiz":
        return await netqa_actions.submit_quiz_and_track_action(
            db,
            actor=user,
            quiz_id=str(req.input.get("quiz_id") or ""),
            user_answer=str(req.input.get("user_answer") or ""),
        )
    if a == "query_weak_points":
        return await dual_role_service.weak_alerts(
            db, class_name=req.input.get("class_name"), days=int(req.input.get("days") or 30)
        )
    if a == "tbox_extend":
        return await netqa_actions.propose_and_approve_tbox_action(
            db,
            actor=user,
            kind=str(req.input.get("kind") or "class"),
            code_name=str(req.input.get("code_name") or ""),
            display_name=str(req.input.get("display_name") or ""),
            reason=req.input.get("reason"),
            parent_class=req.input.get("parent_class"),
            domain_class=req.input.get("domain_class"),
            range_class=req.input.get("range_class"),
            axioms=req.input.get("axioms"),
            auto_approve=bool(req.input.get("auto_approve", False)),
        )
    if a == "export_ontology":
        return await netqa_actions.publish_ontology_action(db, actor=user)
    raise HTTPException(status_code=400, detail="unsupported action")


@router.post("/execute")
async def execute(
    req: ExecuteRequest, current_user: User = Depends(get_current_user)
) -> dict[str, Any]:
    spec = get_action_spec(req.action_type)
    if spec is None:
        raise HTTPException(status_code=404, detail="unknown or inactive action")
    if current_user.role not in spec.allowed_roles:
        raise HTTPException(status_code=403, detail="role_not_allowed")
    async with AsyncSessionLocal() as db:
        action_spec = await _get_or_create_spec(db, req.action_type)
        run = OntologyActionRun(
            id=str(uuid.uuid4()),
            action_spec_id=action_spec.id if action_spec else None,
            action_type=req.action_type,
            actor_id=current_user.id,
            target_urn=req.target_urn,
            input_json=req.input,
            status="started",
            started_at=datetime.utcnow(),
        )
        db.add(run)
        await db.commit()
        try:
            result = await _dispatch(db, current_user, req)
            run.status = "succeeded"
            run.result_json = result
            run.finished_at = datetime.utcnow()
            await db.commit()
            return {"ok": True, "action_type": req.action_type, "result": result, "run_id": run.id}
        except HTTPException:
            run.status = "failed"
            run.result_json = {"error": "http_exception"}
            run.finished_at = datetime.utcnow()
            await db.commit()
            raise
        except Exception as exc:
            run.status = "failed"
            run.result_json = {"error": str(exc)[:500]}
            run.finished_at = datetime.utcnow()
            await db.commit()
            raise HTTPException(status_code=500, detail="action_failed") from exc

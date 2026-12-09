"""Best-effort polymorphic asset-to-concept links for notes and quizzes."""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.database import OntologyEntityLink, User
from app.ontology.profiles import resolve_for_chat

logger = logging.getLogger(__name__)


async def link_asset(
    db: AsyncSession,
    *,
    user: User,
    course_space_id: str | None,
    asset_type: str,
    asset_id: str,
    text: str,
    source_kind: str = "0llm_match",
) -> int:
    """Link an already-committed asset; failures never roll back the asset itself."""

    if not settings.ontology_unified_read_enabled or not course_space_id or not text.strip():
        return 0
    try:
        profile = await resolve_for_chat(db, user, course_space_id, set())
        if profile is None:
            return 0
        index = await profile.get_concept_index()
        matched = index.match(text)
        if not matched:
            return 0
        domain = "product_course" if profile.profile == "product_course" else "netqa_exp"
        written = 0
        for concept_id in matched:
            stmt = select(OntologyEntityLink).where(
                OntologyEntityLink.scope_id == profile.scope_id,
                OntologyEntityLink.asset_type == asset_type,
                OntologyEntityLink.asset_id == asset_id,
                OntologyEntityLink.concept_id == concept_id,
            )
            row = (await db.execute(stmt)).scalar_one_or_none()
            if row is None:
                db.add(
                    OntologyEntityLink(
                        domain=domain,
                        scope_id=profile.scope_id,
                        asset_type=asset_type,
                        asset_id=asset_id,
                        concept_id=concept_id,
                        confidence=1.0,
                        source_kind=source_kind,
                        status="active",
                    )
                )
            else:
                row.confidence = 1.0
                row.source_kind = source_kind
                row.status = "active"
            written += 1
        await db.commit()
        return written
    except Exception as exc:
        logger.warning("Ontology entity linking failed for %s:%s: %s", asset_type, asset_id, exc)
        await db.rollback()
        return 0

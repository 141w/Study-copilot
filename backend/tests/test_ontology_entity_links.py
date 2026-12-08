"""Entity-link upsert and failure isolation tests."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import User
from app.db.database import OntologyEntityLink
from app.ontology import entity_links


async def _user(db: AsyncSession) -> User:
    user = User(
        id="link-user", username="link-user", email="link@test.local", password_hash="x" * 60
    )
    db.add(user)
    await db.commit()
    return user


async def test_link_asset_upserts_unique_concept_links(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(entity_links.settings, "ontology_unified_read_enabled", True)
    user = await _user(db_session)
    profile = SimpleNamespace(profile="product_course", scope_id="course-1")
    index = SimpleNamespace(match=lambda text: {"TCP": 1})
    profile.get_concept_index = AsyncMock(return_value=index)
    with patch("app.ontology.entity_links.resolve_for_chat", new=AsyncMock(return_value=profile)):
        assert (
            await entity_links.link_asset(
                db_session,
                user=user,
                course_space_id="course-1",
                asset_type="note",
                asset_id="note-1",
                text="TCP",
            )
            == 1
        )
        assert (
            await entity_links.link_asset(
                db_session,
                user=user,
                course_space_id="course-1",
                asset_type="note",
                asset_id="note-1",
                text="TCP",
            )
            == 1
        )
    rows = (await db_session.execute(select(OntologyEntityLink))).scalars().all()
    assert len(rows) == 1
    assert rows[0].concept_id == "TCP" and rows[0].source_kind == "0llm_match"


async def test_link_asset_flag_off_is_noop(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(entity_links.settings, "ontology_unified_read_enabled", False)
    user = await _user(db_session)
    with patch("app.ontology.entity_links.resolve_for_chat", new=AsyncMock()) as resolve:
        assert (
            await entity_links.link_asset(
                db_session,
                user=user,
                course_space_id="course-1",
                asset_type="quiz",
                asset_id="q1",
                text="TCP",
            )
            == 0
        )
    resolve.assert_not_awaited()


async def test_link_asset_failure_does_not_raise(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(entity_links.settings, "ontology_unified_read_enabled", True)
    user = await _user(db_session)
    with patch(
        "app.ontology.entity_links.resolve_for_chat", new=AsyncMock(side_effect=RuntimeError("db"))
    ):
        assert (
            await entity_links.link_asset(
                db_session,
                user=user,
                course_space_id="course-1",
                asset_type="quiz",
                asset_id="q1",
                text="TCP",
            )
            == 0
        )

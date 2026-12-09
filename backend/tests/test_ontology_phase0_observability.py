"""Phase 0 product-chat telemetry, counters and corrective-switch regression tests."""

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import metrics_counters
from app.db import User
from app.db.database import ExpNetqaQaLog
from app.experimental.netqa.qa_log import record_qa
from app.pipeline.base import EventType, PipelineState
from app.pipeline.plugins.corrective_grade import CorrectiveGradePlugin
from app.services import chat_service


async def _user(db: AsyncSession) -> User:
    user = User(
        id=f"p0-{uuid.uuid4().hex[:8]}",
        username=f"p0_{uuid.uuid4().hex[:8]}",
        email=f"p0_{uuid.uuid4().hex[:8]}@test.local",
        password_hash="x" * 60,
    )
    db.add(user)
    await db.commit()
    return user


async def test_record_qa_preserves_default_and_writes_product_fields(db_session: AsyncSession):
    user = await _user(db_session)
    legacy = await record_qa(
        db_session, user=user, query="legacy", mode="full", llm_only=False
    )
    product = await record_qa(
        db_session,
        user=user,
        query="product",
        mode="fast",
        llm_only=False,
        entry_channel="product_chat",
        ontology_profile="standard",
        hit_chunk_count=3,
    )

    assert legacy.entry_channel == "netqa_ask"
    assert product.entry_channel == "product_chat"
    assert product.ontology_profile == "standard"
    assert product.hit_chunk_count == 3
    rows = (
        await db_session.execute(
            select(ExpNetqaQaLog).where(ExpNetqaQaLog.user_id == user.id)
        )
    ).scalars().all()
    assert len(rows) == 2


async def test_product_qa_log_failure_does_not_break_answer(db_session: AsyncSession):
    user = await _user(db_session)
    with patch(
        "app.experimental.netqa.qa_log.record_qa",
        new=AsyncMock(side_effect=RuntimeError("log unavailable")),
    ):
        await chat_service._record_product_qa(
            db_session, user, "question", "fast", 12, [{"index": 1}]
        )


def test_metrics_snapshot_always_exposes_ontology_counters():
    metrics_counters.reset_for_tests()
    snapshot = metrics_counters.snapshot()
    for name in metrics_counters.ONTOLOGY_COUNTER_NAMES:
        assert snapshot[name] == 0
    metrics_counters.incr("ontology_scaffold_hits")
    assert metrics_counters.snapshot()["ontology_scaffold_hits"] == 1
    metrics_counters.reset_for_tests()


@pytest.mark.parametrize("enabled", [False, True])
async def test_corrective_grade_respects_switch(monkeypatch, enabled: bool):
    monkeypatch.setattr(chat_service.settings, "corrective_retrieval_enabled", enabled)
    grade = AsyncMock(
        return_value=SimpleNamespace(
            is_good=True,
            score=0.9,
            quality="good",
            reason="relevant",
            detail="relevant",
        )
    )
    next_fn = AsyncMock()
    state = PipelineState(
        query="question",
        retrieved_chunks=[{"id": "chunk-1", "content": "evidence", "score": 0.9}],
    )
    with patch(
        "app.pipeline.plugins.corrective_grade.retrieval_grader.grade", new=grade
    ):
        await CorrectiveGradePlugin().on_event(EventType.CORRECTIVE_GRADE, state, next_fn)

    assert grade.await_count == int(enabled)
    next_fn.assert_awaited_once()
    assert any(event.get("step") == "window_close" for event in state.thinking_events)

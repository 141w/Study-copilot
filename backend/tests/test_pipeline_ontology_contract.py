"""Pipeline ontology contracts: gating, stage order, context and reflection."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from app.core import metrics_counters
from app.ontology.scaffold_engine import ScaffoldResult
from app.pipeline import (
    EventType,
    PipelineState,
    create_default_event_manager,
    execute_chat_pipeline,
)
from app.pipeline.plugins.answer_reflect import AnswerReflectPlugin
from app.pipeline.plugins.build_context import BuildContextPlugin
from app.pipeline.plugins.ontology_enrich import OntologyEnrichPlugin


def _state(**kwargs) -> PipelineState:
    return PipelineState(
        query="TCP 为什么需要三次握手？",
        doc_ids=["doc-1"],
        retrieved_chunks=[
            {
                "chunk": {"id": "core-1", "document_id": "doc-1", "text": "核心机制"},
                "relevance": 0.9,
            }
        ],
        **kwargs,
    )


async def test_plugin_is_noop_when_flag_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.pipeline.plugins.ontology_enrich.settings.ontology_rag_enabled", False)
    next_fn = AsyncMock()
    state = _state(ontology_mode="full", db_session=object(), user=object())
    with patch("app.pipeline.plugins.ontology_enrich.resolve_for_chat", new=AsyncMock()) as resolve:
        await OntologyEnrichPlugin().on_event(EventType.ONTOLOGY_ENRICH, state, next_fn)
    resolve.assert_not_awaited()
    next_fn.assert_awaited_once()


async def test_plugin_enriches_and_emits_thinking(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.pipeline.plugins.ontology_enrich.settings.ontology_rag_enabled", True)
    monkeypatch.setattr(
        "app.pipeline.plugins.ontology_enrich.settings.ontology_unified_read_enabled", True
    )
    metrics_counters.reset_for_tests()
    profile = SimpleNamespace(profile="product_course", scope_id="course-1")
    result = ScaffoldResult(
        core_chunks=[],
        ordered_chunks=[
            {
                "id": "scaffold-1",
                "document_id": "doc-1",
                "content": "先修知识",
                "chunk_role": "scaffold",
                "source_index": 1,
            },
            {
                "chunk": {"id": "core-1", "document_id": "doc-1", "text": "核心机制"},
                "relevance": 0.9,
                "chunk_role": "core",
                "source_index": 2,
            },
        ],
        context_text='<source index="1">先修知识</source>',
        meta={
            "query_concept_ids": ["TCP"],
            "concept_names": {"TCP": "传输控制协议", "PRE": "前置知识"},
            "scaffold_concepts": ["PRE"],
            "scaffold_paths": [["TCP", "PRE"]],
            "contrast_pairs": [
                {
                    "concept_a_id": "TCP",
                    "concept_b_id": "UDP",
                    "concept_a": "TCP",
                    "concept_b": "UDP",
                }
            ],
            "scaffold_hit": True,
        },
    )
    next_fn = AsyncMock()
    state = _state(
        ontology_mode="full", db_session=object(), user=object(), course_space_id="course-1"
    )
    with (
        patch(
            "app.pipeline.plugins.ontology_enrich.resolve_for_chat",
            new=AsyncMock(return_value=profile),
        ),
        patch(
            "app.pipeline.plugins.ontology_enrich._inferred_relations",
            new=AsyncMock(return_value=[]),
        ),
        patch(
            "app.pipeline.plugins.ontology_enrich.enrich_context",
            new=AsyncMock(return_value=result),
        ),
    ):
        await OntologyEnrichPlugin().on_event(EventType.ONTOLOGY_ENRICH, state, next_fn)
    assert state.retrieved_chunks[0]["chunk"]["id"] == "scaffold-1"
    assert state.ontology_meta["scaffold_hit"] is True
    assert state.thinking_events[-1]["step"] == "ontology_scaffold"
    assert state.thinking_events[-1]["detail"] == (
        "本体支架：命中概念 传输控制协议；先修链路 传输控制协议 → 前置知识；辨析对 TCP vs UDP"
    )
    assert metrics_counters.snapshot()["ontology_scaffold_hits"] == 1
    next_fn.assert_awaited_once()


async def test_build_context_uses_ontology_context_and_keeps_sources() -> None:
    state = _state(
        ontology_meta={"context_text": '<source index="1">本体上下文</source>'},
        stream_mode=True,
        event_queue=asyncio.Queue(),
    )
    next_fn = AsyncMock()
    await BuildContextPlugin().on_event(EventType.BUILD_CONTEXT, state, next_fn)
    assert state.context_text == '<source index="1">本体上下文</source>'
    sources = next(event for event in state.event_queue._queue if event["type"] == "sources")
    assert sources["sources"][0]["chunk_id"] == "core-1"
    next_fn.assert_awaited_once()


async def test_build_context_emits_source_cards_beyond_top_ten() -> None:
    state = _state(stream_mode=True, event_queue=asyncio.Queue())
    state.retrieved_chunks = [
        {"chunk": {"id": f"core-{index}", "document_id": "doc-1", "text": f"片段 {index}"}}
        for index in range(1, 13)
    ]
    next_fn = AsyncMock()

    await BuildContextPlugin().on_event(EventType.BUILD_CONTEXT, state, next_fn)

    sources = next(event for event in state.event_queue._queue if event["type"] == "sources")
    assert len(sources["sources"]) == 12
    assert sources["sources"][-1]["index"] == 12
    assert sources["sources"][-1]["chunk_id"] == "core-12"
    assert sources["filtered_sources"] == sources["sources"]
    next_fn.assert_awaited_once()


async def test_answer_reflection_receives_ontology_checklist() -> None:
    state = _state(
        answer="回答",
        context_text="原文",
        ontology_meta={
            "scaffold_concepts": ["PRE"],
            "scaffold_paths": [["TCP", "PRE"]],
            "contrast_pairs": [["TCP", "UDP"]],
        },
    )
    evaluate = AsyncMock(return_value={"pass": True, "score": 95, "reason": "ok", "analysis": "ok"})
    next_fn = AsyncMock()
    with (
        patch("app.pipeline.plugins.answer_reflect.LLM.from_config", return_value=object()),
        patch("app.pipeline.plugins.answer_reflect.answer_reflector.evaluate", new=evaluate),
    ):
        await AnswerReflectPlugin().on_event(EventType.ANSWER_REFLECT, state, next_fn)
    context = evaluate.await_args.args[1]
    assert "本体确定性检查清单" in context
    assert "PRE" in context and "UDP" in context
    next_fn.assert_awaited_once()


async def test_default_pipeline_inserts_ontology_stage() -> None:
    manager = SimpleNamespace(trigger=AsyncMock())
    result = await execute_chat_pipeline(
        ["doc-1"], "问题", event_manager=manager, ontology_mode="full", course_space_id="course-1"
    )
    stages = [call.args[0] for call in manager.trigger.await_args_list]
    assert (
        stages.index(EventType.CORRECTIVE_GRADE)
        < stages.index(EventType.ONTOLOGY_ENRICH)
        < stages.index(EventType.BUILD_CONTEXT)
    )
    assert result["ontology_meta"] == {}


def test_default_manager_registers_ontology_plugin() -> None:
    manager = create_default_event_manager()
    assert EventType.ONTOLOGY_ENRICH in manager.listeners

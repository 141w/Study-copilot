"""A1 回归：/netqa/ask 流式首包 meta 必须带 llm_config_source（与非流式对齐），
并覆盖流式 token/错误事件与非流式错误字段。检索与模型均为 mock，不触真实 DB/LLM。
"""

from __future__ import annotations

import json
from contextlib import ExitStack
from unittest.mock import patch

import pytest

from app.experimental.netqa.router import AskRequest, ask_question


class _FakeUser:
    id = "u-stream"
    class_name = None


_EMPTY = {
    "context": "", "context_chunks": [], "query_concepts": [], "scaffold_concepts": [],
    "graph_concepts": [], "concept_names": {}, "contrast_pairs": [],
    "has_scaffold": False, "has_contrast": False, "tokens": 0,
}


def _req(stream: bool) -> AskRequest:
    return AskRequest(query="q", mode="full", top_k=2, max_context_tokens=800, stream=stream)


class _FakeLLM:
    def __init__(self, chunks=None, raise_on_stream=False, raise_on_chat=False):
        self._chunks = chunks or ["a", "b"]
        self._raise_stream = raise_on_stream
        self._raise_chat = raise_on_chat

    async def chat_stream(self, messages, temperature=0.3):
        if self._raise_stream:
            raise RuntimeError("stream boom")
        for c in self._chunks:
            yield c

    async def chat(self, messages, temperature=0.3):
        if self._raise_chat:
            raise RuntimeError("chat boom")
        return "".join(self._chunks)


async def _collect(resp):
    return [chunk async for chunk in resp.body_iterator]


def _data_lines(chunks):
    out = []
    for ch in chunks:
        s = ch.decode() if isinstance(ch, (bytes, bytearray)) else ch
        for line in s.splitlines():
            line = line.strip()
            if line.startswith("data: "):
                out.append(line[len("data: "):])
    return out


def _patched(cfg, llm):
    stack = ExitStack()
    stack.enter_context(patch("app.experimental.netqa.router.search", return_value=_EMPTY))
    stack.enter_context(patch("app.experimental.netqa.router.resolve_netqa_llm_config", return_value=cfg))
    m = stack.enter_context(patch("app.experimental.netqa.router.LLM"))
    m.from_config.return_value = llm
    return stack


@pytest.mark.asyncio
async def test_stream_meta_carries_llm_config_source():
    cfg = {"api_key": "sk", "base_url": "b", "model_name": "m", "source": "teacher"}
    with _patched(cfg, _FakeLLM()):
        resp = await ask_question(_req(True), current_user=_FakeUser())
        chunks = await _collect(resp)
    data = _data_lines(chunks)
    meta = json.loads(data[0])
    assert meta["type"] == "meta"
    assert meta["llm_config_source"] == "teacher"
    tokens = [json.loads(d) for d in data[1:] if d != "[DONE]"]
    assert any(t.get("type") == "token" for t in tokens)
    assert data[-1] == "[DONE]"


@pytest.mark.asyncio
async def test_stream_error_emits_error_event_then_done():
    cfg = {"api_key": "sk", "base_url": "b", "model_name": "m", "source": "user"}
    with _patched(cfg, _FakeLLM(raise_on_stream=True)):
        resp = await ask_question(_req(True), current_user=_FakeUser())
        chunks = await _collect(resp)
    data = _data_lines(chunks)
    events = [json.loads(d) for d in data if d != "[DONE]"]
    assert any(e.get("type") == "error" and "boom" in e.get("error", "") for e in events)
    assert data[-1] == "[DONE]"


@pytest.mark.asyncio
async def test_nonstream_error_sets_error_field_and_source():
    cfg = {"api_key": None, "base_url": None, "model_name": None, "source": "none"}
    with _patched(cfg, _FakeLLM(raise_on_chat=True)):
        res = await ask_question(_req(False), current_user=_FakeUser())
    assert res["answer"] == ""
    assert "大模型回答生成异常" in res["error"]
    assert res["llm_config_source"] == "none"

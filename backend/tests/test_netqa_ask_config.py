"""回归（2026-11-03 真机）：教学实验页 /ask 必须用当前登录用户的模型配置。

曾经的 LLM() 无参构造只读 .env，且 LLM 默认不回落服务器 Key（BYOK 设计），
于是配置页「测试连通」通过（走 test-llm 端点、用请求内配置），
而 /ask 稳定报「尚未配置模型服务」——两条路径读配置的方式不一致。

修复后 /ask 经 resolve_netqa_llm_config（双端回退链：自有 → 课程教师默认 →
系统默认 → 无）取配置，再用 LLM.from_config 构造，与主问答链路同一模式。
自有配置非空时，回退链直接返回用户自有配置（source=user），行为与旧版一致。

说明：本测试聚焦「配置解析与传递」，因此 mock 掉检索 search（真实检索依赖
PostgreSQL 的 pg_ts_config，SQLite CI 上不可用），避免副作用掩盖被测量点。
"""

from unittest.mock import AsyncMock, patch

import pytest

from app.core.llm import LLM
from app.experimental.netqa.gen_eval import G3P_REQUIREMENTS
from app.experimental.netqa.router import AskRequest, SearchRequest, ask_question, execute_search


class _FakeUser:
    id = "ask-cfg-user"
    class_name = None


def _req() -> AskRequest:
    return AskRequest(query="什么是 TCP 三次握手", mode="full", top_k=2, max_context_tokens=800)


_EMPTY_RETRIEVAL = {
    "context": "",
    "context_chunks": [],
    "query_concepts": [],
    "scaffold_concepts": [],
    "graph_concepts": [],
    "concept_names": {},
    "contrast_pairs": [],
    "has_scaffold": False,
    "has_contrast": False,
    "tokens": 0,
}


def _fake_llm_factory(captured: dict):
    class _FakeLLM:
        def __init__(self, **kw):
            captured.update(kw)
            self.configured = True

        async def chat(self, messages, temperature=0.3):
            return "三次握手是……"

    return _FakeLLM


@pytest.mark.asyncio
async def test_ask_uses_current_user_llm_config():
    """/ask 必须把（回退链解析出的）当前用户配置交给 LLM.from_config。"""
    captured = {}
    user_cfg = {
        "api_key": "sk-user-key",
        "base_url": "https://api.stepfun.com/step_plan/v1",
        "model_name": "step-5-preview",
        "temperature": 0.7,
        "source": "user",
    }

    with patch("app.experimental.netqa.router.resolve_netqa_llm_config", return_value=user_cfg) as resolve_cfg, \
         patch("app.experimental.netqa.router.search", return_value=_EMPTY_RETRIEVAL), \
         patch("app.experimental.netqa.router.LLM") as llm_cls:
        llm_cls.from_config.side_effect = lambda cfg: _fake_llm_factory(captured)(
            api_key=cfg.get("api_key"),
            base_url=cfg.get("base_url"),
            model=cfg.get("model_name"),
        )
        result = await ask_question(_req(), current_user=_FakeUser())

    # 配置确系经回退链按当前用户解析
    resolve_cfg.assert_awaited_once()
    # 用户凭据被交给 LLM，而不是无参构造
    assert captured["api_key"] == "sk-user-key"
    assert captured["base_url"] == "https://api.stepfun.com/step_plan/v1"
    assert captured["model"] == "step-5-preview"
    assert llm_cls.called is False  # 不再使用无参 LLM()
    assert result["answer"] == "三次握手是……"
    assert result.get("error") is None
    assert result.get("llm_config_source") == "user"


@pytest.mark.asyncio
async def test_ask_without_config_reports_not_configured():
    """未保存任何配置（api_key=None）时给出可操作引导，而不是把空 key 发出去。"""
    with patch("app.experimental.netqa.router.resolve_netqa_llm_config") as resolve_cfg, \
         patch("app.experimental.netqa.router.search", return_value=_EMPTY_RETRIEVAL), \
         patch("app.experimental.netqa.router.LLM") as llm_cls:
        resolve_cfg.return_value = {
            "api_key": None,
            "base_url": None,
            "model_name": None,
            "source": "none",
        }
        # 真实 LLM.from_config 行为：key 为空时 configured=False
        llm_cls.from_config.side_effect = LLM.from_config
        result = await ask_question(_req(), current_user=_FakeUser())

    assert result["answer"] == ""
    assert "尚未配置模型服务" in (result.get("error") or "")


@pytest.mark.asyncio
async def test_ask_and_search_forward_v2_g3p_params():
    """在线问答与检索支持透传第8版 v2 语料、db 概念索引与 G3+ 支架解耦开关。"""
    captured_messages: list[dict] = []

    class _CaptureLLM:
        configured = True

        async def chat(self, messages, temperature=0.3):
            captured_messages.extend(messages)
            return "基于先修支架的解答"

    user_cfg = {
        "api_key": "sk-test",
        "base_url": "https://example.com/v1",
        "model_name": "test-model",
        "source": "user",
    }

    with patch("app.experimental.netqa.router.resolve_netqa_llm_config", return_value=user_cfg), \
         patch("app.experimental.netqa.router._persist_qa_log", new_callable=AsyncMock), \
         patch("app.experimental.netqa.router.search", new_callable=AsyncMock, return_value=_EMPTY_RETRIEVAL) as mock_search, \
         patch("app.experimental.netqa.router.LLM") as llm_cls:
        llm_cls.from_config.return_value = _CaptureLLM()
        req = AskRequest(
            query="HTTP/3 为什么基于 QUIC？",
            mode="full",
            source_type=None,
            corpus_version="netqa_v2_ed8",
            concept_index_source="db",
            include_weak_scaffold=True,
        )
        res = await ask_question(req, current_user=_FakeUser())

        mock_search.assert_awaited_once_with(
            "HTTP/3 为什么基于 QUIC？",
            mode="full",
            top_k=5,
            max_context_tokens=1500,
            source_type=None,
            corpus_version="netqa_v2_ed8",
            concept_index_source="db",
            include_weak_scaffold=True,
        )
        assert res["answer"] == "基于先修支架的解答"
        assert G3P_REQUIREMENTS in captured_messages[-1]["content"]

        mock_search.reset_mock()
        await execute_search(
            SearchRequest(
                query="SDN 数据平面与控制平面",
                mode="full",
                source_type=None,
                corpus_version="netqa_v2_ed8",
                concept_index_source="db",
                include_weak_scaffold=True,
            )
        )
        mock_search.assert_awaited_once_with(
            "SDN 数据平面与控制平面",
            mode="full",
            top_k=5,
            max_context_tokens=1500,
            source_type=None,
            corpus_version="netqa_v2_ed8",
            concept_index_source="db",
            include_weak_scaffold=True,
        )

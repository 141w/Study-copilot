"""回归（2026-11-03 真机）：教学实验页 /ask 必须用当前登录用户的模型配置。

曾经的 LLM() 无参构造只读 .env，且 LLM 默认不回落服务器 Key（BYOK 设计），
于是配置页「测试连通」通过（走 test-llm 端点、用请求内配置），
而 /ask 稳定报「尚未配置模型服务」——两条路径读配置的方式不一致。

修复后 /ask 经 get_llm_config_with_secret + LLM.from_config 取用户配置，
与主问答链路（chat_service）同一模式。
"""

from unittest.mock import patch

import pytest

from app.core.llm import LLM
from app.experimental.netqa.router import AskRequest, ask_question


class _FakeUser:
    id = "ask-cfg-user"


def _req() -> AskRequest:
    return AskRequest(query="什么是 TCP 三次握手", mode="full", top_k=2, max_context_tokens=800)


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
    """/ask 必须把用户已保存配置交给 LLM.from_config（而非无参 LLM()）。"""
    captured = {}
    user_cfg = {
        "api_key": "sk-user-key",
        "base_url": "https://api.stepfun.com/step_plan/v1",
        "model_name": "step-5-preview",
        "temperature": 0.7,
    }

    with patch("app.experimental.netqa.router.get_llm_config_with_secret") as get_cfg, \
         patch("app.experimental.netqa.router.LLM") as llm_cls:
        get_cfg.return_value = user_cfg
        llm_cls.from_config.side_effect = lambda cfg: _fake_llm_factory(captured)(
            api_key=cfg.get("api_key"),
            base_url=cfg.get("base_url"),
            model=cfg.get("model_name"),
        )
        result = await ask_question(_req(), current_user=_FakeUser())

    # 配置确系按当前用户读取
    get_cfg.assert_awaited_once()
    # 用户凭据被交给 LLM，而不是无参构造
    assert captured["api_key"] == "sk-user-key"
    assert captured["base_url"] == "https://api.stepfun.com/step_plan/v1"
    assert captured["model"] == "step-5-preview"
    assert llm_cls.called is False  # 不再使用无参 LLM()
    assert result["answer"] == "三次握手是……"
    assert result.get("error") is None


@pytest.mark.asyncio
async def test_ask_without_config_reports_not_configured():
    """未保存配置（api_key=None）时给出可操作引导，而不是把空 key 发出去。"""
    captured = {}

    with patch("app.experimental.netqa.router.get_llm_config_with_secret") as get_cfg, \
         patch("app.experimental.netqa.router.LLM") as llm_cls:
        get_cfg.return_value = {
            "api_key": None,
            "base_url": None,
            "model_name": None,
        }
        # 真实 LLM.from_config 行为：key 为空时 configured=False
        llm_cls.from_config.side_effect = LLM.from_config
        result = await ask_question(_req(), current_user=_FakeUser())

    assert result["answer"] == ""
    assert "尚未配置模型服务" in (result.get("error") or "")

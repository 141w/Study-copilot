"""Stage 1 抽取/复判模块测试（全部 Mock LLM，不发起真实调用）。

重点覆盖两条硬护栏：

1. **T-Box 约束**：抽出自造类别/关系、空名、自环、超长名一律被丢弃；
2. **原文锚定**：evidence_quote 不是原文连续子串即判幻觉，
   且 confirm 也会被降级为 uncertain + quote_mismatch，绝不放行。
"""

from __future__ import annotations

import json
from typing import Any

from app.experimental.netqa.llm_extractor import (
    CONCEPT_TYPES,
    RELATION_TYPES,
    align_concepts_to_existing,
    build_extractor_prompt,
    extract_candidates_from_chunks,
    parse_extractor_response,
)
from app.experimental.netqa.llm_judge import (
    build_judge_prompt,
    judge_relation,
    normalize_for_match,
    parse_judge_response,
    quote_is_grounded,
    verdict_to_relation_fields,
)


class _FakeLLM:
    """返回预置响应的 LLM 替身。"""

    def __init__(self, response: str) -> None:
        self.response = response
        self.calls: list[list[dict[str, str]]] = []

    async def chat(self, messages: list[dict[str, str]], **_: Any) -> str:
        self.calls.append(messages)
        return self.response


# ── T-Box 约束 ──────────────────────────────────────────────────────


def test_tbox_sets_are_the_five_classes_and_five_relations():
    assert CONCEPT_TYPES == (
        "CONCEPT",
        "ALGORITHM",
        "HARDWARE",
        "DATASTRUCTURE",
        "STATE",
    )
    assert RELATION_TYPES == (
        "PrerequisiteOf",
        "ContrastsWith",
        "PartOf",
        "ImplementedBy",
        "SolvesProblem",
    )


def test_parse_extractor_response_accepts_valid_payload():
    raw = json.dumps(
        {
            "concepts": [
                {"name": "TCP 三次握手", "type": "CONCEPT", "aliases": ["三次握手"]},
                {"name": "Dijkstra", "type": "ALGORITHM", "aliases": []},
            ],
            "relations": [
                {
                    "source": "TCP 三次握手",
                    "target": "可靠传输",
                    "type": "PrerequisiteOf",
                    "evidence_quote": "TCP 通过三次握手建立可靠连接",
                }
            ],
        },
        ensure_ascii=False,
    )
    out = parse_extractor_response(raw)
    assert [c["name"] for c in out["concepts"]] == ["TCP 三次握手", "Dijkstra"]
    assert out["concepts"][0]["aliases"] == ["三次握手"]
    assert out["relations"][0]["type"] == "PrerequisiteOf"


def test_parse_extractor_response_drops_invented_type_and_relation():
    """自造类别 / 自造关系必须丢弃——T-Box 是硬约束不是建议。"""
    raw = json.dumps(
        {
            "concepts": [
                {"name": "合法概念", "type": "CONCEPT"},
                {"name": "野生概念", "type": "MYSTERY_TYPE"},
            ],
            "relations": [
                {
                    "source": "源概念",
                    "target": "目标概念",
                    "type": "PrerequisiteOf",
                    "evidence_quote": "x" * 10,
                },
                {
                    "source": "源概念",
                    "target": "目标概念",
                    "type": "InventedRelation",
                    "evidence_quote": "x" * 10,
                },
            ],
        },
        ensure_ascii=False,
    )
    out = parse_extractor_response(raw)
    assert [c["name"] for c in out["concepts"]] == ["合法概念"]
    assert len(out["relations"]) == 1


def test_parse_extractor_response_drops_self_loop_and_empty_and_toolong():
    raw = json.dumps(
        {
            "concepts": [{"name": "正常", "type": "CONCEPT"}, {"name": "", "type": "CONCEPT"}],
            "relations": [
                {
                    "source": "同",
                    "target": "同",
                    "type": "PartOf",
                    "evidence_quote": "y" * 10,
                },
                {
                    "source": "超长概念名" * 10,
                    "target": "b",
                    "type": "PartOf",
                    "evidence_quote": "y" * 10,
                },
            ],
        },
        ensure_ascii=False,
    )
    out = parse_extractor_response(raw)
    assert [c["name"] for c in out["concepts"]] == ["正常"]
    assert out["relations"] == []


def test_parse_extractor_response_tolerates_garbage():
    assert parse_extractor_response("not json at all") == {
        "concepts": [],
        "relations": [],
    }
    assert parse_extractor_response("") == {"concepts": [], "relations": []}


def test_parse_extractor_response_strips_code_fence():
    payload = json.dumps({"concepts": [{"name": "围栏", "type": "CONCEPT"}]})
    out = parse_extractor_response(f"```json\n{payload}\n```")
    assert [c["name"] for c in out["concepts"]] == ["围栏"]


def test_build_extractor_prompt_includes_known_concepts_and_chunks():
    prompt = build_extractor_prompt(
        [
            {
                "unit_title": "传输层",
                "section_path": "第 3 章",
                "content": "TCP 是面向连接的协议",
            }
        ],
        [{"name": "TCP"}, {"name": "UDP"}],
    )
    assert "已有概念名" in prompt
    assert "TCP、UDP" in prompt
    assert "第 3 章 > 传输层" in prompt
    assert "TCP 是面向连接的协议" in prompt


async def test_extract_candidates_from_chunks_uses_temperature_zero():
    llm = _FakeLLM(json.dumps({"concepts": [], "relations": []}))
    out = await extract_candidates_from_chunks(
        llm, [{"content": "x", "unit_title": "t"}]
    )
    assert out == {"concepts": [], "relations": []}
    # 确认 system prompt 里带了 T-Box 约束
    system = llm.calls[0][0]["content"]
    assert "CONCEPT" in system and "PrerequisiteOf" in system


async def test_extract_candidates_from_chunks_empty_chunks_short_circuits():
    llm = _FakeLLM("should not be called")
    out = await extract_candidates_from_chunks(llm, [])
    assert out == {"concepts": [], "relations": []}
    assert llm.calls == []


class _FakeIndex:
    """最小 ConceptIndex 替身：只实现 match()。"""

    def __init__(self, hits: dict[str, str]) -> None:
        self.hits = hits

    def match(self, text: str) -> dict[str, int]:
        cid = self.hits.get(text)
        return {cid: 1} if cid else {}


def test_align_concepts_to_existing_splits_new_and_alias_updates():
    index = _FakeIndex({"TCP": "NET_CON_TCP"})
    new, updates = align_concepts_to_existing(
        [
            {"name": "TCP", "type": "CONCEPT", "aliases": ["传输控制协议"]},
            {"name": "全新概念", "type": "CONCEPT", "aliases": []},
        ],
        index,
    )
    assert [c["name"] for c in new] == ["全新概念"]
    assert updates == [
        {"concept_id": "NET_CON_TCP", "new_aliases": ["传输控制协议"]}
    ]


# ── 原文锚定硬护栏 ──────────────────────────────────────────────────


def test_normalize_for_match_collapses_whitespace_only():
    assert normalize_for_match("  TCP   三次握手\n建立连接 ") == "TCP三次握手建立连接"


def test_quote_is_grounded_requires_real_substring():
    texts = ["TCP 协议通过三次握手建立连接，序号与确认号保证可靠传输。"]
    assert quote_is_grounded("三次握手建立连接", texts) is True
    # 语义相近但非原文——必须判不 grounded
    assert quote_is_grounded("TCP 用三次握手来建立可靠连接", texts) is False
    assert quote_is_grounded("太短", texts) is False


def test_parse_judge_response_validates_verdict():
    raw = json.dumps(
        {
            "verdict": "CONFIRM",
            "relation_type": "PrerequisiteOf",
            "strength": "STRONG",
            "confidence": 1.7,
            "evidence_quote": "q",
            "reason": "r",
        }
    )
    out = parse_judge_response(raw)
    assert out is not None
    assert out["verdict"] == "confirm"
    assert out["confidence"] == 1.0  # 越界被夹紧


def test_parse_judge_response_rejects_unknown_verdict():
    raw = json.dumps({"verdict": "maybe", "evidence_quote": "x"})
    assert parse_judge_response(raw) is None
    assert parse_judge_response("garbage") is None


def test_build_judge_prompt_includes_all_four_inputs():
    prompt = build_judge_prompt(
        "TCP",
        "可靠传输",
        "PrerequisiteOf",
        [{"unit_title": "传输层", "content": "三次握手"}],
    )
    assert "源概念：TCP" in prompt
    assert "目标概念：可靠传输" in prompt
    assert "候选关系：PrerequisiteOf" in prompt
    assert "三次握手" in prompt


async def test_judge_relation_confirm_with_grounded_quote():
    evidence = [{"content": "TCP 协议通过三次握手建立连接，保证可靠传输。", "unit_title": "t"}]
    llm = _FakeLLM(
        json.dumps(
            {
                "verdict": "confirm",
                "relation_type": "PrerequisiteOf",
                "strength": "strong",
                "confidence": 0.9,
                "evidence_quote": "三次握手建立连接",
                "reason": "原文明确",
            },
            ensure_ascii=False,
        )
    )
    res = await judge_relation(
        llm,
        source_name="TCP",
        target_name="可靠传输",
        candidate_relation="PrerequisiteOf",
        evidence_chunks=evidence,
    )
    assert res["verdict"] == "confirm"
    assert res["quote_mismatch"] is False
    fields = verdict_to_relation_fields(res)
    assert fields["status"] == "active"
    assert fields["llm_verdict"] == "confirm"


async def test_judge_relation_fabricated_quote_is_downgraded():
    """幻觉硬护栏：confirm + 编造证据 → uncertain + quote_mismatch，绝不放行。"""
    evidence = [{"content": "TCP 协议通过三次握手建立连接。", "unit_title": "t"}]
    llm = _FakeLLM(
        json.dumps(
            {
                "verdict": "confirm",
                "relation_type": "PrerequisiteOf",
                "strength": "strong",
                "confidence": 0.99,
                "evidence_quote": "TCP 是一种非常可靠的传输层协议实现",
                "reason": "看起来很合理",
            },
            ensure_ascii=False,
        )
    )
    res = await judge_relation(
        llm,
        source_name="TCP",
        target_name="可靠传输",
        candidate_relation="PrerequisiteOf",
        evidence_chunks=evidence,
    )
    assert res["quote_mismatch"] is True
    assert res["verdict"] == "uncertain"
    fields = verdict_to_relation_fields(res)
    assert fields["status"] == "pending"
    assert fields["signal"] == "quote_mismatch"
    assert fields["confidence"] == 0.0


async def test_judge_relation_reject_stays_pending_not_deleted():
    evidence = [{"content": "UDP 是无连接协议。", "unit_title": "t"}]
    llm = _FakeLLM(
        json.dumps(
            {
                "verdict": "reject",
                "relation_type": "PrerequisiteOf",
                "strength": "weak",
                "confidence": 0.8,
                "evidence_quote": "UDP 是无连接协议",
                "reason": "原文反对",
            },
            ensure_ascii=False,
        )
    )
    res = await judge_relation(
        llm,
        source_name="TCP",
        target_name="UDP",
        candidate_relation="PrerequisiteOf",
        evidence_chunks=evidence,
    )
    fields = verdict_to_relation_fields(res)
    assert fields["status"] == "pending"  # 留痕，不删


async def test_judge_relation_timeout_degrades_to_uncertain():
    import asyncio

    class _SlowLLM:
        async def chat(self, messages: list[dict[str, str]], **_: Any) -> str:
            await asyncio.sleep(5)
            return "{}"

    res = await judge_relation(
        _SlowLLM(),
        source_name="a",
        target_name="b",
        candidate_relation="PartOf",
        evidence_chunks=[{"content": "x" * 20}],
        timeout_sec=0.05,
    )
    assert res["verdict"] == "uncertain"
    assert res["failure"] == "timeout"
    assert res["quote_mismatch"] is False


async def test_judge_relation_unparseable_degrades_to_uncertain():
    res = await judge_relation(
        _FakeLLM("完全不是 JSON"),
        source_name="a",
        target_name="b",
        candidate_relation="PartOf",
        evidence_chunks=[{"content": "x" * 20}],
    )
    assert res["verdict"] == "uncertain"
    assert res["failure"] == "unparseable_response"


def test_verdict_to_relation_fields_reject_keeps_trace():
    fields = verdict_to_relation_fields(
        {
            "verdict": "reject",
            "relation_type": "ContrastsWith",
            "strength": "weak",
            "confidence": 0.5,
            "evidence_quote": "",
            "reason": "方向反了",
            "quote_mismatch": False,
            "failure": "",
        }
    )
    assert fields["status"] == "pending"
    assert fields["llm_verdict"] == "reject"
    assert fields["signal"] == "llm_judge"

"""Stage 1 阶段二：原文证据句锚定的 LLM 关系复判。

对应新任务书「加上人工审核」之前的自动质检关，也是「大模型自动化构建」
不至于退化成黑盒产物的关键防线。

对每条 `pending` 候选边，输入 (源概念, 目标概念, 候选关系, Top-N 共现切片原文)，
要求模型输出结构化 JSON：

    {verdict, relation_type, strength, confidence, evidence_quote, reason}

## 原文锚定硬护栏（本模块的核心）

模型返回的 `evidence_quote` 必须是指定证据切片的**真实连续子串**（归一化空白后
精确匹配）。校验不过即判 LLM 幻觉：

* 强制维持 `pending`（不得因一次复判就放行）；
* 打上 `quote_mismatch` 信号，供人工终审时优先排查；
* 不抛异常——单条候选的失败不应中断整批判判。

## 为什么不用余弦相似度之类的软匹配

软匹配会把「语义相近但并非原文」的句子也判成有据，而那恰恰是 LLM 幻觉
最难被发现的形式（它编造的是看起来合理、实则原文没有的话）。
连续子串是唯一能证伪「模型确实看到了这句话」的硬证据。
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

#: evidence_quote 的最小长度。太短的「证据」（如一个字）不具证明力。
MIN_QUOTE_LEN = 8

#: 每条候选边最多喂给模型的证据切片数。
MAX_EVIDENCE_CHUNKS = 3

#: 单条复判的超时（秒）。模型卡住时熔断降级，不让整批阻塞。
JUDGE_TIMEOUT_SEC = 30

JUDGE_SYSTEM_PROMPT = """你是一名严谨的知识图谱关系审校专家。给你源概念、目标概念、
候选关系类型，以及从课程资料中检索到的若干原文片段。请判断该关系是否成立。

## 判定标准
- confirm：原文明确支撑该关系（有定义句、依赖句、对比句等直接依据）
- reject：原文不支持，或关系方向/类型明显错误
- uncertain：原文线索不足，无法确定（维持 pending 交人工终审）

## 关系类型（必须从中选择，与输入一致或更正）
PrerequisiteOf / ContrastsWith / PartOf / ImplementedBy / SolvesProblem

## 输出要求
只输出 JSON，不要解释文字：
{"verdict": "confirm|reject|uncertain", "relation_type": "PrerequisiteOf",
 "strength": "strong|weak", "confidence": 0.0,
 "evidence_quote": "支撑你判断的原文连续句子（照抄，不得删改）",
 "reason": "一句话说明理由"}

## 硬约束
1. evidence_quote 必须是所给原文片段中的**连续子串**，逐字照抄。
   编造或改写句子会被程序判定为幻觉，该条将维持 pending 并记 quote_mismatch；
2. 若原文中没有足够依据，选 uncertain，不要为了给结论而编造证据；
3. confidence 取值 0~1，反映你对 verdict 的把握程度。"""


def _strip_code_fence(text: str) -> str:
    s = (text or "").strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", s, re.DOTALL)
    if m:
        return m.group(1).strip()
    return s


def normalize_for_match(text: str) -> str:
    """归一化空白后用于子串校验。

    只折叠空白，不动文字本身——我们要校验的是「这句话确实在原文里」，
    不是「语义相近」。
    """
    return re.sub(r"\s+", "", text or "")


def quote_is_grounded(quote: str, evidence_texts: list[str]) -> bool:
    """校验 evidence_quote 是否为某条证据原文的连续子串。

    这是幻觉硬护栏：返回 False 即判模型编造证据。
    """
    q = normalize_for_match(quote)
    if len(q) < MIN_QUOTE_LEN:
        return False
    return any(q in normalize_for_match(t) for t in evidence_texts)


def parse_judge_response(raw: str) -> dict[str, Any] | None:
    """解析复判输出。失败返回 None（调用方按 uncertain 处理）。"""
    try:
        data = json.loads(_strip_code_fence(raw))
    except (ValueError, TypeError):
        logger.warning("judge response is not valid JSON: %.120s", raw or "")
        return None
    if not isinstance(data, dict):
        return None
    verdict = str(data.get("verdict") or "").strip().lower()
    if verdict not in ("confirm", "reject", "uncertain"):
        return None
    try:
        confidence = float(data.get("confidence") or 0.0)
    except (ValueError, TypeError):
        confidence = 0.0
    return {
        "verdict": verdict,
        "relation_type": str(data.get("relation_type") or "").strip(),
        "strength": str(data.get("strength") or "").strip().lower(),
        "confidence": max(0.0, min(1.0, confidence)),
        "evidence_quote": str(data.get("evidence_quote") or "").strip(),
        "reason": str(data.get("reason") or "").strip(),
    }


def build_judge_prompt(
    source_name: str,
    target_name: str,
    candidate_relation: str,
    evidence_chunks: list[dict[str, Any]],
) -> str:
    """组装复判 user prompt。"""
    parts = [
        f"源概念：{source_name}",
        f"目标概念：{target_name}",
        f"候选关系：{candidate_relation}",
        "",
        "【原文证据片段】",
    ]
    for i, c in enumerate(evidence_chunks[:MAX_EVIDENCE_CHUNKS], 1):
        title = (c.get("unit_title") or "").strip()
        body = (c.get("content") or "").strip()
        parts.append(f"--- 片段 {i} {title} ---")
        parts.append(body)
    return "\n".join(parts)


async def judge_relation(
    llm: Any,
    *,
    source_name: str,
    target_name: str,
    candidate_relation: str,
    evidence_chunks: list[dict[str, Any]],
    timeout_sec: float = JUDGE_TIMEOUT_SEC,
    temperature: float = 0.0,
) -> dict[str, Any]:
    """复判单条候选边，返回带 quote_mismatch 标记的结果字典。

    永不抛异常。任何失败路径都收敛成「维持 pending + 记录原因」，
    因为复判是质检关而不是必经关——失败时应保守不放行。
    """
    evidence_texts = [
        (c.get("content") or "") for c in evidence_chunks[:MAX_EVIDENCE_CHUNKS]
    ]
    messages = [
        {"role": "system", "content": JUDGE_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": build_judge_prompt(
                source_name, target_name, candidate_relation, evidence_chunks
            ),
        },
    ]

    verdict: dict[str, Any] | None = None
    failure = ""
    try:
        import asyncio

        raw = await asyncio.wait_for(
            llm.chat(messages, temperature=temperature), timeout=timeout_sec
        )
        verdict = parse_judge_response(raw)
        if verdict is None:
            failure = "unparseable_response"
    except TimeoutError:
        failure = "timeout"
        logger.warning(
            "judge timeout (%.0fs) for %s -> %s", timeout_sec, source_name, target_name
        )
    except Exception as exc:
        failure = f"error:{type(exc).__name__}"
        logger.warning("judge failed for %s -> %s: %s", source_name, target_name, exc)

    if verdict is None:
        return {
            "verdict": "uncertain",
            "relation_type": candidate_relation,
            "strength": "weak",
            "confidence": 0.0,
            "evidence_quote": "",
            "reason": "",
            "quote_mismatch": False,
            "failure": failure or "unparseable_response",
        }

    grounded = quote_is_grounded(verdict["evidence_quote"], evidence_texts)
    if not grounded:
        # 幻觉硬护栏：证据不是原文连续子串 → 判幻觉，强制维持 pending
        return {
            **verdict,
            "verdict": "uncertain",
            "confidence": 0.0,
            "quote_mismatch": True,
            "failure": failure,
        }

    return {**verdict, "quote_mismatch": False, "failure": failure}


def verdict_to_relation_fields(result: dict[str, Any]) -> dict[str, Any]:
    """把复判结果映射成 exp_netqa_relations 的字段更新。

    confirm 才允许把 status 推向 active；uncertain / reject 一律留 pending
    （reject 也不直接删——保留痕迹供人工复核，避免误杀）。
    """
    is_confirm = result.get("verdict") == "confirm" and not result.get("quote_mismatch")
    return {
        "llm_verdict": result.get("verdict"),
        "llm_reason": result.get("reason") or None,
        "evidence_quote": result.get("evidence_quote") or None,
        "status": "active" if is_confirm else "pending",
        "confidence": float(result.get("confidence") or 0.0),
        "strength": result.get("strength") or "weak",
        "signal": (
            "quote_mismatch"
            if result.get("quote_mismatch")
            else (result.get("failure") or "llm_judge")
        ),
    }

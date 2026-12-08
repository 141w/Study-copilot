"""问答结构化日志写入（T3 提问知识点分析 / S4 个人提问档案的数据源）。

/netqa/ask 每次调用（含纯大模型 G0 对比、流式与非流式）都必须在解答完成后
落一行 exp_netqa_qa_logs。本模块只做「把检索结果压成结构化字段 + 落库」，
不掺任何业务判断，便于 services/api 复用与单测。
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import ExpNetqaQaLog, User

logger = logging.getLogger(__name__)


def _dedup(seq: list[Any]) -> list[str]:
    out: list[str] = []
    for item in seq or []:
        if item is None:
            continue
        s = str(item)
        if s and s not in out:
            out.append(s)
    return out


async def record_qa(
    db: AsyncSession,
    *,
    user: User,
    query: str,
    mode: str,
    llm_only: bool,
    retrieval_res: dict[str, Any] | None = None,
    corpus_version: str | None = None,
    course_space_id: str | None = None,
    latency_ms: int = 0,
    entry_channel: str = "netqa_ask",
    ontology_profile: str | None = None,
    hit_chunk_count: int | None = None,
) -> ExpNetqaQaLog:
    """写入一条问答日志并返回该行。

    matched_concept_ids = 查询命中概念 ∪ 图扩展概念（去重）；
    scaffold_concept_ids = 先修支架命中的概念；
    has_contrast = 是否触发概念辨析对比矩阵。
    纯 LLM（llm_only）模式这三者均为空，但仍落库以计入「提问档案」总量。
    """
    res = retrieval_res or {}
    matched = _dedup(list(res.get("query_concepts") or []) + list(res.get("graph_concepts") or []))
    scaffold = _dedup(list(res.get("scaffold_concepts") or []))
    has_contrast = bool(res.get("has_contrast", False))

    row = ExpNetqaQaLog(
        id=str(uuid.uuid4()),
        user_id=user.id,
        course_space_id=course_space_id,
        class_name=getattr(user, "class_name", None),
        entry_channel=entry_channel,
        ontology_profile=ontology_profile,
        hit_chunk_count=hit_chunk_count,
        query=(query or "").strip(),
        mode=mode,
        llm_only=llm_only,
        corpus_version=corpus_version,
        matched_concept_ids=matched,
        scaffold_concept_ids=scaffold,
        has_contrast=has_contrast,
        latency_ms=max(0, int(latency_ms)),
    )
    try:
        db.add(row)
        await db.commit()
    except Exception as exc:  # 日志失败绝不能影响问答主链路
        logger.warning("exp_netqa_qa_logs 写入失败（已忽略）：%s", exc)
        try:
            await db.rollback()
        except Exception:
            pass
    return row

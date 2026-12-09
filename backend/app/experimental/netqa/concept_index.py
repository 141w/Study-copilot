"""动态概念索引：替代静态 seed_concepts.json 的 @lru_cache 死读。

新任务书 Stage 1「动态概念索引刷新契约」的落地模块。

原实现 `get_cached_concept_index()` 用 `@lru_cache` 缓存
`ConceptIndex.from_concepts(load_seed_concepts())`，而 `load_seed_concepts()`
只读仓库里的静态 `seed_concepts.json`。后果：

* LLM 增量抽取的新概念（即使人工终审通过转 active）也不会被实体链接看到；
* 概念/关系审核状态变更后，检索路径毫不知情；
* 想复现 v1 静态基准与想用 v2 动态概念，用的是同一份缓存，无法切换。

本模块的三条契约：

1. **默认仍走静态文件**（`source="file"`）：不传任何参数时行为与旧实现完全一致，
   保证 `--ontology-from-file netqa_ontology_v1` 的 100% 确定性复现；
2. **可选走库内 active 概念**（`source="db"`）：只加载 `status='active'` 的概念，
   pending / rejected 一律不进索引（pending 概念不得进入检索路径）；
3. **缓存可失效**：`invalidate_concept_index()` 在概念/关系审核状态变更后调用，
   下一次取索引时按当前 source 重新构建。索引按 source 分别缓存，
   两条路径互不污染。

DB 读取失败时自动回退到静态文件并记 warning——不让概念索引成为检索路径的单点故障
（与 Neo4j 缺失时回退 PostgreSQL 同一设计思路）。
"""

from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.experimental.netqa.ontology import Concept, ConceptIndex, load_seed_concepts

logger = logging.getLogger(__name__)

#: 索引来源。"file" = 静态 seed_concepts.json（v1 基准）；"db" = 库内 active 概念（v2）。
IndexSource = str

_index_cache: dict[IndexSource, ConceptIndex] = {}


def get_cached_concept_index(source: IndexSource = "file") -> ConceptIndex:
    """按来源返回缓存的 ConceptIndex。

    Args:
        source: "file" 读静态种子词表（默认，v1 基准复现）；
                "db" 读库内 status='active' 概念（v2 动态）。
    """
    cached = _index_cache.get(source)
    if cached is not None:
        return cached
    idx = ConceptIndex.from_concepts(load_seed_concepts())
    _index_cache[source] = idx
    return idx


def invalidate_concept_index(source: IndexSource | None = None) -> None:
    """让概念索引缓存失效。

    在概念或关系的审核状态发生变化后调用（人工终审通过/驳回、
    LLM 增量抽取落库、概念别名更新）。传 None 清空全部来源。
    """
    if source is None:
        _index_cache.clear()
    else:
        _index_cache.pop(source, None)


async def load_active_concepts(session: AsyncSession) -> list[Concept]:
    """从库内加载 status='active' 的概念。

    pending / rejected 一律排除——候选概念在人工终审前不得进入检索路径。
    """
    rows = (
        await session.execute(
            text(
                "SELECT id, name, concept_type, aliases, section_path "
                "FROM exp_netqa_concepts WHERE status = 'active'"
            )
        )
    ).mappings().all()
    concepts: list[Concept] = []
    for r in rows:
        aliases = r["aliases"] or []
        if isinstance(aliases, str):
            # 极端情况：JSON 列被写成字符串（历史数据或手工灌入）
            try:
                aliases = json.loads(aliases)
            except (ValueError, TypeError):
                aliases = []
        concepts.append(
            Concept(
                id=r["id"],
                name=r["name"],
                type=r["concept_type"],
                aliases=tuple(str(a) for a in aliases if a),
            )
        )
    return concepts


async def refresh_concept_index_from_db(session: AsyncSession) -> ConceptIndex:
    """用库内 active 概念重建 "db" 索引并写入缓存。

    失败时回退到静态文件索引并记 warning，保证检索路径可用。
    """
    try:
        concepts = await load_active_concepts(session)
    except Exception as exc:
        logger.warning("load active concepts failed, fallback to file index: %s", exc)
        return get_cached_concept_index("file")
    if not concepts:
        logger.warning("no active concepts in db, fallback to file index")
        return get_cached_concept_index("file")
    idx = ConceptIndex.from_concepts(concepts)
    _index_cache["db"] = idx
    return idx


async def get_concept_index_for_session(
    session: AsyncSession,
    source: IndexSource = "file",
) -> ConceptIndex:
    """带 session 的取索引入口：db 来源且缓存未命中时从库里加载。

    file 来源不需要 session，直接返回缓存（或首次构建）。
    """
    if source == "db":
        cached = _index_cache.get("db")
        if cached is None:
            return await refresh_concept_index_from_db(session)
        return cached
    return get_cached_concept_index("file")


def concept_index_stats(source: IndexSource = "file") -> dict[str, Any]:
    """索引概况（供 /status 与测试断言用）。"""
    idx = _index_cache.get(source)
    if idx is None:
        return {"source": source, "cached": False, "concepts": 0, "aliases": 0}
    return {
        "source": source,
        "cached": True,
        "concepts": len(idx.concepts),
        "aliases": len(idx.alias_map),
    }


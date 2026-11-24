from __future__ import annotations

from app.experimental.netqa.retrieval import _context_text


def test_table_row_chunk_gets_header_prepended():
    chunk = {
        "content": "| 802.11g | 2.4 GHz | 54 Mbit/s |",
        "metadata": {
            "table_header": "| 标准 | 频段 | 数据速率 |",
            "contains_table_header": False,
        },
    }
    assert _context_text(chunk) == (
        "| 标准 | 频段 | 数据速率 |\n| 802.11g | 2.4 GHz | 54 Mbit/s |"
    )


def test_header_chunk_is_not_prepended_twice():
    chunk = {
        "content": "| 标准 | 频段 |\n| --- | --- |\n| 802.11g | 2.4 GHz |",
        "metadata": {
            "table_header": "| 标准 | 频段 |",
            "contains_table_header": True,
        },
    }
    assert _context_text(chunk) == chunk["content"]


def test_non_table_chunk_is_unchanged():
    chunk = {"content": "普通文本", "metadata": {}}
    assert _context_text(chunk) == "普通文本"

import pytest

from app.experimental.netqa.retrieval import _build_or_tsquery, search


def test_build_or_tsquery_tokenizes_and_joins():
    q = "TCP 拥塞控制 与 流量控制 的 区别是什么"
    tsq = _build_or_tsquery(q)
    assert "|" in tsq
    assert "TCP" in tsq
    assert "拥塞控制" in tsq or "拥塞" in tsq


@pytest.mark.asyncio
async def test_search_modes_contract():
    # Test dense mode
    res_dense = await search("TCP 拥塞控制", mode="dense", top_k=2)
    assert "hits" in res_dense
    assert "context" in res_dense
    assert res_dense["mode"] == "dense"
    assert res_dense["has_scaffold"] is False

    # Test scaffold mode
    res_scaffold = await search("TCP 拥塞控制", mode="scaffold", top_k=2)
    assert res_scaffold["mode"] == "scaffold"
    assert res_scaffold["has_scaffold"] is True
    assert "【前置支架知识" in res_scaffold["context"]

    # Test contrast mode
    res_contrast = await search("比较 TCP 与 UDP 的主要区别", mode="contrast", top_k=2)
    assert res_contrast["mode"] == "contrast"
    assert res_contrast["has_contrast"] is True
    assert "【概念辨析对比矩阵】" in res_contrast["context"]


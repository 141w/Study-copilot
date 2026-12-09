from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.config import settings
from app.experimental.netqa.retrieval import _build_or_tsquery, _context_text, search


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


def test_build_or_tsquery_tokenizes_and_joins():
    q = "TCP 拥塞控制 与 流量控制 的 区别是什么"
    tsq = _build_or_tsquery(q)
    assert "|" in tsq
    assert "TCP" in tsq
    assert "拥塞控制" in tsq or "拥塞" in tsq


@pytest.mark.asyncio
@pytest.mark.skipif(
    settings.database_url.startswith("sqlite"),
    reason="requires PostgreSQL/pgvector integration data",
)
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


class _RecordingResult:
    def __init__(self, rows):
        self._rows = rows

    def mappings(self):
        return self

    def all(self):
        return self._rows


class _RecordingSession:
    def __init__(self):
        self.calls = []

    async def execute(self, statement, params=None):
        sql = str(statement)
        self.calls.append((sql, dict(params or {})))
        if (
            "WITH vector_matches" in sql
            or "1 - (c.embedding <=> CAST(:qvec AS vector)) AS score" in sql
            or "c.unit_ordinal = :ord" in sql
        ):
            rows = [
                {
                    "id": "hit-1",
                    "document_id": "allowed-doc",
                    "unit_type": "exam",
                    "unit_ordinal": 1,
                    "seq": 0,
                    "unit_title": "Exam",
                    "section_path": None,
                    "locator": {},
                    "content": "exam content",
                    "token_count": 2,
                    "metadata": {},
                    "score": 0.0164,
                }
            ]
        elif "FROM exp_netqa_relations" in sql:
            rows = [{"source_id": "prereq", "target_id": "target", "confidence": 1.0}]
        else:
            rows = []
        return _RecordingResult(rows)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("mode", "expansion_marker"),
    [
        ("dense", "c.unit_ordinal = :ord"),
        ("scaffold", "cc.concept_id = ANY(:scids)"),
        ("graph", "cc.concept_id = ANY(:gids)"),
    ],
)
async def test_document_filter_is_bound_in_expansion_queries(monkeypatch, mode, expansion_marker):
    session = _RecordingSession()
    concept_index = SimpleNamespace(match=lambda _query: {"target": 1}, concepts={})
    monkeypatch.setattr(
        "app.experimental.netqa.retrieval.get_concept_index_for_session",
        AsyncMock(return_value=concept_index),
    )
    monkeypatch.setattr(
        "app.experimental.netqa.retrieval.embedder.embed_query",
        AsyncMock(return_value=[0.1, 0.2]),
    )
    monkeypatch.setattr(
        "app.experimental.netqa.retrieval.embedder.count_tokens",
        lambda text: len(text.split()),
    )
    monkeypatch.setattr(
        "app.experimental.netqa.retrieval._get_fts_config",
        AsyncMock(return_value="simple"),
    )

    await search(
        "target concept",
        mode=mode,
        top_k=2,
        source_type=None,
        document_ids=["allowed-doc"],
        session=session,
    )

    filtered_calls = [(sql, params) for sql, params in session.calls if ":document_ids" in sql]
    assert any(expansion_marker in sql for sql, _params in filtered_calls)
    for sql, params in filtered_calls:
        assert params.get("document_ids") == ["allowed-doc"], sql

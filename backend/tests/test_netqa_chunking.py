from __future__ import annotations

from app.experimental.netqa.chunking import (
    ChunkConfig,
    PageAwareChunker,
    mark_subsumed_units,
    split_units_with_spans,
)


def _count(s: str) -> int:
    return len(s)


def _unit(text: str, ordinal: int = 1, unit_type: str = "slide") -> dict:
    return {
        "doc_id": "d1",
        "unit_type": unit_type,
        "ordinal": ordinal,
        "text": text,
        "title": f"t{ordinal}",
        "section_path": "第 1 章",
        "locator": {"slide": ordinal},
        "low_text": len(text) < 30,
    }


def test_spans_respect_max_and_newline_priority():
    text = "第一行短句\n第二行短句。第三句；第四句\n" + "很长的一句话" * 50
    spans = split_units_with_spans(text, max_tokens=40, count_tokens=_count)
    assert spans
    assert all(_count(text[s:e]) <= 40 for s, e in spans)
    # Newline boundary should keep the first two short lines separate or at least
    # produce slices that start at non-whitespace characters.
    assert all(not text[s].isspace() and not text[e - 1].isspace() for s, e in spans)


def test_chunker_coordinate_invariant_and_overlap():
    text = "\n".join([f"第{i}行：TCP 三次握手与拥塞控制。" for i in range(1, 30)])
    chunker = PageAwareChunker(
        ChunkConfig(max_tokens=80, overlap_tokens=8),
        count_tokens=_count,
    )
    chunks = chunker.chunk_units([_unit(text)])
    assert chunks
    for c in chunks:
        assert c["token_count"] <= 80
        assert text[c["unit_char_start"]:c["unit_char_end"]] == c["content"]
    # At least one adjacent pair inside the same unit should overlap.
    assert any(
        a["unit_ordinal"] == b["unit_ordinal"]
        and b["unit_char_start"] < a["unit_char_end"]
        for a, b in zip(chunks, chunks[1:])
    )


def test_chunker_does_not_cross_units():
    a = "A" * 120
    b = "B" * 120
    chunker = PageAwareChunker(ChunkConfig(max_tokens=50, overlap_tokens=5), count_tokens=_count)
    chunks = chunker.chunk_units([_unit(a, 1), _unit(b, 2)])
    assert {c["unit_ordinal"] for c in chunks} == {1, 2}
    assert all(set(c["content"]) <= {"A"} or set(c["content"]) <= {"B"} for c in chunks)


def test_exact_duplicate_and_subsumed_units():
    a = _unit("第一行\n第二行\n第三行", 1)
    b = _unit("第一行\n第二行\n第三行\n第四行", 2)
    mark_subsumed_units([a, b])
    assert a.get("subsumed_by") == "slide:2"

    chunker = PageAwareChunker(ChunkConfig(max_tokens=80, overlap_tokens=8), count_tokens=_count)
    same1 = _unit("完全相同的内容", 3)
    same2 = _unit("完全相同的内容", 4)
    chunks = chunker.chunk_units([same1, same2])
    assert chunks[0].get("duplicate_of") is None
    assert chunks[1].get("duplicate_of") == chunks[0]["id"]


def test_table_chunks_repeat_header_metadata_and_do_not_duplicate_rows():
    table = (
        "| 标准 | 频段 | 数据速率 |\n"
        "| --- | --- | --- |\n"
        + "\n".join(
            f"| 802.11{chr(97 + i)} | 2.4 GHz | 最高 {i + 1} Mbit/s |" for i in range(4)
        )
    )
    text = "9.1.2 物理层\n" + table
    chunker = PageAwareChunker(
        ChunkConfig(max_tokens=90, overlap_tokens=8),
        count_tokens=_count,
    )
    chunks = chunker.chunk_units([_unit(text)])
    assert chunks
    assert all(c["token_count"] <= 90 for c in chunks)
    assert all(c["content"] == text[c["unit_char_start"]:c["unit_char_end"]] for c in chunks)
    assert all(not c["content"].lstrip().startswith("| ---") for c in chunks)
    assert sum(bool(c["metadata"].get("contains_table_header")) for c in chunks) == 1

    data_rows: list[str] = []
    for c in chunks:
        if not c["metadata"].get("table"):
            continue
        assert c["metadata"]["table_header"].startswith("| 标准 | 频段 | 数据速率 |")
        # every table chunk has real row data, never a header-only chunk
        assert c["content"].strip() != c["metadata"]["table_header"]
        for line in c["content"].splitlines():
            if line.startswith("| 802.11"):
                data_rows.append(line)
    # Each data row appears exactly once across table chunks.
    assert len(data_rows) == 4
    assert len(set(data_rows)) == 4


def test_short_table_row_is_not_marked_low_text():
    text = "| A | B |\n| --- | --- |\n| 是 |"
    unit = _unit(text)
    unit["low_text"] = False
    chunker = PageAwareChunker(ChunkConfig(max_tokens=20, overlap_tokens=4), count_tokens=_count)
    chunks = chunker.chunk_units([unit])
    table_chunks = [c for c in chunks if c["metadata"].get("table")]
    assert table_chunks
    assert any(c["content"] == "| 是 |" for c in table_chunks)
    assert all(c["low_text"] is False for c in table_chunks)


def test_table_dedup_key_includes_header_identity():
    a = _unit("| A | B |\n| --- | --- |\n| x | 1 |", 1)
    b = _unit("| C | D |\n| --- | --- |\n| x | 1 |", 2)
    c = _unit("| A | B |\n| --- | --- |\n| x | 1 |", 3)
    chunker = PageAwareChunker(ChunkConfig(max_tokens=20, overlap_tokens=4), count_tokens=_count)
    chunks = chunker.chunk_units([a, b, c])
    rows = [x for x in chunks if x["metadata"].get("table") and x["content"] == "| x | 1 |"]
    assert len(rows) == 3
    # Same row under different headers is NOT a duplicate.
    assert rows[0]["duplicate_of"] is None
    assert rows[1]["duplicate_of"] is None
    # Same row under the same header IS a duplicate.
    assert rows[2]["duplicate_of"] == rows[0]["id"]

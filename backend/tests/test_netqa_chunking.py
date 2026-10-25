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

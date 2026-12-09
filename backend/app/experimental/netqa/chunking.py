"""Span-based chunking for NetQA source units.

Key invariants
--------------
* One chunk never crosses a source unit (slide / page / section / question).
* ``content == source_unit_text[unit_char_start:unit_char_end]`` exactly,
  including table row chunks (rows stay contiguous).
* Token cap comes from the embedding model (text2vec-base-chinese = 128), not a
  hard-coded 512. Overlap defaults to ~12.5% of the cap.
* Newlines are the first split boundary (PPTX bullets / OCR lines), then sentence
  punctuation, then comma/space, then a hard cut.
* Markdown tables are never split inside a row and never overlap rows. The table
  header is stored in ``metadata["table_header"]`` for every table chunk and is
  prepended at embedding/context-assembly time; only the first chunk of a table
  contains the header in ``content``. Header-only chunks are not emitted.
* No fuzzy de-duplication inside a unit: the overlap is intentional.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

from app.core.embedder import embedder

_SENT_RE = re.compile(r"[。！？；.!?;]")
_COMMA_RE = re.compile(r"[，,、；;：:\s]")
_TABLE_LINE_RE = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_SEP_RE = re.compile(r"^\s*\|(?:\s*:?-{3,}:?\s*\|)+\s*$")


def _norm(text: str) -> str:
    return " ".join((text or "").split())


def _lines(text: str) -> set[str]:
    return {_norm(x) for x in (text or "").splitlines() if _norm(x)}


def _trim_span(text: str, start: int, end: int) -> tuple[int, int]:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


def split_units_with_spans(
    text: str,
    *,
    max_tokens: int,
    count_tokens: Callable[[str], int],
) -> list[tuple[int, int]]:
    """Split text into spans, each guaranteed <= max_tokens."""
    text = text or ""
    if not text.strip():
        return []

    def hard_cut(start: int, end: int) -> list[tuple[int, int]]:
        out: list[tuple[int, int]] = []
        cur = start
        while cur < end:
            lo, hi = cur + 1, end
            best = cur + 1
            while lo <= hi:
                mid = (lo + hi) // 2
                if count_tokens(text[cur:mid]) <= max_tokens:
                    best = mid
                    lo = mid + 1
                else:
                    hi = mid - 1
            s, e = _trim_span(text, cur, best)
            if s < e:
                out.append((s, e))
            cur = best
        return out

    def split_span(start: int, end: int, depth: int) -> list[tuple[int, int]]:
        start, end = _trim_span(text, start, end)
        if start >= end:
            return []
        if count_tokens(text[start:end]) <= max_tokens:
            return [(start, end)]
        if depth == 0:
            line_parts = [(m.start(), m.end()) for m in re.finditer(r"\n+", text[start:end])]
            if line_parts:
                out: list[tuple[int, int]] = []
                cur = start
                for ps, pe in line_parts:
                    out.extend(split_span(cur, start + ps, 1))
                    cur = start + pe
                out.extend(split_span(cur, end, 1))
                return out
        if depth <= 1:
            sent_parts = [m for m in _SENT_RE.finditer(text, start, end)]
            if sent_parts:
                out = []
                cur = start
                for m in sent_parts:
                    out.extend(split_span(cur, m.end(), 2))
                    cur = m.end()
                out.extend(split_span(cur, end, 2))
                return out
        if depth <= 2:
            comma_parts = [m for m in _COMMA_RE.finditer(text, start, end)]
            if comma_parts:
                out = []
                cur = start
                for m in comma_parts:
                    out.extend(split_span(cur, m.end(), 3))
                    cur = m.end()
                out.extend(split_span(cur, end, 3))
                return out
        return hard_cut(start, end)

    return split_span(0, len(text), 0)


@dataclass(frozen=True)
class _TableBlock:
    start: int
    end: int
    header: str
    rows: tuple[tuple[int, int], ...]


def _find_table_blocks(text: str) -> list[_TableBlock]:
    """Find Markdown tables that have a header, separator and >=1 data row."""
    lines: list[tuple[int, int, str]] = []
    pos = 0
    for raw in text.splitlines(keepends=True):
        body = raw.rstrip("\r\n")
        lines.append((pos, pos + len(body), body))
        pos += len(raw)

    blocks: list[_TableBlock] = []
    i = 0
    while i < len(lines) - 1:
        start, _, header_line = lines[i]
        _, _, sep_line = lines[i + 1]
        if not (_TABLE_LINE_RE.match(header_line) and _TABLE_SEP_RE.match(sep_line)):
            i += 1
            continue
        j = i + 2
        rows: list[tuple[int, int]] = []
        while j < len(lines) and _TABLE_LINE_RE.match(lines[j][2]):
            # A line followed by a separator is the next table's header
            # (PowerPoint animation frames often repeat the whole table).
            if j + 1 < len(lines) and _TABLE_SEP_RE.match(lines[j + 1][2]):
                break
            rs, re_, row = lines[j]
            if re.sub(r"[\s|:-]", "", row):
                rows.append((rs, re_))
            j += 1
        if rows:
            blocks.append(
                _TableBlock(
                    start=start,
                    end=rows[-1][1],
                    header=header_line.strip(),
                    rows=tuple(rows),
                )
            )
        i = max(j, i + 1)
    return blocks


@dataclass
class ChunkConfig:
    max_tokens: int = 0
    overlap_tokens: int = 0
    min_chars: int = 20

    def __post_init__(self) -> None:
        if self.max_tokens <= 0:
            self.max_tokens = max(1, int(embedder.max_seq_length))
        if self.overlap_tokens <= 0:
            # ~12.5% of the model window; 16 for text2vec (128 tokens).
            self.overlap_tokens = max(1, self.max_tokens // 8)


@dataclass
class PageAwareChunker:
    config: ChunkConfig = field(default_factory=ChunkConfig)
    count_tokens: Callable[[str], int] = field(default=lambda s: embedder.count_tokens(s))

    def _content_hash(self, text: str) -> str:
        return hashlib.sha256(text.encode()).hexdigest()

    def _make_chunk(
        self,
        unit: dict[str, Any],
        text: str,
        start: int,
        end: int,
        seq: int,
        extra_metadata: dict[str, Any] | None = None,
        low_text: bool | None = None,
    ) -> dict[str, Any]:
        content = text[start:end]
        metadata = {
            "ocr": unit.get("ocr") or {},
            "tiny": len(content) < self.config.min_chars,
            "max_tokens": self.config.max_tokens,
            "overlap_tokens": self.config.overlap_tokens,
        }
        if extra_metadata:
            metadata.update(extra_metadata)
        return {
            "id": f"{unit['doc_id']}:{unit['unit_type']}:{unit['ordinal']}:{seq}",
            "doc_id": unit["doc_id"],
            "unit_type": unit["unit_type"],
            "unit_ordinal": unit["ordinal"],
            "seq": seq,
            "unit_title": unit.get("title") or "",
            "section_path": unit.get("section_path") or "",
            "locator": unit.get("locator") or {},
            "content": content,
            "token_count": self.count_tokens(content),
            "unit_char_start": start,
            "unit_char_end": end,
            "content_hash": self._content_hash(content),
            "low_text": (
                (bool(unit.get("low_text")) or len(content) < self.config.min_chars)
                if low_text is None
                else low_text
            ),
            "embedding": None,
            "duplicate_of": None,
            "subsumed_by": unit.get("subsumed_by"),
            "chunking_policy": "page_aware_v2",
            "metadata": metadata,
        }

    def _assemble_spans(
        self,
        unit: dict[str, Any],
        text: str,
        spans: list[tuple[int, int]],
        seq: int,
    ) -> tuple[list[dict[str, Any]], int]:
        """Greedily merge spans up to the token cap, with text overlap."""
        chunks: list[dict[str, Any]] = []
        i = 0
        while i < len(spans):
            start = spans[i][0]
            j = i
            end = spans[i][1]
            while j < len(spans):
                candidate_end = spans[j][1]
                if self.count_tokens(text[start:candidate_end]) > self.config.max_tokens:
                    break
                end = candidate_end
                j += 1
            chunks.append(self._make_chunk(unit, text, start, end, seq))
            seq += 1
            if j >= len(spans):
                break
            k = j - 1
            acc = 0
            while k > i:
                acc = self.count_tokens(text[spans[k][0]:spans[j - 1][1]])
                if acc >= self.config.overlap_tokens:
                    break
                k -= 1
            i = max(k, i + 1)
        return chunks, seq

    def _table_chunks(
        self,
        unit: dict[str, Any],
        text: str,
        block: _TableBlock,
        seq: int,
    ) -> list[dict[str, Any]]:
        """Chunk a table by rows; header is metadata, rows never overlap."""
        chunks: list[dict[str, Any]] = []

        def meta(contains_header: bool, row_count: int, row_start: int, row_end: int) -> dict:
            return {
                "table": True,
                "table_header": block.header,
                "contains_table_header": contains_header,
                "table_row_start": row_start,
                "table_row_end": row_end,
                "table_rows": row_count,
            }

        if self.count_tokens(text[block.start:block.end]) <= self.config.max_tokens:
            chunks.append(
                self._make_chunk(
                    unit,
                    text,
                    block.start,
                    block.end,
                    seq,
                    meta(True, len(block.rows), block.rows[0][0], block.rows[-1][1]),
                    low_text=bool(unit.get("low_text")),
                )
            )
            return chunks

        idx = 0
        first_rows: list[tuple[int, int]] = []
        while idx < len(block.rows):
            if self.count_tokens(text[block.start:block.rows[idx][1]]) > self.config.max_tokens:
                break
            first_rows.append(block.rows[idx])
            idx += 1
        if first_rows:
            chunks.append(
                self._make_chunk(
                    unit,
                    text,
                    block.start,
                    first_rows[-1][1],
                    seq,
                    meta(True, len(first_rows), first_rows[0][0], first_rows[-1][1]),
                    low_text=bool(unit.get("low_text")),
                )
            )
            seq += 1

        while idx < len(block.rows):
            row_start, row_end = block.rows[idx]
            if self.count_tokens(text[row_start:row_end]) > self.config.max_tokens:
                # A single row larger than the model window: split inside the row,
                # never across rows; every piece keeps the table header metadata.
                for s, e in split_units_with_spans(
                    text[row_start:row_end],
                    max_tokens=self.config.max_tokens,
                    count_tokens=self.count_tokens,
                ):
                    chunks.append(
                        self._make_chunk(
                            unit,
                            text,
                            row_start + s,
                            row_start + e,
                            seq,
                            meta(False, 1, row_start, row_end),
                            low_text=bool(unit.get("low_text")),
                        )
                    )
                    seq += 1
                idx += 1
                continue

            group_start = row_start
            group_end = row_end
            count = 1
            idx += 1
            while idx < len(block.rows):
                if self.count_tokens(text[group_start:block.rows[idx][1]]) > self.config.max_tokens:
                    break
                group_end = block.rows[idx][1]
                count += 1
                idx += 1
            chunks.append(
                self._make_chunk(
                    unit,
                    text,
                    group_start,
                    group_end,
                    seq,
                    meta(False, count, group_start, group_end),
                    low_text=bool(unit.get("low_text")),
                )
            )
            seq += 1
        return chunks

    def chunk_unit(self, unit: dict[str, Any]) -> list[dict[str, Any]]:
        text = unit.get("text") or ""
        if not text.strip():
            return []
        blocks = _find_table_blocks(text)
        if not blocks:
            spans = split_units_with_spans(
                text, max_tokens=self.config.max_tokens, count_tokens=self.count_tokens
            )
            text_chunks, _ = self._assemble_spans(unit, text, spans, 0)
            return text_chunks

        chunks: list[dict[str, Any]] = []
        seq = 0
        cursor = 0
        for block in blocks:
            if cursor < block.start:
                rel = split_units_with_spans(
                    text[cursor:block.start],
                    max_tokens=self.config.max_tokens,
                    count_tokens=self.count_tokens,
                )
                spans = [(s + cursor, e + cursor) for s, e in rel]
                part, seq = self._assemble_spans(unit, text, spans, seq)
                chunks.extend(part)
            part = self._table_chunks(unit, text, block, seq)
            chunks.extend(part)
            seq += len(part)
            cursor = block.end
        if cursor < len(text):
            rel = split_units_with_spans(
                text[cursor:],
                max_tokens=self.config.max_tokens,
                count_tokens=self.count_tokens,
            )
            spans = [(s + cursor, e + cursor) for s, e in rel]
            part, seq = self._assemble_spans(unit, text, spans, seq)
            chunks.extend(part)
        return chunks

    def chunk_units(self, units: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
        all_chunks: list[dict[str, Any]] = []
        for unit in units:
            all_chunks.extend(self.chunk_unit(unit))
        return deduplicate_chunks(all_chunks)


def mark_subsumed_units(units: list[dict[str, Any]]) -> None:
    """Mark animation-increment units (N is a true subset of N+1).

    Only continuous units (slide/page/section) are considered; questions are
    intentionally excluded because adjacent question numbers are unrelated.
    """
    for prev, curr in zip(units, units[1:]):
        if prev.get("unit_type") not in ("slide", "page", "section"):
            continue
        if curr.get("unit_type") != prev.get("unit_type"):
            continue
        if prev.get("section_path") != curr.get("section_path"):
            continue
        a, b = _lines(prev.get("text", "")), _lines(curr.get("text", ""))
        if not a or not b:
            continue
        la, lb = len(prev.get("text") or ""), len(curr.get("text") or "")
        if lb <= 0 or la / lb < 0.7:
            continue
        if a < b:
            prev["subsumed_by"] = f"{curr['unit_type']}:{curr['ordinal']}"


def _dedup_key(chunk: dict[str, Any]) -> str:
    """Content-only for prose; table rows also include their header identity.

    Two identical row strings under different table headers are NOT duplicates:
    the header is what makes the row meaningful, and it is prepended at context
    assembly time.
    """
    metadata = chunk.get("metadata") or {}
    if metadata.get("table"):
        header = metadata.get("table_header") or ""
        return hashlib.sha256(f"{header}\n{chunk['content']}".encode()).hexdigest()
    return str(chunk["content_hash"])


def deduplicate_chunks(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Exact hash de-dup across units; copy unit-level subsumption markers."""
    first_by_key: dict[str, str] = {}
    for chunk in chunks:
        key = _dedup_key(chunk)
        if key in first_by_key:
            chunk["duplicate_of"] = first_by_key[key]
            chunk["embedding"] = None
        else:
            first_by_key[key] = chunk["id"]
        if chunk.get("subsumed_by"):
            chunk["embedding"] = None
    return chunks

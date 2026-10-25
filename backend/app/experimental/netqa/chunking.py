"""Span-based chunking for NetQA source units.

Key invariants
--------------
* One chunk never crosses a source unit (slide / page / section / question).
* ``content == source_unit_text[unit_char_start:unit_char_end]`` exactly.
* Token cap comes from the embedding model (text2vec-base-chinese = 128), not a
  hard-coded 512. Overlap defaults to ~12.5% of the cap.
* Newlines are the first split boundary (PPTX bullets / OCR lines), then sentence
  punctuation, then comma/space, then a hard cut.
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
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def chunk_unit(self, unit: dict[str, Any]) -> list[dict[str, Any]]:
        text = unit.get("text") or ""
        spans = split_units_with_spans(
            text, max_tokens=self.config.max_tokens, count_tokens=self.count_tokens
        )
        if not spans:
            return []

        chunks: list[dict[str, Any]] = []
        i = 0
        seq = 0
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
            s, e = start, end
            content = text[s:e]
            chunks.append(
                {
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
                    "unit_char_start": s,
                    "unit_char_end": e,
                    "content_hash": self._content_hash(content),
                    "low_text": bool(unit.get("low_text"))
                    or len(content) < self.config.min_chars,
                    "embedding": None,
                    "duplicate_of": None,
                    "subsumed_by": unit.get("subsumed_by"),
                    "chunking_policy": "page_aware_v1",
                    "metadata": {
                        "ocr": unit.get("ocr") or {},
                        "tiny": len(content) < self.config.min_chars,
                        "max_tokens": self.config.max_tokens,
                        "overlap_tokens": self.config.overlap_tokens,
                    },
                }
            )
            seq += 1
            # Overlap: walk back within [i, j) to about overlap_tokens.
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


def deduplicate_chunks(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Exact hash de-dup across units; copy unit-level subsumption markers."""
    first_by_hash: dict[str, str] = {}
    for chunk in chunks:
        h = chunk["content_hash"]
        if h in first_by_hash:
            chunk["duplicate_of"] = first_by_hash[h]
            chunk["embedding"] = None
        else:
            first_by_hash[h] = chunk["id"]
        if chunk.get("subsumed_by"):
            chunk["embedding"] = None
    return chunks

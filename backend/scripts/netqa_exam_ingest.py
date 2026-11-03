"""Parse the 408 exam compilation into answer-isolated question records.

The source is a Markdown compilation grouped by syllabus chapter:
``### 2026 · 第 47 题（综合，9 分）``.  Answers / reference answers are kept in
separate fields; ``content`` contains only stem + options (or a comprehensive
question's shared stem + sub-questions), so answer text can never be embedded
or retrieved.

Usage (from backend/)::

    PYTHONPATH=. python3 scripts/netqa_exam_ingest.py \
        --source ../graduation-design/netqa_corpus/03-真题/408计算机网络真题分类精编（2016–2026）.md \
        --out ../graduation-design/netqa_corpus/_derived/netqa_exam_v1
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
import statistics
import uuid
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from sqlalchemy import delete, text

from app.core.embedder import embedder
from app.db.database import AsyncSessionLocal
from app.experimental.netqa.chunking import ChunkConfig, PageAwareChunker, deduplicate_chunks
from app.experimental.netqa.models import ExpNetqaDocument, ExpNetqaUnit

HEADING_RE = re.compile(
    r"^###\s+(\d{4})\s*·\s*第\s*(\d+)\s*题（(单选|综合)[，,]\s*(\d+)\s*分）\s*$"
)
OPTION_RE = re.compile(r"^\s*-\s*([A-D])[.、]\s*(.+?)\s*$")
SUBQ_RE = re.compile(r"^（(\d+)）\s*(.*)$")
MCQ_ANSWER_RE = re.compile(r"^\*\*答案\s*[：:]\s*([A-D])\s*\*\*\s*(.*)$")
ANY_ANSWER_RE = re.compile(r"^\*\*(答案|参考答案[^*]*)\*\*\s*[：:]\s*(.*)$")
TOPIC_RE = re.compile(r"^\*\*考点\*\*\s*[：:]\s*(.+)$")
FIGURE_WORDS = ("缺图", "未附", "对照原卷", "图中", "拓扑图", "时序图", "波形")


def _qtype(raw: str) -> str:
    return "mcq" if raw == "单选" else "comp"


def _split_topics(raw: str) -> list[str]:
    return [x.strip() for x in re.split(r"[、，,]", raw) if x.strip()]


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _norm(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def _parse_block(
    *,
    year: int,
    qno: int,
    qtype: str,
    score: int,
    chapter: str,
    lines: list[str],
) -> dict[str, Any]:
    topics: list[str] = []
    notes: list[str] = []
    stem_lines: list[str] = []
    options: dict[str, str] = {}
    answer_letter: str | None = None
    answer_text = ""
    answer_note = ""
    answer_started = False

    for raw in lines:
        line = raw.strip()
        if not line or line == "---":
            continue
        topic = TOPIC_RE.match(line)
        if topic:
            topics = _split_topics(topic.group(1))
            continue
        if line.startswith(">"):
            notes.append(line.lstrip(">").strip())
            continue
        if answer_started:
            answer_text = f"{answer_text}\n{line}".strip()
            continue
        if qtype == "mcq":
            m = MCQ_ANSWER_RE.match(line)
            if m:
                answer_letter = m.group(1)
                answer_note = m.group(2).strip().strip("（）() ")
                answer_text = answer_letter
                answer_started = True
                continue
        m = ANY_ANSWER_RE.match(line)
        if m:
            answer_text = m.group(2).strip()
            answer_started = True
            continue
        opt = OPTION_RE.match(line)
        if opt:
            options[opt.group(1)] = opt.group(2).strip()
            continue
        stem_lines.append(line)

    if qtype == "mcq":
        clean_notes: list[str] = []
        for note in notes:
            idx = note.find("答案")
            if idx < 0:
                clean_notes.append(note)
                continue
            sep = max(note.rfind("。", 0, idx), note.rfind("；", 0, idx))
            prefix = note[: sep + 1].strip() if sep >= 0 else ""
            hint = note[sep + 1 :].strip() if sep >= 0 else note
            if prefix:
                clean_notes.append(prefix)
            answer_note = f"{answer_note} {hint}".strip()
        notes = clean_notes

    if qtype == "comp" and answer_text and any(
        marker in answer_text for marker in ("未附答案", "无答案", "需对照原卷完成")
    ):
        # The compilation records the absence of an answer as prose; do not
        # mistake that sentence for an answer.
        notes.append(answer_text)
        answer_text = ""

    stem = "\n".join(stem_lines).strip()
    if qtype == "mcq" and options:
        content = stem + "\n" + "\n".join(
            f"- {letter}. {options[letter]}" for letter in sorted(options)
        )
    else:
        content = stem

    subquestions: list[dict[str, Any]] = []
    shared_stem = stem
    if qtype == "comp":
        intro: list[str] = []
        current_no: str | None = None
        current_lines: list[str] = []
        for line in stem.splitlines():
            m = SUBQ_RE.match(line.strip())
            if m:
                if current_no is not None:
                    subquestions.append(
                        {"no": int(current_no), "text": "\n".join(current_lines).strip()}
                    )
                elif intro:
                    shared_stem = "\n".join(intro).strip()
                current_no = m.group(1)
                current_lines = [m.group(2)] if m.group(2).strip() else []
            elif current_no is None:
                intro.append(line)
            else:
                current_lines.append(line)
        if current_no is not None:
            subquestions.append(
                {"no": int(current_no), "text": "\n".join(current_lines).strip()}
            )
        if not subquestions:
            shared_stem = stem
        elif not intro:
            shared_stem = ""

    flags: list[str] = []
    if qtype == "mcq" and len(options) < 4:
        flags.append("options_incomplete")
    if not answer_text:
        flags.append("no_answer")
    if any(w in note for note in notes for w in FIGURE_WORDS):
        flags.append("figure_dependent")
    if year == 2016 and qtype == "mcq":
        flags.append("answer_transcribed")
    if any("补全" in note for note in notes):
        flags.append("stem_reconstructed")

    title_topic = topics[0] if topics else ("综合应用题" if qtype == "comp" else "选择题")
    return {
        "id": f"exam:{year}:{qno}:{qtype}",
        "doc_id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"netqa:exam:408:{year}")),
        "source_type": "exam",
        "unit_type": "question",
        "ordinal": qno,
        "year": year,
        "qno": qno,
        "qtype": qtype,
        "score": score,
        "chapter": chapter,
        "section_path": chapter,
        "locator": {"year": year, "qno": qno, "qtype": qtype},
        "title": f"{year} 第 {qno} 题 · {title_topic}",
        "unit_title": f"{year} 第 {qno} 题 · {title_topic}",
        "topics": topics,
        "content": content,
        "text": content,
        "shared_stem": shared_stem,
        "subquestions": subquestions,
        "options": options,
        "answer": answer_text,
        "answer_letter": answer_letter,
        "answer_note": answer_note,
        "analysis": answer_text if qtype == "comp" else answer_note,
        "notes": notes,
        "flags": flags,
        "low_text": False,
        "content_hash": _sha(content),
        "metadata": {
            "topics": topics,
            "options": options,
            "subquestions": subquestions,
            "notes": notes,
            "flags": flags,
            "score": score,
            "chapter": chapter,
        },
    }


def parse_exam_markdown(text: str, *, source: str = "") -> list[dict[str, Any]]:
    """Parse the whole compilation, preserving file order."""
    questions: list[dict[str, Any]] = []
    chapter = ""
    current: dict[str, Any] | None = None

    def flush() -> None:
        nonlocal current
        if current is None:
            return
        questions.append(
            _parse_block(
                year=current["year"],
                qno=current["qno"],
                qtype=current["qtype"],
                score=current["score"],
                chapter=current["chapter"],
                lines=current["lines"],
            )
        )
        current = None

    for raw in text.splitlines():
        line = raw.rstrip()
        if line.startswith("## "):
            flush()
            chapter = line[3:].strip()
            continue
        m = HEADING_RE.match(line)
        if m:
            flush()
            year, qno, raw_type, score = m.groups()
            current = {
                "year": int(year),
                "qno": int(qno),
                "qtype": _qtype(raw_type),
                "score": int(score),
                "chapter": chapter,
                "lines": [],
            }
            continue
        if current is not None:
            current["lines"].append(line)
    flush()

    for q in questions:
        q["source"] = source
        q["corpus_version"] = "netqa_exam_v1"
    return questions


def validate_questions(questions: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(questions)
    counts = Counter(q["qtype"] for q in questions)
    option_hist = Counter(len(q["options"]) for q in questions if q["qtype"] == "mcq")
    missing_options = [q["id"] for q in questions if "options_incomplete" in q["flags"]]
    no_answer = [q["id"] for q in questions if "no_answer" in q["flags"]]
    figure_dependent = [q["id"] for q in questions if "figure_dependent" in q["flags"]]
    answered = [q for q in questions if q["answer"].strip()]
    leaks = []
    for q in questions:
        content = q["content"]
        if "**答案" in content or "参考答案" in content:
            leaks.append(q["id"])
        elif q["qtype"] == "mcq" and q["answer_note"]:
            if _norm(q["answer_note"]) in _norm(content):
                leaks.append(q["id"])
    unique_keys = {(q["year"], q["qno"]) for q in questions}
    comp_without_subq = [
        q["id"] for q in questions if q["qtype"] == "comp" and not q["subquestions"]
    ]
    comp_without_shared = [
        q["id"] for q in questions if q["qtype"] == "comp" and not q["shared_stem"]
    ]
    answer_not_in_options = [
        q["id"]
        for q in questions
        if q["qtype"] == "mcq" and q["options"] and q["answer_letter"] not in q["options"]
    ]
    lengths = [len(q["content"]) for q in questions]
    per_year = Counter(q["year"] for q in questions)
    per_chapter = Counter(q["chapter"] for q in questions)
    return {
        "questions": total,
        "mcq": counts["mcq"],
        "comp": counts["comp"],
        "unique_year_qno": len(unique_keys),
        "answered": len(answered),
        "no_answer": no_answer,
        "missing_options": missing_options,
        "option_count_histogram": dict(sorted(option_hist.items())),
        "answer_marker_leaks": leaks,
        "answer_not_in_options": answer_not_in_options,
        "figure_dependent": figure_dependent,
        "comp_without_subquestions": comp_without_subq,
        "comp_without_shared_stem": comp_without_shared,
        "per_year": dict(sorted(per_year.items())),
        "per_chapter": dict(per_chapter),
        "content_chars": {
            "min": min(lengths) if lengths else 0,
            "median": int(statistics.median(lengths)) if lengths else 0,
            "max": max(lengths) if lengths else 0,
        },
    }


def build_documents_units_chunks(
    questions: list[dict[str, Any]],
    *,
    source_name: str,
    source_sha: str,
    version: str = "netqa_exam_v1",
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Turn parsed questions into exp_netqa document/unit/chunk records."""
    chunker = PageAwareChunker(ChunkConfig())
    docs: dict[str, dict[str, Any]] = {}
    units: list[dict[str, Any]] = []
    chunks: list[dict[str, Any]] = []

    for q in questions:
        did = q["doc_id"]
        doc = docs.setdefault(
            did,
            {
                "id": did,
                "user_id": "netqa_corpus",
                "filename": source_name,
                "source_type": "exam",
                "corpus_version": version,
                "file_sha256": source_sha,
                "page_count": 0,
                "char_count": 0,
                "status": "ready",
            },
        )
        doc["page_count"] += 1
        doc["char_count"] += len(q["content"])

        unit = {
            "doc_id": did,
            "unit_type": "question",
            "ordinal": q["qno"],
            "text": q["content"],
            "title": q["title"],
            "section_path": q["section_path"],
            "locator": q["locator"],
            "low_text": False,
            "subsumed_by": None,
            "answer": q["answer"],
            "analysis": q["analysis"],
            "metadata": {
                "year": q["year"],
                "qno": q["qno"],
                "qtype": q["qtype"],
                "score": q["score"],
                "topics": q["topics"],
                "flags": q["flags"],
                "notes": q["notes"],
                "options": q["options"],
                "shared_stem": q["shared_stem"],
                "subquestions": q["subquestions"],
            },
        }
        units.append(unit)

        header_parts = [q["section_path"], q["title"], *q["topics"]]
        header = " | ".join(dict.fromkeys(x for x in header_parts if x))[:512]
        qchunks = chunker.chunk_unit(unit)
        for c in qchunks:
            c["context_header"] = header
            c["document_id"] = did
            c["metadata"] = {
                **(c.get("metadata") or {}),
                "question": True,
                "year": q["year"],
                "qno": q["qno"],
                "qtype": q["qtype"],
                "score": q["score"],
                "topics": q["topics"],
                "flags": q["flags"],
            }
        chunks.extend(qchunks)

    return list(docs.values()), units, deduplicate_chunks(chunks)


def build_stats(
    questions: list[dict[str, Any]],
    documents: list[dict[str, Any]],
    units: list[dict[str, Any]],
    chunks: list[dict[str, Any]],
    base_stats: dict[str, Any],
) -> dict[str, Any]:
    unit_text = {(u["doc_id"], u["ordinal"]): u["text"] for u in units}
    coord_failures = sum(
        c["content"] != unit_text.get((c["doc_id"], c["unit_ordinal"]), "")[
            c["unit_char_start"]:c["unit_char_end"]
        ]
        for c in chunks
    )
    max_token_failures = sum(c["token_count"] > ChunkConfig().max_tokens for c in chunks)
    answer_marker_leaks = [
        c["id"] for c in chunks if "**答案" in c["content"] or "参考答案" in c["content"]
    ]
    embedded_candidates = sum(
        1
        for c in chunks
        if not c.get("low_text")
        and not c.get("duplicate_of")
        and not c.get("subsumed_by")
    )
    token_counts = [c["token_count"] for c in chunks]
    per_year = Counter(q["year"] for q in questions)
    return {
        **base_stats,
        "documents": len(documents),
        "units": len(units),
        "chunks": len(chunks),
        "embedded_candidates": embedded_candidates,
        "coordinate_invariant_failures": coord_failures,
        "max_token_failures": max_token_failures,
        "answer_marker_leaks_in_chunks": answer_marker_leaks,
        "token_count_min": min(token_counts) if token_counts else 0,
        "token_count_median": int(statistics.median(token_counts)) if token_counts else 0,
        "token_count_max": max(token_counts) if token_counts else 0,
        "per_year": dict(sorted(per_year.items())),
    }


async def write_db(
    documents: list[dict[str, Any]],
    units: list[dict[str, Any]],
    chunks: list[dict[str, Any]],
    version: str,
) -> None:
    retrievable = [
        c
        for c in chunks
        if not c.get("low_text")
        and not c.get("duplicate_of")
        and not c.get("subsumed_by")
    ]
    for i in range(0, len(retrievable), 64):
        batch = retrievable[i:i + 64]
        texts = [f"{c['context_header']}\n{c['content']}" for c in batch]
        embs = await embedder.embed_texts(texts)
        for c, emb in zip(batch, embs):
            c["embedding"] = emb.tolist()

    chunk_sql = text(
        """
        INSERT INTO exp_netqa_chunks (
            id, document_id, unit_type, unit_ordinal, seq,
            unit_title, section_path, locator, context_header, content,
            token_count, unit_char_start, unit_char_end, content_hash,
            embedding, low_text, duplicate_of, subsumed_by,
            chunking_policy, metadata, created_at
        ) VALUES (
            :id, :document_id, :unit_type, :unit_ordinal, :seq,
            :unit_title, :section_path, CAST(:locator AS jsonb), :context_header, :content,
            :token_count, :unit_char_start, :unit_char_end, :content_hash,
            CAST(:embedding AS vector), :low_text, :duplicate_of, :subsumed_by,
            :chunking_policy, CAST(:metadata AS jsonb), NOW()
        )
        """
    )
    rows = []
    for c in chunks:
        emb = c.get("embedding")
        emb_text = None
        if emb is not None:
            emb_text = "[" + ",".join(str(float(x)) for x in emb) + "]"
        rows.append(
            {
                "id": c["id"],
                "document_id": c["doc_id"],
                "unit_type": c["unit_type"],
                "unit_ordinal": c["unit_ordinal"],
                "seq": c["seq"],
                "unit_title": c.get("unit_title") or None,
                "section_path": c.get("section_path") or None,
                "locator": json.dumps(c.get("locator") or {}, ensure_ascii=False),
                "context_header": c.get("context_header") or None,
                "content": c["content"],
                "token_count": c["token_count"],
                "unit_char_start": c["unit_char_start"],
                "unit_char_end": c["unit_char_end"],
                "content_hash": c["content_hash"],
                "embedding": emb_text,
                "low_text": bool(c.get("low_text")),
                "duplicate_of": c.get("duplicate_of"),
                "subsumed_by": c.get("subsumed_by"),
                "chunking_policy": c["chunking_policy"],
                "metadata": json.dumps(c.get("metadata") or {}, ensure_ascii=False),
            }
        )

    async with AsyncSessionLocal() as session:
        async with session.begin():
            for d in documents:
                await session.execute(
                    delete(ExpNetqaDocument).where(ExpNetqaDocument.id == d["id"])
                )
            session.add_all(
                [
                    ExpNetqaDocument(
                        id=d["id"],
                        user_id=d["user_id"],
                        filename=d["filename"],
                        source_type=d["source_type"],
                        corpus_version=version,
                        file_sha256=d["file_sha256"],
                        page_count=d["page_count"],
                        char_count=d["char_count"],
                        status=d["status"],
                    )
                    for d in documents
                ]
            )
            await session.flush()
            session.add_all(
                [
                    ExpNetqaUnit(
                        document_id=u["doc_id"],
                        unit_type=u["unit_type"],
                        ordinal=u["ordinal"],
                        text=u["text"],
                        text_hash=_sha(u["text"]),
                        unit_title=(u.get("title") or None),
                        section_path=(u.get("section_path") or None),
                        locator=u.get("locator") or {},
                        low_text=bool(u.get("low_text")),
                        char_count=len(u.get("text") or ""),
                        metadata_=u.get("metadata") or {},
                        answer=u.get("answer") or None,
                        analysis=u.get("analysis") or None,
                    )
                    for u in units
                ]
            )
            await session.flush()
            if rows:
                await session.execute(chunk_sql, rows)


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False, sort_keys=True) for r in rows) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--version", default="netqa_exam_v1")
    ap.add_argument("--write-db", action="store_true")
    args = ap.parse_args()

    source = Path(args.source)
    out = Path(args.out)
    text = source.read_text(encoding="utf-8")
    questions = parse_exam_markdown(text, source=source.name)
    for q in questions:
        q["corpus_version"] = args.version

    documents, units, chunks = build_documents_units_chunks(
        questions,
        source_name=source.name,
        source_sha=_sha(text),
        version=args.version,
    )
    stats = build_stats(questions, documents, units, chunks, validate_questions(questions))

    out.mkdir(parents=True, exist_ok=True)
    questions_path = out / "questions.jsonl"
    units_path = out / "units.jsonl"
    chunks_path = out / "chunks.jsonl"
    _write_jsonl(questions_path, questions)
    _write_jsonl(units_path, units)
    _write_jsonl(chunks_path, chunks)

    stats["source"] = source.name
    stats["source_sha256"] = _sha(text)
    stats["questions_sha256"] = _sha(questions_path.read_text("utf-8"))
    stats["units_sha256"] = _sha(units_path.read_text("utf-8"))
    stats["chunks_sha256"] = _sha(chunks_path.read_text("utf-8"))
    (out / "stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    if args.write_db:
        asyncio.run(write_db(documents, units, chunks, args.version))
        print("db: written")

    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

"""NetQA corpus ingestion: PPTX → units → span chunks → artifacts (+ optional DB).

Usage (from backend/):

    # 课件（既有路径，PPTX）
    PYTHONPATH=. python3 scripts/netqa_ingest.py \
        --corpus ../graduation-design/netqa_corpus/02-课件 \
        --out ../graduation-design/netqa_corpus/_derived/netqa_v1 \
        --ocr --write-db

    # v2 五源：教学大纲 / 教材核心章 / 在线资源（2026-11-25 新增多源分支）
    PYTHONPATH=. python3 scripts/netqa_ingest.py \
        --corpus ../graduation-design/netqa_corpus/00-教学大纲 \
        --out ../graduation-design/netqa_corpus/_derived/netqa_v2 \
        --source-type syllabus --version netqa_v2 --write-db

`--source-type` 决定非 PPTX 文件如何解析（syllabus | textbook | online）；
不传则保持旧行为——只收 .pptx 且 source_type=slides，v1 基线复现不受影响。

`--include-pptx` 可在同一次入库里同时收课件与多源文档（混合语料批）。

The script is deterministic: files sorted by name, units sorted by page, chunks
sorted by (unit_ordinal, seq), JSON keys sorted. OCR is cached by image hash.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import json
import statistics
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]

from app.core.embedder import embedder
from app.core.pptx_extract import extract_pptx_units
from app.experimental.netqa.chunking import (
    ChunkConfig,
    PageAwareChunker,
    mark_subsumed_units,
)
from app.experimental.netqa.document_sources import (
    EXTENSION_SOURCE_MAP,
    SUPPORTED_SOURCE_TYPES,
    build_documents_for_sources,
    detect_source_type,
)
from app.experimental.netqa.models import ExpNetqaDocument, ExpNetqaUnit
from app.experimental.netqa.ocr import VisionOCR

USER_ID = "netqa_corpus"

#: 非 PPTX 的源类型 → 该批文件的 unit_type。
#: 统一为 "section"：retrieval.py 的 CONTINUOUS_UNITS 对 slide/page/section
#: 一视同仁，用 section 可直接复用邻域扩展，无需改检索端。
MULTI_SOURCE_UNIT_TYPE = "section"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def discover_source_files(
    corpus: Path,
    source_type: str | None,
    *,
    include_pptx: bool = False,
) -> list[tuple[Path, str]]:
    """列出待入库文件及其 source_type。

    旧行为（source_type=None 且 include_pptx=False）：只收 .pptx，
    source_type 记为 "slides"——v1 基线复现路径，一行不变。

    新行为：
    * source_type 给定 → 收该源支持的扩展名（syllabus/textbook/online）；
    * include_pptx=True → 同时收 .pptx（混合批，课件 + 新源一起入库）。
    """
    pptx_files = sorted(p for p in corpus.rglob("*") if p.suffix.lower() == ".pptx")
    if source_type is None and not include_pptx:
        return [(p, "slides") for p in pptx_files]

    allowed = {
        suffix
        for suffix, st in EXTENSION_SOURCE_MAP.items()
        if source_type is None or st == source_type
    }
    # 官方教学大纲常以 PDF 提供；显式 source_type 时放行 .pdf（detect_source_type 以 hint 优先）
    if source_type == "syllabus":
        allowed.add(".pdf")
    files: list[tuple[Path, str]] = []
    if include_pptx or source_type is None:
        files.extend((p, "slides") for p in pptx_files)
    for p in sorted(corpus.rglob("*")):
        if not p.is_file():
            continue
        if p.suffix.lower() not in allowed:
            continue
        files.append((p, detect_source_type(p, source_type)))
    # 同一次入库里同一文件只出现一次（pptx 已按 slides 收过）
    seen: set[Path] = set()
    unique: list[tuple[Path, str]] = []
    for path, st in files:
        if path in seen:
            continue
        seen.add(path)
        unique.append((path, st))
    return unique


def doc_id_for(filename: str, digest: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"netqa:{filename}:{digest}"))


def pct(values: list[int], p: float) -> int:
    if not values:
        return 0
    values = sorted(values)
    idx = min(len(values) - 1, max(0, int(round((len(values) - 1) * p))))
    return values[idx]


class _OcrWithOverrides:
    """Manual OCR corrections keyed by image sha256 (e.g. terminal screenshots)."""

    def __init__(self, base: VisionOCR, overrides: dict[str, str]) -> None:
        self.base = base
        self.overrides = overrides
        self.engine = base.engine

    def __call__(self, blob: bytes, ext: str = "png") -> dict[str, Any]:
        key = hashlib.sha256(blob).hexdigest()
        text = self.overrides.get(key)
        if text:
            return {
                "text": text,
                "confidence": 1.0,
                "engine": "manual-override",
                "lines": text.splitlines(),
                "trusted": True,
            }
        return self.base(blob, ext)


def make_page_filter(profile: str | None, page_offset: int = 0):
    """返回 PDF 物理页过滤器：profile='ed8' 时按 ed8_ingest_config 跳过前置页/附录A/B/尾页。

    收到的 physical_page 为 1-based；换算 book_page = physical_page - page_offset。
    """
    if profile != "ed8":
        return None
    from app.experimental.netqa import ed8_ingest_config as ed8

    def _skip(physical_page: int) -> bool:
        return ed8.should_skip_for_main(physical_page - page_offset)

    return _skip


def resolve_profile_version(profile: str | None, version: str) -> str:
    """profile=ed8 且调用方未显式改 version（仍是默认 netqa_v1）时，升为 netqa_v2_ed8。"""
    if profile == "ed8" and version == "netqa_v1":
        return "netqa_v2_ed8"
    return version


def build_units(
    files: list[tuple[Path, str]],
    ocr: Any | None,
    ocr_threshold: int,
    page_filter: Any = None,
    max_pages: int | None = 60,
    qa_isolation: bool = False,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (documents, units, chunks).

    Args:
        files: (路径, source_type) 列表。slides 走 PPTX 专用解析（含 OCR）；
            syllabus/textbook/online 走 document_sources 多源解析。
    """
    documents: list[dict[str, Any]] = []
    all_units: list[dict[str, Any]] = []
    all_chunks: list[dict[str, Any]] = []
    chunker = PageAwareChunker(ChunkConfig())

    # 先把多源文件（非 slides）统一解析成同构 units，再与 PPTX 路径合并，
    # 这样切块/入库逻辑只有一份。
    multi = [(p, st) for p, st in files if st != "slides"]
    if multi:
        m_docs, m_units = build_documents_for_sources(
            multi,
            user_id=USER_ID,
            version="",
            doc_id_fn=doc_id_for,
            sha256_file_fn=sha256_file,
            page_filter=page_filter,
            max_pages=max_pages,
            qa_isolation=qa_isolation,
        )
        documents.extend(m_docs)
        # 多源 units 也要过切块器与面包屑注入，与 PPTX 路径完全同构
        mark_subsumed_units(m_units)
        m_chunks = chunker.chunk_units(m_units)
        # unit ordinal → source_type，用于把源类别带到 chunk metadata
        # （chunk_units 不复制 unit 上的自定义键，检索侧统计要用）
        st_by_unit = {
            (u["doc_id"], u["unit_type"], u["ordinal"]): u.get("source_type") or ""
            for u in m_units
        }
        for c in m_chunks:
            parts: list[str] = []
            for x in (c.get("section_path"), c.get("unit_title")):
                if x and x not in parts:
                    parts.append(x)
            c["context_header"] = " | ".join(parts)[:512]
            c["metadata"] = {
                **(c.get("metadata") or {}),
                "native_chars": len(c.get("content") or ""),
                "source_type": st_by_unit.get(
                    (c["doc_id"], c["unit_type"], c["unit_ordinal"]), ""
                ),
            }
        all_units.extend(m_units)
        all_chunks.extend(m_chunks)

    for path, source_type in files:
        if source_type != "slides":
            continue  # 多源已在上面批量处理
        digest = sha256_file(path)
        did = doc_id_for(path.name, digest)
        raw_units = extract_pptx_units(
            path,
            ocr_fn=ocr,
            ocr_native_threshold=ocr_threshold,
        )
        units: list[dict[str, Any]] = []
        for u in raw_units:
            units.append(
                {
                    **u,
                    "doc_id": did,
                    "unit_type": "slide",
                    "ordinal": u["page"],
                    "locator": {"slide": u["page"]},
                }
            )
        mark_subsumed_units(units)
        chunks = chunker.chunk_units(units)
        native_by_ordinal = {u["ordinal"]: (u.get("native_text") or "") for u in units}
        for c in chunks:
            parts: list[str] = []
            for x in (c.get("section_path"), c.get("unit_title")):
                if x and x not in parts:
                    parts.append(x)
            table_header = (c.get("metadata") or {}).get("table_header")
            if table_header and table_header not in parts:
                parts.append(table_header)
            c["context_header"] = " | ".join(parts)[:512]
            c["document_id"] = did
            c["metadata"] = {
                **(c.get("metadata") or {}),
                "native_chars": len(native_by_ordinal.get(c["unit_ordinal"], "")),
            }
        native_chars = sum(len(u.get("native_text") or "") for u in units)
        final_chars = sum(len(u.get("text") or "") for u in units)
        cjk = sum(
            1
            for u in units
            for ch in (u.get("text") or "")
            if "\u4e00" <= ch <= "\u9fff"
        )
        documents.append(
            {
                "id": did,
                "user_id": USER_ID,
                "filename": path.name,
                "source_type": "slides",
                "corpus_version": "",
                "file_sha256": digest,
                "page_count": len(units),
                "char_count": final_chars,
                "status": "ready",
                "native_chars": native_chars,
                "cjk": cjk,
                "low_text": sum(1 for u in units if u.get("low_text")),
                "images": sum(len(u.get("images") or []) for u in units),
                "ocr_pages": sum(1 for u in units if (u.get("ocr") or {}).get("image_count")),
                "ocr_chars": sum(int((u.get("ocr") or {}).get("text_chars") or 0) for u in units),
            }
        )
        all_units.extend(units)
        all_chunks.extend(chunks)

    all_units.sort(key=lambda u: (u["doc_id"], u["unit_type"], u["ordinal"]))
    all_chunks.sort(key=lambda c: (c["doc_id"], c["unit_type"], c["unit_ordinal"], c["seq"]))
    return documents, all_units, all_chunks


def write_artifacts(
    out: Path,
    version: str,
    documents: list[dict[str, Any]],
    units: list[dict[str, Any]],
    chunks: list[dict[str, Any]],
    corpus_hash: str,
    ocr_threshold: int,
    ocr_engine: str,
    max_tokens: int,
    overlap_tokens: int,
) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=True)
    manifest_path = out / "manifest.csv"
    with manifest_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "filename",
                "file_sha256",
                "slides",
                "native_chars",
                "final_chars",
                "cjk",
                "low_text",
                "images",
                "ocr_pages",
                "ocr_chars",
                "chunks",
                "max_tokens",
            ]
        )
        for d in documents:
            dchunks = [c for c in chunks if c["doc_id"] == d["id"]]
            w.writerow(
                [
                    d["filename"],
                    d["file_sha256"],
                    d["page_count"],
                    d["native_chars"],
                    d["char_count"],
                    d["cjk"],
                    d["low_text"],
                    d["images"],
                    d["ocr_pages"],
                    d["ocr_chars"],
                    len(dchunks),
                    max((c["token_count"] for c in dchunks), default=0),
                ]
            )

    units_path = out / "units.jsonl"
    with units_path.open("w", encoding="utf-8") as f:
        for u in units:
            row = {k: v for k, v in u.items() if k not in ("images",)}
            row["images"] = [
                {k: v for k, v in img.items() if k != "blob"} for img in (u.get("images") or [])
            ]
            f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")

    chunks_path = out / "chunks.jsonl"
    with chunks_path.open("w", encoding="utf-8") as f:
        for c in chunks:
            row = {k: v for k, v in c.items() if k != "embedding"}
            f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")

    chunk_lens = [len(c["content"]) for c in chunks]
    token_counts = [c["token_count"] for c in chunks]
    invariant_bad = 0
    unit_by_key = {
        (u["doc_id"], u["unit_type"], u["ordinal"]): u for u in units
    }
    for c in chunks:
        unit = unit_by_key.get((c["doc_id"], c["unit_type"], c["unit_ordinal"]))
        if unit is None or unit["text"][c["unit_char_start"]:c["unit_char_end"]] != c["content"]:
            invariant_bad += 1
    distinct_units = {(c["doc_id"], c["unit_type"], c["unit_ordinal"]) for c in chunks}
    stats: dict[str, Any] = {
        "corpus_version": version,
        "generated_at": datetime.now(UTC).isoformat(),
        "corpus_hash": corpus_hash,
        "files": len(documents),
        "units": len(units),
        "chunks": len(chunks),
        "distinct_units": len(distinct_units),
        "tokenizer": "shibing624/text2vec-base-chinese",
        "max_tokens": max_tokens,
        "overlap_tokens": overlap_tokens,
        "chunk_chars": {
            "min": min(chunk_lens) if chunk_lens else 0,
            "p25": pct(chunk_lens, 0.25),
            "median": int(statistics.median(chunk_lens)) if chunk_lens else 0,
            "p75": pct(chunk_lens, 0.75),
            "p95": pct(chunk_lens, 0.95),
            "max": max(chunk_lens) if chunk_lens else 0,
        },
        "token_counts": {
            "min": min(token_counts) if token_counts else 0,
            "median": int(statistics.median(token_counts)) if token_counts else 0,
            "max": max(token_counts) if token_counts else 0,
        },
        "duplicate_chunks": sum(1 for c in chunks if c.get("duplicate_of")),
        "subsumed_chunks": sum(1 for c in chunks if c.get("subsumed_by")),
        "low_text_units": sum(1 for u in units if u.get("low_text")),
        "native_low_text_units": sum(1 for u in units if u.get("native_low_text")),
        "ocr_pages": sum(1 for u in units if (u.get("ocr") or {}).get("image_count")),
        "ocr_images": sum((u.get("ocr") or {}).get("image_count", 0) for u in units),
        "ocr_chars": sum(int((u.get("ocr") or {}).get("text_chars") or 0) for u in units),
        "ocr_engine": ocr_engine,
        "ocr_threshold_native_chars": ocr_threshold,
        "coordinate_invariant_failures": invariant_bad,
        "max_token_failures": sum(1 for t in token_counts if t > max_tokens),
        "per_file": [
            {
                "filename": d["filename"],
                "slides": d["page_count"],
                "final_chars": d["char_count"],
                "chunks": sum(1 for c in chunks if c["doc_id"] == d["id"]),
            }
            for d in documents
        ],
    }
    (out / "stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    config = {
        "corpus_version": version,
        "corpus_hash": corpus_hash,
        "source": "graduation-design/netqa_corpus/02-课件",
        "chunking": {
            "policy": "page_aware_v2",
            "unit_type": "slide",
            "tokenizer": "shibing624/text2vec-base-chinese",
            "max_tokens": max_tokens,
            "overlap_tokens": overlap_tokens,
            "split_priority": ["newline", "sentence", "comma", "hard_cut"],
            "tables": {
                "atomic_when_fits": True,
                "header_in_metadata": True,
                "row_overlap": 0,
            },
        },
        "ocr": {
            "enabled": ocr_engine != "none",
            "engine": ocr_engine,
            "threshold_native_chars": ocr_threshold,
            "min_confidence": 0.3,
            "languages": ["zh-Hans", "en-US"],
        },
        "retrieval": {
            "top_k": 5,
            "window_expansion": {
                "enabled": True,
                "radius": 1,
                "unit_types": ["slide", "page", "section"],
                "question_window": 0,
                "same_section_only": True,
                "fallback_same_document": True,
                "max_tokens": 1500,
            },
            "order": "ordinal_asc",
        },
    }
    (out / "chunk_config.yaml").write_text(
        yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    stats["units_sha256"] = sha256_text(units_path.read_text("utf-8"))
    stats["chunks_sha256"] = sha256_text(chunks_path.read_text("utf-8"))
    (out / "stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return stats


async def write_db(
    documents: list[dict[str, Any]],
    units: list[dict[str, Any]],
    chunks: list[dict[str, Any]],
    version: str,
) -> None:
    from sqlalchemy import delete, text

    from app.db.database import AsyncSessionLocal

    # Embeddings are CPU work; compute them before opening the DB transaction so
    # a model failure cannot leave a half-deleted corpus.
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

    # One transaction: delete old docs (FK cascade), insert docs, units, chunks.
    # Any failure rolls the whole re-ingestion back instead of leaving a half state.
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
                        text_hash=sha256_text(u["text"]),
                        unit_title=(u.get("title") or None),
                        section_path=(u.get("section_path") or None),
                        locator=u.get("locator") or {},
                        low_text=bool(u.get("low_text")),
                        char_count=len(u.get("text") or ""),
                        answer=u.get("answer"),
                        analysis=u.get("analysis"),
                        metadata_={
                            "native_chars": len(u.get("native_text") or ""),
                            "native_low_text": bool(u.get("native_low_text")),
                            "ocr": u.get("ocr") or {},
                            "images": [
                                {k: v for k, v in img.items() if k != "blob"}
                                for img in (u.get("images") or [])
                            ],
                        },
                    )
                    for u in units
                ]
            )
            await session.flush()

            if rows:
                await session.execute(chunk_sql, rows)


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--version", default="netqa_v1")
    ap.add_argument("--ocr", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--ocr-threshold", type=int, default=60)
    ap.add_argument("--ocr-overrides", default=None, help="JSON: {image_sha256: corrected_text}")
    ap.add_argument("--write-db", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument(
        "--source-type",
        default=None,
        choices=[None, *SUPPORTED_SOURCE_TYPES],
        help=(
            "非 PPTX 源的类别：syllabus(教学大纲) | textbook(教材核心章) | "
            "online(在线资源)。不传则保持旧行为（只收 .pptx，source_type=slides）"
        ),
    )
    ap.add_argument(
        "--include-pptx",
        action="store_true",
        help="同时收 .pptx 课件（混合批：课件 + 指定新源一起入库）",
    )
    ap.add_argument(
        "--profile",
        default=None,
        choices=[None, "ed8"],
        help="入库档案：ed8 = 按 ed8_ingest_config 跳过前置页/附录A答案/附录B/尾页，并自动升级语料版本",
    )
    ap.add_argument(
        "--page-offset",
        type=int,
        default=0,
        help="PDF 物理页(1-based) 与书页的偏移：book_page = physical_page - offset（ed8 用）",
    )
    ap.add_argument(
        "--qa-isolation",
        action="store_true",
        help="释疑/习题：题干入 content、解答隔离入 answer（不参与检索）",
    )
    args = ap.parse_args()

    # profile=ed8：自动升级语料版本（未显式改 --version 时）
    args.version = resolve_profile_version(args.profile, args.version)
    page_filter = make_page_filter(args.profile, args.page_offset)
    # ed8 正书需覆盖第 1-9 章（远超默认 60 页），取消页数上限
    profile_max_pages = None if args.profile == "ed8" else 60

    corpus = Path(args.corpus)
    files = discover_source_files(
        corpus, args.source_type, include_pptx=args.include_pptx
    )
    if args.limit:
        files = files[: args.limit]
    if not files:
        detail = f" with source-type={args.source_type}" if args.source_type else ""
        raise SystemExit(f"no supported files in {corpus}{detail}")

    ocr: Any | None = VisionOCR() if args.ocr else None
    if ocr is not None and not ocr.available():
        ocr = None
    override_arg = args.ocr_overrides
    if not override_arg:
        # Convention: <out>/../ocr_overrides.json (i.e. _derived/ocr_overrides.json)
        candidate = Path(args.out).parent / "ocr_overrides.json"
        if candidate.exists():
            override_arg = str(candidate)
    if ocr is not None and override_arg:
        data = json.loads(Path(override_arg).read_text(encoding="utf-8"))
        ocr = _OcrWithOverrides(ocr, {str(k): str(v) for k, v in data.items()})
    documents, units, chunks = build_units(
        files, ocr, args.ocr_threshold,
        page_filter=page_filter, max_pages=profile_max_pages, qa_isolation=args.qa_isolation,
    )
    corpus_hash = sha256_text(
        "\n".join(f"{d['filename']}:{d['file_sha256']}" for d in documents)
    )
    for d in documents:
        d["corpus_version"] = args.version

    max_tokens = ChunkConfig().max_tokens
    overlap_tokens = ChunkConfig().overlap_tokens
    stats = write_artifacts(
        Path(args.out),
        args.version,
        documents,
        units,
        chunks,
        corpus_hash,
        args.ocr_threshold,
        ocr.engine if ocr else "none",
        max_tokens,
        overlap_tokens,
    )
    print(json.dumps({k: stats[k] for k in (
        "files", "units", "chunks", "distinct_units", "max_tokens",
        "duplicate_chunks", "subsumed_chunks", "low_text_units",
        "ocr_pages", "ocr_images", "ocr_chars",
        "coordinate_invariant_failures", "max_token_failures",
        "chunks_sha256",
    )}, ensure_ascii=False, indent=2))

    if args.write_db:
        await write_db(documents, units, chunks, args.version)
        print("db: written")


if __name__ == "__main__":
    asyncio.run(main())

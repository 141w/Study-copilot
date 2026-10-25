"""PPTX extraction with visual reading order, table Markdown and image inventory.

This module is shared by the legacy ``PPTXParser`` (behind
``settings.pptx_parser_v2``) and the NetQA experimental ingestion path.

Design goals
------------
1. Recurse into group shapes (the legacy parser only walked top-level shapes).
2. Order text blocks by their absolute bounding box (row clustering, then left to
   right), instead of PPTX XML creation order.
3. Convert tables to Markdown rows so column semantics survive chunking.
4. Keep slide title / chapter / section path for breadcrumb injection.
5. Return an image inventory (hash + size) so OCR can run outside the parser.
6. Never run OCR here: the caller passes an ``ocr_fn`` if it wants OCR. This keeps
   the core parser free of Vision/PyObjC dependencies.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

OcrFn = Callable[[bytes, str], dict[str, Any]]

# Text-length thresholds are deliberately named: native "low text" (before OCR)
# and effective "not retrievable" (after OCR) are different concepts.
NATIVE_LOW_TEXT_CHARS = 30
LOW_TEXT_CHARS = 20

_CHAPTER_RE = re.compile(r"第\s*0*(\d{1,2})\s*章")
_SECTION_RE = re.compile(r"^\s*(\d+(?:\.\d+){1,3})\s+\S")
_PAGE_NO_RE = re.compile(r"^\s*\d{1,3}\s*$")
_HEADER_RE = re.compile(
    r"^\s*(谢希仁\s*编著|计算机网络\s*[（(]\s*第\s*7\s*版\s*[)）])\s*$"
)
_OCR_EXT = {"png", "jpg", "jpeg", "bmp", "tif", "tiff", "gif", "webp"}
_DOMAIN_RE = re.compile(
    r"(TCP|UDP|IP|HTTP|HTTPS|DNS|ARP|ICMP|PING|ping|tracert|RTT|TTL|bytes|Reply|"
    r"hops|route|host|server|client|packet|protocol|network|cable|copper|twisted|"
    r"coax|fiber|Ethernet|Wi-Fi|WLAN)",
    re.I,
)


def _emu(v: Any) -> int:
    try:
        return int(v or 0)
    except Exception:
        return 0


def _xfrm(group: Any) -> tuple[tuple[int, int], tuple[int, int]] | None:
    """Return ((chOffX, chOffY), (chExtX, chExtY)) for a group shape."""
    try:
        grp = group._element.grpSpPr
        xfrm = grp.xfrm
        if xfrm is None or xfrm.chOff is None or xfrm.chExt is None:
            return None
        return (
            (_emu(xfrm.chOff.x), _emu(xfrm.chOff.y)),
            (_emu(xfrm.chExt.cx), _emu(xfrm.chExt.cy)),
        )
    except Exception:
        return None


def _abs_box(
    shape: Any,
    parent_abs: tuple[int, int, int, int] | None,
    parent_ch: tuple[int, int, int, int] | None,
) -> tuple[int, int, int, int]:
    left, top = _emu(shape.left), _emu(shape.top)
    width, height = _emu(shape.width), _emu(shape.height)
    if parent_abs is None or parent_ch is None:
        return left, top, width, height
    gx, gy, gw, gh = parent_abs
    chx, chy, chw, chh = parent_ch
    if chw <= 0 or chh <= 0:
        return left, top, width, height
    return (
        int(gx + (left - chx) * gw / chw),
        int(gy + (top - chy) * gh / chh),
        int(width * gw / chw),
        int(height * gh / chh),
    )


def _iter_leaf_shapes(
    shapes: Iterable[Any],
    parent_abs: tuple[int, int, int, int] | None = None,
    parent_ch: tuple[int, int, int, int] | None = None,
    counter: list[int] | None = None,
) -> Iterator[tuple[Any, tuple[int, int, int, int], int]]:
    """Yield (shape, absolute_box, order_index), recursing into groups."""
    if counter is None:
        counter = [0]
    for shape in shapes:
        order = counter[0]
        counter[0] += 1
        box = _abs_box(shape, parent_abs, parent_ch)
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            xf = _xfrm(shape)
            if xf is None:
                yield from _iter_leaf_shapes(shape.shapes, box, None, counter)
            else:
                (chx, chy), (chw, chh) = xf
                yield from _iter_leaf_shapes(
                    shape.shapes, box, (chx, chy, chw, chh), counter
                )
            continue
        yield shape, box, order


def _table_markdown(table: Any) -> str:
    rows: list[list[str]] = []
    for row in table.rows:
        cells: list[str] = []
        for cell in row.cells:
            if getattr(cell, "is_spanned", False):
                cells.append("")
                continue
            text = " ".join((cell.text or "").split())
            cells.append(text.replace("|", "\\|"))
        rows.append(cells)
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    lines = ["| " + " | ".join(r) + " |" for r in rows]
    if len(lines) >= 2:
        lines.insert(1, "| " + " | ".join(["---"] * width) + " |")
    return "\n".join(lines)


def _clean_lines(text: str) -> list[str]:
    out: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if _HEADER_RE.match(line):
            continue
        if _PAGE_NO_RE.match(line):
            continue
        if out and out[-1] == line:
            continue
        out.append(line)
    return out


def _chapter_from_filename(name: str) -> int | None:
    m = _CHAPTER_RE.search(Path(name).stem)
    return int(m.group(1)) if m else None


def _section_from_lines(lines: list[str]) -> str:
    for line in lines:
        m = _SECTION_RE.match(line)
        if m:
            return m.group(1)
    return ""


def _pick_title(slide: Any, items: list[dict[str, Any]], slide_height: int) -> str:
    try:
        title_shape = slide.shapes.title
        if title_shape is not None and title_shape.text.strip():
            title = " ".join(title_shape.text.split())
            if not _HEADER_RE.match(title):
                return title
    except Exception:
        pass
    for item in items:
        text = item["text"].strip()
        if not text or _HEADER_RE.match(text) or _PAGE_NO_RE.match(text):
            continue
        if slide_height and item["top"] > slide_height * 0.35:
            continue
        first = " ".join(text.splitlines()[0].split())
        if len(first) <= 80:
            return first
    return ""


def _row_order(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Cluster items into visual rows, then sort each row left-to-right."""
    if not items:
        return []
    heights = sorted(i["height"] for i in items if i["height"] > 0)
    median_h = heights[len(heights) // 2] if heights else 0
    threshold = max(30_000, int(median_h * 0.55))
    items = sorted(items, key=lambda i: (i["top"], i["left"], i["order"]))
    rows: list[dict[str, Any]] = []
    for item in items:
        center = item["top"] + item["height"] / 2
        placed = False
        for row in rows:
            if abs(center - row["center"]) <= threshold:
                row["items"].append(item)
                row["center"] = (row["center"] * row["n"] + center) / (row["n"] + 1)
                row["n"] += 1
                placed = True
                break
        if not placed:
            rows.append({"center": center, "n": 1, "items": [item]})
    rows.sort(key=lambda r: r["center"])
    ordered: list[dict[str, Any]] = []
    for row in rows:
        row["items"].sort(key=lambda i: (i["left"], i["top"], i["order"]))
        ordered.extend(row["items"])
    return ordered


def _image_info(shape: Any, box: tuple[int, int, int, int], order: int) -> dict[str, Any] | None:
    if shape.shape_type != MSO_SHAPE_TYPE.PICTURE:
        return None
    try:
        image = shape.image
        blob = image.blob
        ext = (image.ext or "").lower()
        width, height = image.size
    except Exception:
        return None
    return {
        "hash": hashlib.sha256(blob).hexdigest(),
        "blob": blob,
        "ext": ext,
        "width": int(width),
        "height": int(height),
        "top": box[1],
        "left": box[0],
        "order": order,
    }


def _cjk_terms(text: str) -> set[str]:
    terms: set[str] = set()
    for run in re.findall(r"[\u4e00-\u9fff]{2,}", text or ""):
        for n in (2, 3, 4):
            for i in range(0, max(1, len(run) - n + 1)):
                terms.add(run[i:i + n])
    return terms


def _ocr_relevant(line: str, native_text: str, title: str) -> bool:
    if _DOMAIN_RE.search(line):
        return True
    terms = _cjk_terms(f"{title}\n{native_text}")
    if terms and any(t in line for t in terms):
        return True
    # Very short native text: allow new CJK content from a diagram.
    return len(native_text.strip()) < NATIVE_LOW_TEXT_CHARS and len(
        re.findall(r"[\u4e00-\u9fff]", line)
    ) >= 4


def _ocr_slide_images(
    images: list[dict[str, Any]],
    native_text: str,
    ocr_fn: OcrFn,
    *,
    title: str = "",
    min_area: int = 15_000,
    min_confidence: float = 0.30,
) -> tuple[str, dict[str, Any]]:
    seen: set[str] = set()
    lines: list[str] = []
    confs: list[float] = []
    used = 0
    skipped = 0
    native_norm = " ".join(native_text.split())
    for img in sorted(images, key=lambda i: (i["top"], i["left"], i["order"])):
        if img["ext"] not in _OCR_EXT:
            skipped += 1
            continue
        w, h = img["width"], img["height"]
        if w < 80 or h < 40 or w * h < min_area or max(w, h) / max(1, min(w, h)) > 12:
            skipped += 1
            continue
        if img["hash"] in seen:
            skipped += 1
            continue
        seen.add(img["hash"])
        try:
            result = ocr_fn(img["blob"], img["ext"])
        except Exception:
            skipped += 1
            continue
        text = (result or {}).get("text") or ""
        conf = float((result or {}).get("confidence") or 0.0)
        if conf and conf < min_confidence:
            skipped += 1
            continue
        if not text.strip():
            skipped += 1
            continue
        used += 1
        if conf:
            confs.append(conf)
        for line in text.splitlines():
            line = " ".join(line.split())
            if len(line) < 2 or not re.search(r"[\w\u4e00-\u9fff]", line):
                continue
            if len(re.findall(r"[\u4e00-\u9fffA-Za-z0-9]", line)) < 2:
                continue
            if native_norm and line in native_norm:
                continue
            if not _ocr_relevant(line, native_text, title):
                continue
            if line not in lines:
                lines.append(line)
    meta = {
        "engine": (ocr_fn.__class__.__name__ if ocr_fn is not None else ""),
        "image_count": used,
        "skipped": skipped,
        "confidence": round(sum(confs) / len(confs), 4) if confs else 0.0,
        "text_chars": sum(len(x) for x in lines),
    }
    return "\n".join(lines), meta


def _chapter_from_lines(lines: list[str]) -> int | None:
    """Only trust a chapter marker in the first few lines, not body citations."""
    for line in lines[:3]:
        m = _CHAPTER_RE.search(line)
        if m:
            return int(m.group(1))
    return None


def extract_pptx_units(
    file_path: str | Path,
    *,
    ocr_fn: OcrFn | None = None,
    ocr_native_threshold: int = 60,
    ocr_min_confidence: float = 0.30,
    prs: Any | None = None,
) -> list[dict[str, Any]]:
    """Extract one unit per slide with visual order, tables, title and image info.

    ``ocr_fn(blob, ext) -> {"text": str, "confidence": float, ...}`` is only
    called for slides whose native text is shorter than ``ocr_native_threshold``.
    OCR text is appended under an explicit ``[OCR]`` marker.
    """
    prs = prs or Presentation(str(file_path))
    slide_height = _emu(prs.slide_height)
    chapter_no = _chapter_from_filename(str(file_path))
    units: list[dict[str, Any]] = []

    for slide_no, slide in enumerate(prs.slides, start=1):
        items: list[dict[str, Any]] = []
        images: list[dict[str, Any]] = []
        for shape, box, order in _iter_leaf_shapes(slide.shapes):
            text = ""
            if getattr(shape, "has_text_frame", False) and shape.text_frame.text.strip():
                text = shape.text_frame.text
            elif getattr(shape, "has_table", False) and shape.has_table:
                text = _table_markdown(shape.table)
            if text.strip():
                items.append(
                    {
                        "text": text,
                        "top": box[1],
                        "left": box[0],
                        "width": box[2],
                        "height": box[3],
                        "order": order,
                    }
                )
            img = _image_info(shape, box, order)
            if img:
                images.append(img)

        ordered = _row_order(items)
        raw_lines: list[str] = []
        for item in ordered:
            raw_lines.extend(_clean_lines(item["text"]))
        native_text = "\n".join(raw_lines).strip()
        title = _pick_title(slide, ordered, slide_height)
        section = _section_from_lines(raw_lines)
        slide_chapter = _chapter_from_lines(raw_lines) or chapter_no
        if slide_chapter is not None:
            chapter_no = slide_chapter
        if slide_chapter:
            section_path = f"第 {slide_chapter} 章" + (f" / {section}" if section else "")
        else:
            section_path = section

        native_low_text = len(native_text.strip()) < NATIVE_LOW_TEXT_CHARS
        final_text = native_text
        ocr_meta: dict[str, Any] = {}
        if ocr_fn is not None and images and len(native_text) < ocr_native_threshold:
            ocr_text, ocr_meta = _ocr_slide_images(
                images,
                native_text,
                ocr_fn,
                title=title,
                min_confidence=ocr_min_confidence,
            )
            if ocr_text:
                final_text = (
                    f"{native_text}\n\n[OCR]\n{ocr_text}" if native_text else f"[OCR]\n{ocr_text}"
                )

        units.append(
            {
                "page": slide_no,
                "text": final_text,
                "native_text": native_text,
                "title": title,
                "section_path": section_path,
                "low_text": len(final_text.strip()) < LOW_TEXT_CHARS,
                "native_low_text": native_low_text,
                "order": slide_no,
                "images": [
                    {k: v for k, v in img.items() if k != "blob"} for img in images
                ],
                "ocr": ocr_meta,
            }
        )
    return units


def extract_pptx_pages(
    file_path: str | Path,
    *,
    ocr_fn: OcrFn | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Adapter for ``PPTXParser``: returns (pages, metadata)."""
    prs = Presentation(str(file_path))
    metadata = {
        "title": prs.core_properties.title or "",
        "author": prs.core_properties.author or "",
        "subject": prs.core_properties.subject or "",
        "creator": prs.core_properties.last_modified_by or "",
        "page_count": len(prs.slides),
        "file_type": "pptx",
    }
    units = extract_pptx_units(file_path, ocr_fn=ocr_fn, prs=prs)
    pages = [
        {"page": u["page"], "text": u["text"], "images": u.get("images", [])}
        for u in units
    ]
    return pages, metadata

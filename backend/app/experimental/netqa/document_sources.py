"""NetQA 多源课程语料解析（v2 五源齐备的入口）。

原 `netqa_ingest.py` 只认 PPTX（`p.suffix.lower() == ".pptx"` 且
`source_type` 硬编码 `"slides"`），v2 要补的教学大纲、教材核心章、
在线资源因此进不来。

本模块把「文件 → units」这一段抽成按扩展名分派的解析器，产出的 units
与 PPTX 路径**同构**（同样的键集合），从而复用 `PageAwareChunker` 与
`write_db`，不必为每种源复制一套入库逻辑。

## 五源与 unit_type 的对应

| source_type | 来源 | unit_type | 说明 |
|---|---|---|---|
| slides | 配套课件 | slide | 既有路径，走 extract_pptx_units（不动） |
| exam | 408 真题 | question | 既有路径，走 netqa_exam_ingest（不动） |
| syllabus | 教学大纲 | section | 新：DOCX/PDF/TXT |
| textbook | 教材核心章 | section | 新：PDF/TXT/DOCX |
| online | 在线规范资源 | section | 新：TXT/MD/HTML |

## 为什么新源统一用 section 而不是各自的 page/chapter

`retrieval.py:34` 的 `CONTINUOUS_UNITS = ("slide", "page", "section")`
对这三种一视同仁（按 ordinal ±radius 取邻居）。统一成 section 能让
大纲/教材/在线资源直接获得与课件相同的邻域扩展行为，且不必改检索端。

## 边界

* 本模块只负责「读文件出 units」，不做切块、不写库；
* 解析失败返回空列表并记 warning，不让单个坏文件中断整批入库；
* 文本类源（TXT/MD/HTML）不走 Docling——那对纯文本是杀鸡用牛刀，
  且 Docling 的表格/版面模型在无版式的纯文本上只会添乱。
"""

from __future__ import annotations

import html
import logging
import re
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

#: 扩展名 → source_type。slides/exam 不在此表（它们各有专用脚本，见模块 docstring）。
EXTENSION_SOURCE_MAP: dict[str, str] = {
    # 教学大纲：教务系统导出的 DOCX/PDF，或直接给的纯文本
    ".docx": "syllabus",
    ".doc": "syllabus",
    ".pdf": "textbook",
    ".txt": "syllabus",
    ".md": "online",
    ".html": "online",
    ".htm": "online",
}

#: 支持直接解析的源（不含 slides/exam）。
SUPPORTED_SOURCE_TYPES: tuple[str, ...] = ("syllabus", "textbook", "online")

#: 单个 unit 的最大字符数。超长按段落边界切段，避免一个 unit 撑爆切块器。
MAX_UNIT_CHARS = 6000

#: 段落切分阈值：短于该值的段落与下一段合并，避免碎句成 unit。
MIN_PARA_CHARS = 200


def source_type_for_path(path: Path) -> str | None:
    """按扩展名推断 source_type；不支持的类型返回 None。"""
    return EXTENSION_SOURCE_MAP.get(path.suffix.lower())


def detect_source_type(path: Path, hint: str | None = None) -> str:
    """确定文件归属的 source_type。

    优先用调用方显式传入的 hint（例如目录名 `01-教材/` 已表明是 textbook），
    因为 `.pdf` 既可能是教材也可能是大纲扫描件；猜错会让 v2 的
    五类统计对不上。猜不到再退回扩展名推断。
    """
    if hint:
        h = hint.strip().lower()
        if h in SUPPORTED_SOURCE_TYPES:
            return h
        # 容忍中文目录名/别名
        alias = {
            "教学大纲": "syllabus",
            "大纲": "syllabus",
            "教材": "textbook",
            "在线资源": "online",
            "在线": "online",
        }.get(h)
        if alias:
            return alias
    guessed = source_type_for_path(path)
    if guessed:
        return guessed
    return "online"  # 末次兜底：未知类型按在线资源入库，至少不丢内容


def _is_heading_paragraph(para: str) -> bool:
    """判断一段是否为章节标题段。

    标题段（如「第 3 章 传输层」）通常很短，若按 MIN_PARA_CHARS 合并规则
    会被并进下一段正文，导致该段段首不再是标题、章节坐标丢失。
    标题段必须单独成 unit，并把章节名带给后续正文段。
    """
    first = (para or "").strip().splitlines()[0] if para else ""
    if not first:
        return False
    # 「第 N 章 …」/「第 N 节 …」/「N.n 标题」/「附录 A」等
    if re.match(r"^\s*第\s*[0-9一二三四五六七八九十百]+\s*[章节讲单元]", first):
        return True
    if re.match(r"^\s*\d+(\.\d+){0,3}\s+\S", first):
        return True
    if re.match(r"^\s*附[录件]\s*[A-Za-z0-9一二三四五六七八九十]*", first):
        return True
    # Markdown 标题
    return first.lstrip().startswith("#")


def _clean_paragraphs(text: str) -> list[str]:
    """把原始文本切成段落，合并过短段落，丢掉空段。

    章节标题段不参与合并——它本身就是坐标锚点，被并进正文会让
    「第 N 章」从段首消失，section_path 随之丢失（实测踩过）。
    """
    raw = re.split(r"\n\s*\n", text or "")
    paras: list[str] = []
    buf = ""
    for p in raw:
        p = p.strip()
        if not p:
            continue
        if _is_heading_paragraph(p):
            if buf:
                paras.append(buf)
                buf = ""
            paras.append(p)
            continue
        buf = f"{buf}\n\n{p}" if buf else p
        if len(buf) >= MIN_PARA_CHARS:
            paras.append(buf)
            buf = ""
    if buf:
        paras.append(buf)
    return [p for p in paras if p.strip()]


def _hard_split(text: str, limit: int = MAX_UNIT_CHARS) -> list[str]:
    """超长文本按 limit 硬切（在换行/句号边界附近找断点）。"""
    if len(text) <= limit:
        return [text]
    out: list[str] = []
    rest = text
    while len(rest) > limit:
        cut = rest.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = rest.rfind("。", 0, limit)
        if cut < limit // 2:
            cut = limit
        out.append(rest[:cut].strip())
        rest = rest[cut:].lstrip()
    if rest.strip():
        out.append(rest.strip())
    return out


def _section_path_from_heading(para: str, fallback: str) -> str:
    """把形如「第 3 章 传输层」的段首当作 section_path。

    这是给教材/大纲补章节坐标的关键——检索结果要能回查真实页码/章节，
    否则「坐标溯源」在论文里无从体现。
    """
    first_line = (para or "").strip().splitlines()[0] if para else ""
    m = re.match(r"^\s*(第\s*[0-9一二三四五六七八九十]+\s*章[^\n]{0,40})", first_line)
    if m:
        return m.group(1).strip()
    return fallback


def _strip_html(raw: str) -> str:
    """HTML → 纯文本。去 script/style，保留段落换行。"""
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw or "")
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = re.sub(r"(?i)</(p|div|li|h[1-6]|tr)>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\x0b\f\r]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n\n", s)
    return s.strip()


def read_text_source(path: Path) -> str:
    """读纯文本类源（TXT/MD/HTML）。"""
    suffix = path.suffix.lower()
    try:
        raw = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        # 教材/网页常见 GBK；失败再退一次，别让单个编码问题丢整份文件
        try:
            raw = path.read_text(encoding="gbk", errors="replace")
        except (OSError, LookupError):
            logger.warning("cannot decode %s as utf-8/gbk", path.name)
            return ""
    except OSError as exc:
        # 文件不存在/无权限：记 warning 返回空，让调用方按「无内容」跳过，
        # 而不是让单个坏文件中断整批入库。
        logger.warning("cannot read %s: %s", path.name, exc)
        return ""
    if suffix in (".html", ".htm"):
        return _strip_html(raw)
    return raw


def read_docx_source(path: Path) -> str:
    """读 DOCX（教学大纲的主格式）。"""
    try:
        import docx  # python-docx
    except ImportError:  # pragma: no cover - 依赖缺失时的降级
        logger.warning("python-docx not installed, skip %s", path.name)
        return ""
    try:
        d = docx.Document(str(path))
    except Exception as exc:
        logger.warning("docx parse failed %s: %s", path.name, exc)
        return ""

    parts: list[str] = []
    for para in d.paragraphs:
        t = (para.text or "").strip()
        if t:
            parts.append(t)
    # 表格也不能丢：大纲里的「章节-学时-考核要求」经常是表格
    for table in d.tables:
        rows: list[str] = []
        for row in table.rows:
            cells = [(c.text or "").strip() for c in row.cells]
            if any(cells):
                rows.append(" | ".join(cells))
        if rows:
            parts.append("\n".join(rows))
    return "\n\n".join(parts)


def read_pdf_source(
    path: Path,
    max_pages: int | None = 60,
    page_filter: Any = None,
    ocr_fallback: bool = True,
    ocr_min_chars: int = 20,
) -> str:
    """读 PDF 文本层；无文字层时用 macOS Vision OCR 兜底（[OCR] 标记）。

    正常教材 PDF 仍走 PyMuPDF 文本层（速度优先）；只有页面文字过短时
    才调用 OCR，避免把 OCR 噪声大面积混入正文，并保留 [OCR] 标记供审查。
    """
    try:
        import fitz  # PyMuPDF
    except ImportError:  # pragma: no cover
        logger.warning("PyMuPDF not installed, skip %s", path.name)
        return ""
    try:
        doc = fitz.open(str(path))
    except Exception as exc:
        logger.warning("pdf open failed %s: %s", path.name, exc)
        return ""

    parts: list[str] = []
    ocr = None
    try:
        for i, page in enumerate(doc):
            if max_pages is not None and i >= max_pages:
                logger.warning("%s: truncated at %d pages", path.name, max_pages)
                break
            # page_filter 收到的是「1-based 物理页」；True 表示跳过该页（如附录A答案页）
            if page_filter is not None and page_filter(i + 1):
                continue
            t = (page.get_text() or "").strip()
            if len(t) < ocr_min_chars and ocr_fallback:
                try:
                    if ocr is None:
                        from app.experimental.netqa.ocr import make_ocr

                        ocr = make_ocr()
                    if ocr is not None:
                        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                        ocr_res = ocr(pix.tobytes("png"), "png")
                        ocr_text = str(ocr_res.get("text") or "").strip()
                        if len(ocr_text) > len(t):
                            t = "[OCR]\n" + ocr_text
                            logger.info("%s: page %d OCR fallback (%d chars)", path.name, i + 1, len(ocr_text))
                except Exception as exc:  # OCR must not break corpus ingestion
                    logger.warning("%s: OCR fallback failed page %d: %s", path.name, i + 1, exc)
            if t:
                parts.append(t)
    finally:
        doc.close()
    return "\n\n".join(parts)


def extract_units_from_document(
    path: Path,
    source_type: str,
    *,
    doc_id: str,
    base_section: str | None = None,
    page_filter: Any = None,
    max_pages: int | None = 60,
    qa_isolation: bool = False,
) -> list[dict[str, Any]]:
    """把一个非 PPTX/真题文件解析成与 PPTX 路径同构的 units。

    Returns:
        units 列表，每个 unit 含 text/title/section_path/low_text/native_text
        等键（与 extract_pptx_units 的输出对齐），unit_type 为 "section"。
    """
    suffix = path.suffix.lower()
    if suffix in (".txt", ".md", ".html", ".htm"):
        text = read_text_source(path)
    elif suffix == ".docx":
        text = read_docx_source(path)
    elif suffix == ".pdf":
        text = read_pdf_source(path, max_pages=max_pages, page_filter=page_filter)
    elif suffix == ".doc":
        # 老 .doc 是复合文档，python-docx 读不了；交给系统 textutil（macOS）
        text = _read_legacy_doc(path)
    else:
        logger.warning("unsupported suffix %s for %s", suffix, path.name)
        return []

    if not text.strip():
        logger.warning("no text extracted from %s", path.name)
        return []

    paras = _clean_paragraphs(text)
    if not paras:
        return []

    units: list[dict[str, Any]] = []
    fallback_section = base_section or path.stem
    ordinal = 0
    # 当前章节上下文：标题段单独成 unit 后，后续正文段的段首不再是标题，
    # 需要把最近一次看到的章节名继续带给它们，否则坐标断档。
    current_section = fallback_section
    for para in paras:
        for piece in _hard_split(para):
            if not piece.strip():
                continue
            ordinal += 1
            if _is_heading_paragraph(piece):
                current_section = (
                    _section_path_from_heading(piece, current_section) or current_section
                )
            section = _section_path_from_heading(piece, current_section)
            title = piece.strip().splitlines()[0][:80] if piece.strip() else ""
            low_text = len(piece.strip()) < 20
            unit = {
                "doc_id": doc_id,
                "unit_type": "section",
                "ordinal": ordinal,
                "text": piece,
                "native_text": piece,
                "title": title,
                "unit_title": title,
                "section_path": section,
                "locator": {"para": ordinal, "source_file": path.name},
                "low_text": low_text,
                "native_low_text": low_text,
                "page": ordinal,
                "images": [],
                "ocr": {},
                "source_type": source_type,
            }
            if qa_isolation:
                # 释疑/习题：题干入 content（检索），解答隔离入 answer（不进检索）
                from app.experimental.netqa import ed8_ingest_config as _ed8

                qa = _ed8.split_qa(piece)
                if qa["answer"]:
                    unit["answer"] = qa["answer"]
                    unit["analysis"] = None
                    if qa["question"]:
                        unit["text"] = qa["question"]
                        unit["native_text"] = qa["question"]
                        unit["title"] = qa["question"].splitlines()[0][:80]
                        unit["unit_title"] = unit["title"]
            units.append(unit)
    return units


def _read_legacy_doc(path: Path) -> str:
    """读老 .doc：优先 macOS textutil，其次 antiword（Linux）。"""
    import shutil
    import subprocess

    for cmd in (["textutil", "-convert", "txt", "-stdout"], ["antiword", "-"]):
        if not shutil.which(cmd[0]):
            continue
        try:
            out = subprocess.run(  # noqa: S603 - 固定 argv，无 shell
                [*cmd, str(path)],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            logger.warning("%s failed on %s: %s", cmd[0], path.name, exc)
            continue
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout
    logger.warning("no converter available for legacy .doc: %s", path.name)
    return ""


def build_documents_for_sources(
    files: list[tuple[Path, str]],
    *,
    user_id: str,
    version: str,
    doc_id_fn: Any,
    sha256_file_fn: Any,
    page_filter: Any = None,
    max_pages: int | None = 60,
    qa_isolation: bool = False,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """批量解析多源文件，返回 (documents, units)。

    Args:
        files: (路径, source_type) 列表。
        doc_id_fn: (filename, digest) -> id，与 PPTX 路径同一函数，保证 id 稳定。
        sha256_file_fn: (path) -> hex digest。
    """
    documents: list[dict[str, Any]] = []
    all_units: list[dict[str, Any]] = []
    for path, source_type in files:
        digest = sha256_file_fn(path)
        did = doc_id_fn(path.name, digest)
        units = extract_units_from_document(
            path, source_type, doc_id=did, base_section=path.stem,
            page_filter=page_filter, max_pages=max_pages, qa_isolation=qa_isolation,
        )
        if not units:
            continue
        final_chars = sum(len(u.get("text") or "") for u in units)
        documents.append(
            {
                "id": did,
                "user_id": user_id,
                "filename": path.name,
                "source_type": source_type,
                "corpus_version": "",
                "file_sha256": digest,
                "page_count": len(units),
                "char_count": final_chars,
                "status": "ready",
                "native_chars": final_chars,
                "cjk": sum(
                    1
                    for u in units
                    for ch in (u.get("text") or "")
                    if "\u4e00" <= ch <= "\u9fff"
                ),
                "low_text": sum(1 for u in units if u.get("low_text")),
                "images": 0,
                "ocr_pages": 0,
                "ocr_chars": 0,
            }
        )
        all_units.extend(units)
    return documents, all_units

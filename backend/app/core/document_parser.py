"""
统一文档解析模块 - 支持PDF、DOCX、PPTX格式

架构：
- BaseParser: 解析器抽象基类
- PDFParser: PDF解析实现 (基于 IBM Docling)
- DOCXParser: Word文档解析实现
- PPTXParser: PowerPoint解析实现
- DocumentParser: 统一解析器工厂

数据结构调整 (2025-04-22):
- PDF 解析改用 Docling，输出 Markdown 格式
- 支持复杂表格、多栏排版、扫描件 OCR
- pages 中的 text 字段现为 Markdown 格式

改进 (2025-05-13):
- PDF 解析恢复真实页码：利用 PyMuPDF 按页提取文本，
  而非将整个文档合并为 1 页

数据结构统一为：
{
    "metadata": {
        "title": "标题",
        "author": "作者",
        "page_count": int,
        "file_type": "pdf|docx|pptx"
    },
    "pages": [
        {"page": 1, "text": "页面文本内容(Markdown格式)", "images": []},
        ...
    ]
}

作者：AI全栈工程师
"""

import asyncio
import logging
from abc import ABC, abstractmethod
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption

from app.config import settings

logger = logging.getLogger(__name__)

# 线程池，用于 CPU 密集型的 Docling 解析
_executor = ThreadPoolExecutor(max_workers=2)


class BaseParser(ABC):
    """文档解析器抽象基类"""

    @property
    @abstractmethod
    def supported_extensions(self) -> list[str]:
        """支持的文件扩展名"""
        pass

    @abstractmethod
    async def parse(self, file_path: str) -> dict[str, Any]:
        """解析文档"""
        pass

    @abstractmethod
    async def extract_text(self, file_path: str) -> str:
        """提取纯文本"""
        pass

    @abstractmethod
    async def extract_pages(self, file_path: str) -> list[dict[str, Any]]:
        """提取分页内容"""
        pass

    def is_supported(self, filename: str) -> bool:
        """检查是否支持该文件类型"""
        ext = Path(filename).suffix.lower()
        return ext in self.supported_extensions


class PDFParser(BaseParser):
    """
    PDF文档解析器 - 基于 IBM Docling

    特点：
    - 支持复杂表格、多栏排版
    - 支持扫描件 OCR (需要足够内存)
    - 输出 Markdown 格式
    - 使用 asyncio.to_thread 避免阻塞事件循环
    - 智能回退：内存不足时回退到 PyMuPDF

    改进 (2025-05-13):
    - extract_pages 不再合并为 1 页，而是利用 PyMuPDF 按页提取，
      保证下游 chunker 能拿到真实的 page 编号。
    """

    # 大文档阈值（页数），超过此值不使用 OCR
    LARGE_DOC_THRESHOLD = 30

    # 小扫描件阈值，只有小于此页数才尝试 Docling OCR
    OCR_THRESHOLD = 10

    def __init__(self):
        self._converter = None

    @property
    def supported_extensions(self) -> list[str]:
        return [".pdf"]

    def _check_pdf_has_text(self, file_path: str) -> bool:
        """检查 PDF 是否已有嵌入的文本层"""
        try:
            import fitz

            doc = fitz.open(file_path)
            has_text = False
            for page in doc[:3]:  # 检查前几页
                text = page.get_text().strip()
                if text and len(text) > 50:
                    has_text = True
                    break
            doc.close()
            return has_text
        except Exception:
            return False

    def _get_converter(self, enable_ocr: bool = False) -> DocumentConverter:
        """延迟初始化 DocumentConverter"""
        if self._converter is None:
            # 根据是否需要 OCR 配置
            pipeline_options = PdfPipelineOptions()
            pipeline_options.do_ocr = enable_ocr
            pipeline_options.do_table_structure = enable_ocr

            self._converter = DocumentConverter(
                format_options={
                    InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options),
                }
            )
        return self._converter

    def _convert_with_docling(self, file_path: str, enable_ocr: bool = False) -> dict[str, Any]:
        """使用 Docling 转换"""
        try:
            import fitz

            # 获取页数
            temp_doc = fitz.open(file_path)
            page_count = len(temp_doc)
            temp_doc.close()

            converter = self._get_converter(enable_ocr)
            result = converter.convert(file_path)

            markdown_text = result.document.export_to_markdown()

            doc = result.document
            metadata = {
                "title": getattr(doc, "title", "") or "",
                "author": getattr(doc, "authors", "") or "",
                "subject": getattr(doc, "subject", "") or "",
                "creator": getattr(doc, "creator", "") or "",
                "page_count": page_count,
                "file_type": "pdf",
            }

            logger.info(f"Docling succeeded: {len(markdown_text)} chars")

            return {"metadata": metadata, "markdown": markdown_text, "success": True}

        except Exception as e:
            logger.error(f"Docling 解析失败: {file_path}, error: {e}")
            return {
                "metadata": {"file_type": "pdf"},
                "markdown": "",
                "success": False,
                "error": str(e),
            }

    @staticmethod
    def _strip_repeating_headers_footers(page_texts: list[str]) -> list[str]:
        """剔除跨页重复的页眉/页脚行。

        页眉页脚的典型特征是：内容较短，且在绝大多数页面中重复出现
        （页码数字的差异通过数字归一化消除后再比对）。判定规则：

        - 行长度 8~60 字符（归一化后）
        - 出现在 >=30% 的页面中（至少 2 页）

        纯数字/短符号行不参与判定，避免误删表格中的短行。
        仅对 >=3 页的文档生效，单页/双页文档直接返回原文。
        """
        import re as _re
        from collections import Counter

        page_count = len(page_texts)
        if page_count < 3:
            return page_texts

        def _norm(line: str) -> str:
            return _re.sub(r"\d+", "#", line.strip())

        # 页眉/页脚只可能出现在页面文本的边缘（PyMuPDF 提取序的前 3 或后 3 行），
        # 仅统计边缘行可避免误删正文中的模式化编号行（如「第 N 章」）。
        _EDGE = 3

        split_pages: list[list[str]] = []
        counter: Counter = Counter()
        for text in page_texts:
            lines = [ln for ln in text.split("\n") if ln.strip()]
            split_pages.append(lines)
            for pos, ln in enumerate(lines):
                if not (pos < _EDGE or pos >= len(lines) - _EDGE):
                    continue
                n = _norm(ln)
                if 4 <= len(n) <= 60 and _re.search(
                    r"[一-鿿A-Za-z]", ln
                ):
                    counter[n] += 1

        threshold = max(2, int(page_count * 0.3))
        junk = {n for n, c in counter.items() if c >= threshold}
        if not junk:
            return page_texts

        removed = sum(
            1 for lines in split_pages for ln in lines if _norm(ln) in junk
        )
        cleaned = [
            "\n".join(ln for ln in lines if _norm(ln) not in junk)
            or "\n".join(lines)  # 全行被剔除时保留原文，避免产生空页
            for lines in split_pages
        ]
        logger.info(
            f"[PDF] Stripped header/footer: {removed} lines removed, "
            f"{len(junk)} patterns detected"
        )
        return cleaned

    def _convert_fallback(self, file_path: str) -> dict[str, Any]:
        """回退方案：使用 PyMuPDF"""
        try:
            import fitz

            doc = fitz.open(file_path)

            page_count = len(doc)
            text_content = []
            for page_num, page in enumerate(doc):
                text = page.get_text("text").strip()
                if text:
                    text_content.append(text)

            doc.close()

            # 剔除跨页重复的页眉/页脚（页码行会被归一化后识别）
            text_content = self._strip_repeating_headers_footers(text_content)

            markdown_text = "\n\n".join(text_content)

            return {
                "metadata": {
                    "title": "",
                    "author": "",
                    "subject": "",
                    "creator": "",
                    "page_count": page_count,
                    "file_type": "pdf",
                    "_fallback": True,
                },
                "markdown": markdown_text,
                "success": True,
            }
        except Exception as e:
            logger.error(f"PyMuPDF 回退也失败: {file_path}, error: {e}")
            return {
                "metadata": {"file_type": "pdf"},
                "markdown": "",
                "success": False,
                "error": str(e),
            }

    def _split_markdown_pages(self, markdown_text: str, page_count: int) -> list[dict[str, Any]]:
        """
        将 Markdown 文本分割成页面块（改进版）。

        旧版直接将整个 Markdown 作为 1 页返回，导致下游 chunker 丢失页码。
        新版策略：
        1. 按 Markdown 标题层级拆分（保持语义）
        2. 如果文本很长（>50KB），按标题拆分成多页
        3. 否则仍返回单页（兼容旧逻辑）
        """
        if not markdown_text or not markdown_text.strip():
            return [{"page": 1, "text": "", "images": []}]

        # 策略1: 文本较短，直接返回整页（保持 Markdown 结构完整）
        if len(markdown_text) <= 30000:
            return [{"page": 1, "text": markdown_text, "images": []}]

        # 策略2: 长文档按 ## 标题拆分
        import re

        sections = re.split(r"^(#{2,3})\s+", markdown_text, flags=re.MULTILINE)
        pages = []
        current_page = 1
        current_text = []

        for idx, section in enumerate(sections):
            if not section.strip():
                continue
            # section 可能是标题标记（## 或 ###）或正文
            if section in ("##", "###"):
                # 下一个元素是标题文字
                continue
            if idx > 0 and sections[idx - 1] in ("##", "###"):
                section = f"{sections[idx - 1]} {section}"

            current_text.append(section.strip())

            # 每积累一定长度或遇到二级标题时分页
            accumulated = "\n\n".join(current_text)
            if len(accumulated) > 8000 or section.startswith("## "):
                pages.append({"page": current_page, "text": accumulated, "images": []})
                current_page += 1
                current_text = []

        # 剩余内容
        if current_text:
            pages.append({"page": current_page, "text": "\n\n".join(current_text), "images": []})

        if pages:
            return pages

        # 最终兜底
        return [{"page": 1, "text": markdown_text, "images": []}]

    async def parse(self, file_path: str) -> dict[str, Any]:
        """
        解析 PDF 文件

        智能策略：
        1. 先检查 PDF 是否有嵌入文本
        2. 有文本 -> 正常解析（PyMuPDF 或 Docling）
        3. 无文本（扫描件）：
           - 小文档(<10页) -> 尝试 Docling OCR
           - 大文档(>=10页) -> 提示需要可搜索 PDF
        4. 使用 asyncio.to_thread 避免阻塞事件循环
        """
        loop = asyncio.get_event_loop()
        page_count = 1

        try:
            # 先检查页数和是否有文本
            import fitz

            temp_doc = fitz.open(file_path)
            page_count = len(temp_doc)

            # 检查前几页是否有文本
            has_text = False
            for page in temp_doc[: min(3, page_count)]:
                if page.get_text().strip():
                    has_text = True
                    break
            temp_doc.close()

            logger.info(f"PDF: {page_count} pages, has_text={has_text}")

            if has_text:
                # 有文本层的 PDF
                if page_count > self.LARGE_DOC_THRESHOLD:
                    # 大文档直接用 PyMuPDF
                    logger.info("Large doc with text, using PyMuPDF")
                    result = await loop.run_in_executor(
                        _executor, self._convert_fallback, file_path
                    )
                else:
                    # 小文档用 Docling 获得更好解析
                    logger.info("Small doc with text, using Docling")
                    result = await loop.run_in_executor(
                        _executor, self._convert_with_docling, file_path, False
                    )
                    if not result.get("success", False):
                        result = await loop.run_in_executor(
                            _executor, self._convert_fallback, file_path
                        )
            else:
                # 扫描件 PDF（无文本层）
                if page_count < self.OCR_THRESHOLD:
                    # 小扫描件，尝试 Docling OCR
                    logger.info(f"Scanned PDF (<{self.OCR_THRESHOLD}p), trying Docling OCR")
                    result = await loop.run_in_executor(
                        _executor,
                        self._convert_with_docling,
                        file_path,
                        True,  # enable_ocr=True
                    )
                    if not result.get("success", False):
                        result = await loop.run_in_executor(
                            _executor, self._convert_fallback, file_path
                        )
                else:
                    # 大扫描件，必须先转换
                    raise ValueError(
                        f"检测到扫描件 PDF ({page_count} 页)，无法直接提取文字。"
                        "请先将扫描件转换为可搜索 PDF（包含文本层），"
                        "或使用支持 OCR 的工具预处理后再上传。"
                    )

            if not result.get("success", False):
                error_msg = result.get("error", "未知错误")
                raise ValueError(f"文档解析失败: {error_msg}")

            # 转换为 pages 格式
            markdown_text = result.get("markdown", "")

            # 再次检查是否提取到文本
            if not markdown_text or len(markdown_text.strip()) < 50:
                raise ValueError("无法提取有效文本内容。如果这是扫描件，请先转换为可搜索 PDF。")

            pages = self._split_markdown_pages(markdown_text, page_count)

            # 覆盖 Docling 路径：对分页结果统一做页眉/页脚过滤
            if len(pages) >= 3:
                page_texts = [p.get("text", "") for p in pages]
                page_texts = self._strip_repeating_headers_footers(page_texts)
                pages = [{**p, "text": t} for p, t in zip(pages, page_texts)]

            logger.info(f"PDF parsed: {len(pages)} pages, {len(markdown_text)} chars")

            return {"metadata": result["metadata"], "pages": pages}
        except ValueError:
            raise
        except Exception as e:
            logger.error(f"PDF 解析异常: {file_path}, error: {e}")
            raise ValueError(f"文档解析失败: {str(e)}")

    async def extract_text(self, file_path: str) -> str:
        """提取纯文本 (Markdown 格式)"""
        result = await self.parse(file_path)
        return "\n\n".join([page["text"] for page in result["pages"]])

    async def extract_pages(self, file_path: str) -> list[dict[str, Any]]:
        """
        提取分页内容（改进版）。

        旧版：直接返回 parse() 的 pages，PDF 时通常只有 1 页。
        新版：如果 PDF 只有 1 页但页数很多，利用 PyMuPDF 按真实页码重新分页。
        """
        result = await self.parse(file_path)
        pages = result.get("pages", [])

        # 如果只有 1 页但 metadata 显示多页，尝试用 PyMuPDF 按页提取
        metadata = result.get("metadata", {})
        page_count = metadata.get("page_count", 1)

        if len(pages) == 1 and page_count > 1:
            try:
                import fitz

                doc = fitz.open(file_path)
                real_pages = []
                for page_num, page in enumerate(doc, start=1):
                    text = page.get_text("text").strip()
                    if text:
                        real_pages.append({"page": page_num, "text": text, "images": []})
                doc.close()
                if real_pages:
                    # 剔除跨页重复的页眉/页脚（逐页提取同样会带入）
                    texts = self._strip_repeating_headers_footers(
                        [p["text"] for p in real_pages]
                    )
                    real_pages = [
                        {**p, "text": t} for p, t in zip(real_pages, texts)
                    ]
                    logger.info(f"PyMuPDF repaginated: {len(real_pages)} pages")
                    return real_pages
            except Exception as e:
                logger.warning(f"PyMuPDF repagination failed: {e}")

        return pages


class DOCXParser(BaseParser):
    """Word文档(.docx)解析器"""

    @property
    def supported_extensions(self) -> list[str]:
        return [".docx", ".doc"]

    def _parse_sync(self, file_path: str) -> dict[str, Any]:
        """同步解析 Word 文档（在线程池中执行，避免阻塞事件循环）。"""
        from docx import Document

        doc = Document(file_path)

        # 提取元数据
        core_props = doc.core_properties
        metadata = {
            "title": core_props.title or "",
            "author": core_props.author or "",
            "subject": core_props.subject or "",
            "creator": core_props.author or "",
            "page_count": len(doc.paragraphs),
            "file_type": "docx",
        }

        # 按段落提取文本
        text_content = []
        current_page_text = []
        page_num = 1

        for para in doc.paragraphs:
            text = para.text.strip()
            if text:
                current_page_text.append(text)

                if len(current_page_text) >= 20:
                    text_content.append(
                        {"page": page_num, "text": "\n".join(current_page_text), "images": []}
                    )
                    page_num += 1
                    current_page_text = []

        # 处理剩余段落
        if current_page_text:
            text_content.append(
                {"page": page_num, "text": "\n".join(current_page_text), "images": []}
            )

        # 也处理表格中的文本
        for table in doc.tables:
            table_text = []
            for row in table.rows:
                for cell in row.cells:
                    if cell.text.strip():
                        table_text.append(cell.text.strip())

            if table_text:
                text_content.append({"page": page_num, "text": "\n".join(table_text), "images": []})

        return {"metadata": metadata, "pages": text_content}

    async def parse(self, file_path: str) -> dict[str, Any]:
        """解析 Word 文档（线程池 offload）"""
        return await asyncio.to_thread(self._parse_sync, file_path)

    async def extract_text(self, file_path: str) -> str:
        """提取纯文本"""
        result = await self.parse(file_path)
        return "\n\n".join([page["text"] for page in result["pages"]])

    async def extract_pages(self, file_path: str) -> list[dict[str, Any]]:
        """提取分页内容"""
        result = await self.parse(file_path)
        return result["pages"]


class PPTXParser(BaseParser):
    """PowerPoint(.pptx)解析器"""

    @property
    def supported_extensions(self) -> list[str]:
        return [".pptx", ".ppt"]

    def _parse_sync(self, file_path: str) -> dict[str, Any]:
        """同步解析 PowerPoint 文件（在线程池中执行，避免阻塞事件循环）。"""
        from pptx import Presentation

        if settings.pptx_parser_v2:
            # V2：递归组合形状 + 视觉顺序 + 表格 Markdown + 标题/章节。
            # 默认关闭，避免改变既有 PPTX 文档的切片结果。
            from app.core.pptx_extract import extract_pptx_pages

            pages, metadata = extract_pptx_pages(file_path)
            return {"metadata": metadata, "pages": pages}

        prs = Presentation(file_path)

        metadata = {
            "title": prs.core_properties.title or "",
            "author": prs.core_properties.author or "",
            "subject": prs.core_properties.subject or "",
            "creator": prs.core_properties.author or "",
            "page_count": len(prs.slides),
            "file_type": "pptx",
        }

        # 按幻灯片提取文本
        text_content = []

        for slide_num, slide in enumerate(prs.slides):
            slide_text = []

            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text.strip():
                    slide_text.append(shape.text.strip())

                if shape.has_table:
                    for row in shape.table.rows:
                        for cell in row.cells:
                            if cell.text_frame.text.strip():
                                slide_text.append(cell.text_frame.text.strip())

            if slide_text:
                text_content.append(
                    {"page": slide_num + 1, "text": "\n".join(slide_text), "images": []}
                )
            else:
                text_content.append({"page": slide_num + 1, "text": "", "images": []})

        return {"metadata": metadata, "pages": text_content}

    async def parse(self, file_path: str) -> dict[str, Any]:
        """解析 PowerPoint 文件（线程池 offload）"""
        return await asyncio.to_thread(self._parse_sync, file_path)

    async def extract_text(self, file_path: str) -> str:
        """提取纯文本"""
        result = await self.parse(file_path)
        texts = []
        for page in result["pages"]:
            if page["text"].strip():
                texts.append(f"[幻灯片 {page['page']}]\n{page['text']}")
        return "\n\n".join(texts)

    async def extract_pages(self, file_path: str) -> list[dict[str, Any]]:
        """提取分页内容"""
        result = await self.parse(file_path)
        return result["pages"]


class TextParser(BaseParser):
    """纯文本/Markdown(.txt/.md)解析器

    用于 URL 导入（正文抽取后落为 .txt）以及用户直接上传的纯文本。
    将整段文本按字符量切分为若干"页"，供下游 chunker 使用。
    """

    # 每"页"最多容纳的字符数
    CHARS_PER_PAGE = 2000

    @property
    def supported_extensions(self) -> list[str]:
        return [".txt", ".md", ".markdown"]

    def _read_text_sync(self, file_path: str) -> str:
        """按多种编码尝试读取文本文件"""
        last_err: Exception | None = None
        for enc in ("utf-8", "utf-8-sig", "gbk", "latin-1"):
            try:
                with open(file_path, encoding=enc) as f:
                    return f.read()
            except (UnicodeDecodeError, UnicodeError) as e:
                last_err = e
                continue
        raise ValueError(f"无法解码文本文件: {last_err}")

    async def parse(self, file_path: str) -> dict[str, Any]:
        path = Path(file_path)
        text = await asyncio.to_thread(self._read_text_sync, file_path)
        text = text.strip()

        ext = path.suffix.lower().lstrip(".")
        metadata = {
            "title": path.stem,
            "author": "",
            "subject": "",
            "creator": "",
            "page_count": 0,
            "file_type": ext or "txt",
        }

        pages: list[dict[str, Any]] = []
        if text:
            # 按段落累积到 CHARS_PER_PAGE 后分页，尽量在段落边界切分
            paragraphs = [p for p in text.split("\n") if p.strip()]
            current: list[str] = []
            current_len = 0
            page_num = 1
            for para in paragraphs:
                if current_len + len(para) > self.CHARS_PER_PAGE and current:
                    pages.append({"page": page_num, "text": "\n".join(current), "images": []})
                    page_num += 1
                    current = []
                    current_len = 0
                current.append(para)
                current_len += len(para)
            if current:
                pages.append({"page": page_num, "text": "\n".join(current), "images": []})

        metadata["page_count"] = len(pages)
        return {"metadata": metadata, "pages": pages}

    async def extract_text(self, file_path: str) -> str:
        result = await self.parse(file_path)
        return "\n\n".join([page["text"] for page in result["pages"]])

    async def extract_pages(self, file_path: str) -> list[dict[str, Any]]:
        result = await self.parse(file_path)
        return result["pages"]


class DocumentParser:
    """
    统一文档解析器工厂

    根据文件类型自动选择合适的解析器
    """

    def __init__(self):
        self._parsers = {
            ".pdf": PDFParser(),
            ".docx": DOCXParser(),
            ".doc": DOCXParser(),
            ".pptx": PPTXParser(),
            ".ppt": PPTXParser(),
            ".txt": TextParser(),
            ".md": TextParser(),
            ".markdown": TextParser(),
        }

    @property
    def supported_extensions(self) -> list[str]:
        """所有支持的文件扩展名"""
        exts = []
        for parser in self._parsers.values():
            exts.extend(parser.supported_extensions)
        return list(set(exts))

    def is_supported(self, filename: str) -> bool:
        """检查是否支持"""
        ext = Path(filename).suffix.lower()
        return ext in self.supported_extensions

    def get_parser(self, file_path: str) -> BaseParser | None:
        """获取合适的解析器"""
        ext = Path(file_path).suffix.lower()
        return self._parsers.get(ext)

    async def parse(self, file_path: str) -> dict[str, Any]:
        """统一解析接口"""
        parser = self.get_parser(file_path)
        if parser is None:
            raise ValueError(f"不支持的文件类型: {Path(file_path).suffix}")
        return await parser.parse(file_path)

    async def extract_text(self, file_path: str) -> str:
        """提取纯文本"""
        parser = self.get_parser(file_path)
        if parser is None:
            raise ValueError(f"不支持的文件类型: {Path(file_path).suffix}")
        return await parser.extract_text(file_path)

    async def extract_pages(self, file_path: str) -> list[dict[str, Any]]:
        """提取分页内容"""
        parser = self.get_parser(file_path)
        if parser is None:
            raise ValueError(f"不支持的文件类型: {Path(file_path).suffix}")
        return await parser.extract_pages(file_path)


# 导出默认实例
document_parser = DocumentParser()

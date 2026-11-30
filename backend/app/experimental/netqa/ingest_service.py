"""教师五源语料上传 + 增量入库服务（T4 / S2 后端衔接）。

复用 scripts/netqa_ingest.py 的同一套解析→切块→embedding→落库管线，避免两套
入库逻辑漂移。上传的单个文件临时落盘（保留原始文件名以保证 doc_id 稳定），
再调用 build_units + write_db 做幂等入库（同内容重复上传会覆盖同 doc_id）。

source_type 语义（与 netqa_ingest 一致）：
  syllabus(教学大纲) | textbook(教材核心章) | online(在线资源) | slides(课件 PPTX)
exam(真题) 走既有 netqa_exam_ingest，不在本接口范围。
"""

from __future__ import annotations

import importlib.util
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

from app.experimental.netqa.document_sources import SUPPORTED_SOURCE_TYPES

#: 本接口允许的 source_type（exam 单独走真题脚本）。
INGEST_SOURCE_TYPES: tuple[str, ...] = (*SUPPORTED_SOURCE_TYPES, "slides")

#: 上传允许的扩展名（与 document_sources / pptx 解析一致）。
INGEST_ALLOWED_EXTS: set[str] = {"pdf", "docx", "pptx", "txt", "md", "markdown"}

#: 支持的入库档案（profile）：ed8 = 第8版教材专用页过滤 + QA 隔离 + 版本升级。
INGEST_PROFILES: tuple[str, ...] = ("ed8",)

_BACKEND_ROOT = Path(__file__).resolve().parents[3]
_SCRIPT_PATH = _BACKEND_ROOT / "scripts" / "netqa_ingest.py"
_module: Any | None = None


def _load_script_module() -> Any:
    """把 scripts/netqa_ingest.py 以模块方式加载（scripts 非包，故用 file loader）。

    加载一次后缓存，避免每次上传重复编译。模块导入阶段不执行 main()。
    """
    global _module
    if _module is not None:
        return _module
    spec = importlib.util.spec_from_file_location("netqa_ingest_script", _SCRIPT_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"无法加载入库脚本：{_SCRIPT_PATH}")
    mod = importlib.util.module_from_spec(spec)
    if str(_BACKEND_ROOT) not in sys.path:
        sys.path.insert(0, str(_BACKEND_ROOT))
    spec.loader.exec_module(mod)
    _module = mod
    return mod


def is_allowed(filename: str) -> bool:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    return ext in INGEST_ALLOWED_EXTS


async def ingest_upload(
    *,
    filename: str,
    content: bytes,
    source_type: str,
    corpus_version: str,
    profile: str | None = None,
    page_offset: int = 0,
    qa_isolation: bool = False,
) -> dict[str, Any]:
    """解析并入库一个上传文件，返回统计摘要。

    profile="ed8" 时按 ed8_ingest_config 过滤 PDF 物理页（跳前置页/附录A答案/附录B/尾页）、
    自动升级语料版本、并按 qa_isolation 做释疑题干/解答隔离。

    Raises:
        ValueError: source_type / profile / 扩展名非法，或解析后无有效单元。
    """
    if source_type not in INGEST_SOURCE_TYPES:
        raise ValueError(
            "非法 source_type：" + source_type + "（可选：" + ", ".join(INGEST_SOURCE_TYPES) + "）"
        )
    if profile is not None and profile not in INGEST_PROFILES:
        raise ValueError(
            "非法 profile：" + str(profile) + "（可选：" + ", ".join(INGEST_PROFILES) + "）"
        )
    if not is_allowed(filename):
        raise ValueError(
            "不支持的文件类型：" + filename + "（仅支持 " + ", ".join(sorted(INGEST_ALLOWED_EXTS)) + "）"
        )
    if not content:
        raise ValueError("文件内容为空")

    safe_name = Path(filename).name  # 去目录，防路径穿越
    mod = _load_script_module()

    tmp_dir = Path(tempfile.mkdtemp(prefix="netqa_ingest_"))
    try:
        target = tmp_dir / safe_name
        target.write_bytes(content)
        files = [(target, source_type)]

        ocr = None
        if source_type == "slides":
            try:
                ocr = mod.VisionOCR()
                if not ocr.available():
                    ocr = None
            except Exception:
                ocr = None

        # profile=ed8：解析出页过滤器 + 版本升级 + 页数上限（未装对应函数的旧脚本安全回退）
        resolve_ver = getattr(mod, "resolve_profile_version", None)
        if resolve_ver is not None:
            corpus_version = resolve_ver(profile, corpus_version)
        make_pf = getattr(mod, "make_page_filter", None)
        page_filter = make_pf(profile, page_offset) if make_pf is not None else None
        profile_max_pages = None if profile == "ed8" else 60

        documents, units, chunks = mod.build_units(
            files, ocr, 60,
            page_filter=page_filter, max_pages=profile_max_pages, qa_isolation=qa_isolation,
        )
        if not units:
            raise ValueError("解析后没有可入库的文本单元（文件可能为空或不可读）")

        for d in documents:
            d["corpus_version"] = corpus_version
            d["source_type"] = source_type

        await mod.write_db(documents, units, chunks, corpus_version)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    return {
        "ok": True,
        "filename": safe_name,
        "source_type": source_type,
        "corpus_version": corpus_version,
        "documents": len(documents),
        "units": len(units),
        "chunks": len(chunks),
        "document_ids": [d["id"] for d in documents],
        "char_count": sum(len(c.get("content") or "") for c in chunks),
        "profile": profile,
        "page_offset": page_offset,
        "qa_isolation": qa_isolation,
    }


def ingest_supported_meta() -> dict[str, Any]:
    return {
        "source_types": list(INGEST_SOURCE_TYPES),
        "extensions": sorted(INGEST_ALLOWED_EXTS),
        "profiles": list(INGEST_PROFILES),
        "note": "exam(真题) 走既有 netqa_exam_ingest 脚本，不在本接口范围；profile=ed8 走第8版页过滤+QA隔离",
    }

"""Phase C 前置联调：ed8 profile 接线（页跳过 / QA 隔离 / 版本升级）+ PDF 页过滤。"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from app.experimental.netqa import document_sources as ds


def _load_ingest():
    p = Path(__file__).resolve().parents[1] / "scripts" / "netqa_ingest.py"
    spec = importlib.util.spec_from_file_location("netqa_ingest_mod", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_profile_helpers():
    ing = _load_ingest()
    assert ing.make_page_filter(None) is None
    f = ing.make_page_filter("ed8", 0)
    assert f(1) is True and f(11) is True and f(12) is False and f(455) is False and f(456) is True
    assert ing.resolve_profile_version("ed8", "netqa_v1") == "netqa_v2_ed8"
    assert ing.resolve_profile_version("ed8", "netqa_custom") == "netqa_custom"
    assert ing.resolve_profile_version(None, "netqa_v1") == "netqa_v1"


def test_page_filter_offset():
    ing = _load_ingest()
    f = ing.make_page_filter("ed8", 10)
    assert f(11) is True   # book 1 -> frontmatter skip
    assert f(22) is False  # book 12 -> content
    assert f(466) is True  # book 456 -> appendix A skip


def test_qa_isolation_txt(tmp_path):
    f = tmp_path / "qa.txt"
    f.write_text("问题1-2 什么是协议？\n【解答】协议是双方必须遵守的规则。\n\n问题1-3 什么是分层？\n【解答】分层把复杂问题分解。", encoding="utf-8")
    units = ds.extract_units_from_document(f, "textbook", doc_id="d1", qa_isolation=True)
    answers = [u.get("answer") for u in units if u.get("answer")]
    assert answers
    for u in units:
        if u.get("answer"):
            assert "【解答】" not in u["text"]
            assert "必须遵守" not in u["text"]


def test_pdf_page_filter(tmp_path):
    try:
        import fitz
    except ImportError:
        pytest.skip("PyMuPDF not available")
    pdf = tmp_path / "book.pdf"
    doc = fitz.open()
    for i in range(3):
        page = doc.new_page()
        page.insert_text((72, 72), f"PAGE{i + 1} 这是第{i + 1}页正文内容用于测试页过滤")
    doc.save(str(pdf))
    doc.close()
    units = ds.extract_units_from_document(pdf, "textbook", doc_id="d2", page_filter=lambda p: p == 2, max_pages=None)
    joined = "\n".join(u["text"] for u in units)
    assert "PAGE1" in joined and "PAGE3" in joined
    assert "PAGE2" not in joined


def test_discover_syllabus_accepts_pdf(tmp_path):
    ing = _load_ingest()
    d = tmp_path / "00-教学大纲"
    d.mkdir(parents=True)
    (d / "outline.pdf").write_text("x", encoding="utf-8")
    (d / "outline.txt").write_text("x", encoding="utf-8")
    files = ing.discover_source_files(d, "syllabus")
    got = {p.name: st for p, st in files}
    assert got.get("outline.pdf") == "syllabus"
    assert got.get("outline.txt") == "syllabus"


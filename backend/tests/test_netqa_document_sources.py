"""Multi-source document parsing tests for NetQA v2 corpus."""

from __future__ import annotations

from pathlib import Path

from app.experimental.netqa.document_sources import (
    EXTENSION_SOURCE_MAP,
    MAX_UNIT_CHARS,
    SUPPORTED_SOURCE_TYPES,
    _clean_paragraphs,
    _hard_split,
    _section_path_from_heading,
    _strip_html,
    detect_source_type,
    extract_units_from_document,
    read_text_source,
    source_type_for_path,
)


def test_extension_map_covers_new_three_sources():
    assert SUPPORTED_SOURCE_TYPES == ("syllabus", "textbook", "online")
    assert EXTENSION_SOURCE_MAP[".docx"] == "syllabus"
    assert EXTENSION_SOURCE_MAP[".pdf"] == "textbook"
    assert EXTENSION_SOURCE_MAP[".md"] == "online"
    assert ".pptx" not in EXTENSION_SOURCE_MAP


def test_source_type_for_path_unknown_suffix_returns_none():
    assert source_type_for_path(Path("a.pptx")) is None
    assert source_type_for_path(Path("a.xyz")) is None


def test_detect_source_type_hint_wins_over_extension():
    p = Path("chapter3.pdf")
    assert detect_source_type(p, "textbook") == "textbook"
    assert detect_source_type(p, "syllabus") == "syllabus"
    assert detect_source_type(p, "教材") == "textbook"
    assert detect_source_type(p, "教学大纲") == "syllabus"
    assert detect_source_type(p, "在线资源") == "online"


def test_detect_source_type_falls_back_to_extension():
    assert detect_source_type(Path("outline.docx"), None) == "syllabus"
    assert detect_source_type(Path("book.pdf"), None) == "textbook"
    assert detect_source_type(Path("rfc.md"), None) == "online"


def test_detect_source_type_unknown_falls_back_to_online():
    assert detect_source_type(Path("weird.xyz"), None) == "online"


def test_strip_html_removes_script_style_and_tags():
    raw = (
        "<html><head><style>p{color:red}</style></head><body>"
        "<script>alert(1)</script>"
        "<h1>传输层</h1><p>TCP&nbsp;是面向连接的协议。</p></body></html>"
    )
    out = _strip_html(raw)
    assert "color:red" not in out
    assert "alert(1)" not in out
    assert "传输层" in out
    assert "面向连接的协议" in out
    assert "<p>" not in out


def test_clean_paragraphs_merges_short_and_drops_empty():
    text = "短句一\n\n\n\n短句二\n\n" + "长" * 300 + "\n\n\n\n"
    paras = _clean_paragraphs(text)
    assert paras, "should produce at least one paragraph"
    assert all(p.strip() for p in paras)
    assert any("短句一" in p and "短句二" in p for p in paras)


def test_hard_split_respects_limit():
    text = "甲" * (MAX_UNIT_CHARS * 2 + 500)
    pieces = _hard_split(text)
    assert len(pieces) >= 3
    assert all(len(p) <= MAX_UNIT_CHARS for p in pieces)


def test_hard_split_prefers_newline_boundary():
    text = ("x" * 100 + "\n") * 200
    pieces = _hard_split(text)
    assert all(len(p) <= MAX_UNIT_CHARS for p in pieces)


def test_section_path_from_heading_extracts_chapter():
    para = "第 3 章 传输层\nTCP 通过三次握手建立连接"
    assert _section_path_from_heading(para, "fallback") == "第 3 章 传输层"


def test_section_path_from_heading_chinese_numeral():
    para = "第三章 网络层\nIP 协议负责分组转发"
    out = _section_path_from_heading(para, "fallback")
    assert out.startswith("第三章")


def test_section_path_from_heading_falls_back_when_no_chapter():
    para = "TCP 是面向连接的传输层协议，提供可靠交付。"
    assert _section_path_from_heading(para, "教材核心章") == "教材核心章"


def test_extract_units_from_txt_produces_section_units(tmp_path):
    src = tmp_path / "syllabus.txt"
    src.write_text(
        "第 1 章 绪论\n\n"
        "计算机网络是把地理上分散的计算机系统通过通信线路互联起来，"
        "实现资源共享与信息传递。本章介绍课程目标、学时安排与考核方式，"
        "要求学生掌握分层体系结构与协议的基本概念。\n\n"
        "第 2 章 传输层\n\n"
        "TCP 与 UDP 是传输层两大协议。TCP 面向连接，通过三次握手建立可靠连接，"
        "序号与确认号保证数据按序到达；UDP 无连接，首部开销小，适合实时应用。\n\n",
        encoding="utf-8",
    )
    units = extract_units_from_document(src, "syllabus", doc_id="DOC1")
    assert units, "should extract units"
    assert all(u["unit_type"] == "section" for u in units)
    assert all(u["doc_id"] == "DOC1" for u in units)
    assert all(u["source_type"] == "syllabus" for u in units)
    assert [u["ordinal"] for u in units] == list(range(1, len(units) + 1))
    sections = {u["section_path"] for u in units}
    assert any("第 1 章" in s for s in sections)
    assert any("第 2 章" in s for s in sections)
    for u in units:
        for key in ("text", "native_text", "title", "locator", "low_text", "page"):
            assert key in u, f"missing key {key}"


def test_extract_units_from_md_as_online(tmp_path):
    src = tmp_path / "rfc.md"
    src.write_text("# TCP 状态机\n\n" + "状态转换规则说明。" * 40, encoding="utf-8")
    units = extract_units_from_document(src, "online", doc_id="DOC2")
    assert units
    assert all(u["source_type"] == "online" for u in units)
    assert any("状态转换" in u["text"] for u in units)


def test_extract_units_from_html_strips_tags(tmp_path):
    src = tmp_path / "wireshark.html"
    src.write_text(
        "<html><body><h1>实验指导</h1>"
        "<p>使用 Wireshark 抓包观察三次握手过程，过滤表达式为 tcp.flags.syn。</p>"
        "<script>evil()</script></body></html>",
        encoding="utf-8",
    )
    units = extract_units_from_document(src, "online", doc_id="DOC3")
    assert units
    joined = "\n".join(u["text"] for u in units)
    assert "三次握手" in joined
    assert "evil()" not in joined
    assert "<p>" not in joined


def test_extract_units_from_gbk_encoded_txt(tmp_path):
    src = tmp_path / "gbk.txt"
    src.write_bytes("第 1 章 绪论\n\n计算机网络课程教学大纲内容。".encode("gbk"))
    text = read_text_source(src)
    assert "绪论" in text
    assert "教学大纲" in text


def test_extract_units_empty_file_returns_empty(tmp_path):
    src = tmp_path / "empty.txt"
    src.write_text("   \n\n  \n", encoding="utf-8")
    assert extract_units_from_document(src, "syllabus", doc_id="D") == []


def test_extract_units_unsupported_suffix_returns_empty(tmp_path):
    src = tmp_path / "weird.xyz"
    src.write_text("whatever", encoding="utf-8")
    assert extract_units_from_document(src, "online", doc_id="D") == []


def test_extract_units_missing_file_returns_empty(tmp_path):
    src = tmp_path / "nope.txt"
    assert extract_units_from_document(src, "syllabus", doc_id="D") == []

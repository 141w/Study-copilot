from __future__ import annotations

from io import BytesIO

from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.util import Inches

from app.core.pptx_extract import extract_pptx_units


def _png(text: str = "TCP") -> bytes:
    img = Image.new("RGB", (400, 160), "white")
    d = ImageDraw.Draw(img)
    d.text((20, 50), text, fill="black")
    buf = BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _build_pptx(path):
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])

    # XML order: bottom first, top second. Extractor must order by geometry.
    bottom = slide.shapes.add_textbox(Inches(1), Inches(4.5), Inches(6), Inches(0.8))
    bottom.text = "底部文字"
    top = slide.shapes.add_textbox(Inches(1), Inches(0.6), Inches(6), Inches(0.8))
    top.text = "顶部标题"

    group = slide.shapes.add_group_shape()
    gtb = group.shapes.add_textbox(Inches(1), Inches(1.8), Inches(3), Inches(0.8))
    gtb.text = "组合形状内文字"

    table = slide.shapes.add_table(2, 2, Inches(1), Inches(2.8), Inches(6), Inches(1.2)).table
    table.cell(0, 0).text = "对比项"
    table.cell(0, 1).text = "虚电路"
    table.cell(1, 0).text = "连接"
    table.cell(1, 1).text = "必须有"

    slide.shapes.add_picture(BytesIO(_png()), Inches(8), Inches(1), Inches(2), Inches(0.8))
    prs.save(path)


def test_visual_order_group_table_and_image(tmp_path):
    path = tmp_path / "sample.pptx"
    _build_pptx(path)
    units = extract_pptx_units(path)
    assert len(units) == 1
    u = units[0]
    text = u["native_text"]
    assert text.index("顶部标题") < text.index("底部文字")
    assert "组合形状内文字" in text
    assert "| 对比项 | 虚电路 |" in text
    assert "| --- | --- |" in text
    assert u["title"] == "顶部标题"
    assert u["images"] and u["images"][0]["hash"]


def test_ocr_not_called_for_rich_slide(tmp_path):
    path = tmp_path / "sample.pptx"
    _build_pptx(path)

    def boom(*_args, **_kwargs):
        raise AssertionError("OCR should not run for a rich slide")

    units = extract_pptx_units(path, ocr_fn=boom, ocr_native_threshold=10)
    assert units[0]["ocr"] == {}


def test_ocr_low_confidence_is_filtered(tmp_path):
    path = tmp_path / "ocr_low.pptx"
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.shapes.add_picture(BytesIO(_png()), Inches(1), Inches(1), Inches(2), Inches(0.8))
    prs.save(path)

    def low_conf(*_args, **_kwargs):
        return {"text": "TCP low confidence", "confidence": 0.1, "engine": "fake"}

    units = extract_pptx_units(
        path, ocr_fn=low_conf, ocr_native_threshold=60, ocr_min_confidence=0.3
    )
    assert "[OCR]" not in units[0]["text"]
    assert units[0]["ocr"]["image_count"] == 0


def test_chapter_marker_does_not_leak_to_later_slides(tmp_path):
    path = tmp_path / "chapters.pptx"
    prs = Presentation()
    for text in ("第 1 章\n概 述", "无章号的正文", "第 3 章\n网络层"):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        tb = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(6), Inches(1))
        tb.text = text
    prs.save(path)

    units = extract_pptx_units(path)
    assert units[0]["section_path"].startswith("第 1 章")
    assert units[1]["section_path"].startswith("第 1 章")
    assert units[2]["section_path"].startswith("第 3 章")


def test_content_numeric_labels_are_kept(tmp_path):
    path = tmp_path / "numbers.pptx"
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    for i, text in enumerate(("1", "0", "0", "1")):
        tb = slide.shapes.add_textbox(Inches(1 + i * 0.4), Inches(2), Inches(0.3), Inches(0.3))
        tb.text = text
    body = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(4), Inches(0.4))
    body.text = "比特流"
    multi = slide.shapes.add_textbox(Inches(1), Inches(3), Inches(2), Inches(1))
    multi.text = "20\n字节\n固定\n首部"
    # Footer page number must still be removed by position.
    footer = slide.shapes.add_textbox(Inches(7), Inches(7.0), Inches(0.5), Inches(0.3))
    footer.text = "12"
    prs.save(path)

    units = extract_pptx_units(path)
    lines = [x.strip() for x in units[0]["native_text"].splitlines()]
    assert "比特流" in lines
    assert lines.count("1") == 2
    assert lines.count("0") == 2
    assert "20" in lines  # multi-line shape: numeric first line survives
    assert "12" not in lines  # bottom footer page number is dropped


def test_header_only_table_becomes_plain_text(tmp_path):
    path = tmp_path / "empty_table.pptx"
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    table = slide.shapes.add_table(2, 2, Inches(1), Inches(2), Inches(4), Inches(1)).table
    table.cell(0, 0).text = "目的地址"
    table.cell(0, 1).text = "源地址"
    # second row intentionally empty: drawing placeholder, not table data
    prs.save(path)

    units = extract_pptx_units(path)
    text = units[0]["native_text"]
    assert "| ---" not in text
    assert "目的地址 | 源地址" in text


def test_pua_symbols_are_normalized(tmp_path):
    path = tmp_path / "pua.pptx"
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    for i, text in enumerate(("2\uf074 \uf02d \uf064", "A\uf0c5B", "x\uf08cy")):
        tb = slide.shapes.add_textbox(Inches(1), Inches(1 + i), Inches(4), Inches(0.4))
        tb.text = text
    prs.save(path)

    text = extract_pptx_units(path)[0]["native_text"]
    assert "2τ − δ" in text
    assert "A→B" in text
    assert "\uf08c" not in text and "xy" in text


def test_vertical_flag_letters_are_merged(tmp_path):
    path = tmp_path / "flags.pptx"
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    for i, text in enumerate(("U\nR\nG", "A\nC\nK", "P\nS\nH")):
        tb = slide.shapes.add_textbox(Inches(1 + i * 1.5), Inches(1), Inches(0.4), Inches(1.2))
        tb.text = text
    prs.save(path)

    text = extract_pptx_units(path)[0]["native_text"]
    assert "URG" in text
    assert "ACK" in text
    assert "PSH" in text


def test_three_column_stack_reads_by_column(tmp_path):
    path = tmp_path / "stack.pptx"
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    title = slide.shapes.add_textbox(Inches(0.6), Inches(0.3), Inches(8.8), Inches(0.5))
    title.text = "三列协议栈"
    headers = ("OSI", "TCPIP", "FIVE")
    for c, header in enumerate(headers):
        h = slide.shapes.add_textbox(Inches(1 + c * 3), Inches(1), Inches(1.6), Inches(0.4))
        h.text = header
        for r in range(4):
            tb = slide.shapes.add_textbox(
                Inches(1 + c * 3), Inches(2 + r * 0.6), Inches(1.6), Inches(0.4)
            )
            tb.text = f"{header}-L{r}"
    cap = slide.shapes.add_textbox(Inches(0.6), Inches(5.6), Inches(8.8), Inches(0.4))
    cap.text = "底部说明"
    prs.save(path)

    lines = extract_pptx_units(path)[0]["native_text"].splitlines()
    assert lines.index("OSI") < lines.index("OSI-L0") < lines.index("OSI-L3") < lines.index("TCPIP")
    assert lines.index("TCPIP-L3") < lines.index("FIVE")
    assert lines.index("三列协议栈") < lines.index("OSI")
    assert lines.index("底部说明") > lines.index("FIVE-L3")


def test_terminal_ocr_lines_and_trusted_override():
    from app.core.pptx_extract import _ocr_relevant

    assert _ocr_relevant("  1    24 ms    24 ms    23 ms  222.95.172.1", "", "")
    assert _ocr_relevant("Trace complete.", "", "")
    assert not _ocr_relevant("收藏", "", "")


def test_trusted_ocr_override_keeps_non_domain_lines(tmp_path):
    path = tmp_path / "trusted.pptx"
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.shapes.add_picture(BytesIO(_png()), Inches(1), Inches(1), Inches(2), Inches(0.8))
    prs.save(path)

    def fake(*_args, **_kwargs):
        return {
            "text": "命令行输出\n  1  24 ms  222.95.172.1\n  1  24 ms  222.95.172.1\nTrace complete.",
            "confidence": 1.0,
            "trusted": True,
        }

    unit = extract_pptx_units(path, ocr_fn=fake, ocr_native_threshold=60)[0]
    assert "命令行输出" in unit["text"]
    assert unit["text"].count("1 24 ms 222.95.172.1") == 2
    assert "Trace complete." in unit["text"]

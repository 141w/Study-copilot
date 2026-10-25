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

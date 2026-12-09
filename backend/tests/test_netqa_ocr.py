from __future__ import annotations

from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from app.experimental.netqa.ocr import VisionOCR


def _blob() -> bytes:
    font_path = Path("/System/Library/Fonts/STHeiti Medium.ttc")
    if not font_path.exists():
        pytest.skip("Chinese system font not available")
    img = Image.new("RGB", (900, 260), "white")
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype(str(font_path), 64)
    d.text((30, 40), "TCP 三次握手", fill="black", font=font)
    d.text((30, 140), "Congestion Control", fill="black", font=font)
    buf = BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def test_vision_ocr_chinese_and_english():
    ocr = VisionOCR()
    if not ocr.available():
        pytest.skip("macOS Vision not available")
    r1 = ocr(_blob(), "png")
    assert r1["engine"] == "macos-vision"
    text = r1["text"]
    assert "TCP" in text or "三次握手" in text
    # Cache should return the same result without re-running Vision.
    r2 = ocr(_blob(), "png")
    assert r2["text"] == r1["text"]

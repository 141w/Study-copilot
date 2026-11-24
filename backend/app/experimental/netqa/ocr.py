"""OCR adapter for NetQA image-heavy slides.

Primary engine: macOS Vision (PyObjC), accurate level, zh-Hans + en-US.
No network, no external binary. Results are cached by image sha256 so repeated
runs and duplicate images cost nothing.

The OCR text is *derived* content. The extractor appends it under an explicit
``[OCR]`` marker and keeps ``native_text`` separately, so provenance remains
auditable.
"""

from __future__ import annotations

import hashlib
import json
import re
import tempfile
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

_CACHE_DIR = Path(__file__).resolve().parents[3] / ".ocr_cache"
_MIN_LINE_CONF = 0.30
_CACHE_VERSION = "v3"


_NOISE_RE = re.compile(
    r"(收藏|Google|文件查看|浏览器|多图|Photosh|Amazon|Links|点此搜索|搜索|工具\s*帮助)"
)
_URL_RE = re.compile(r"https?://", re.I)


def _clean_lines(lines: list[tuple[str, float]]) -> list[str]:
    out: list[str] = []
    for raw, _conf in lines:
        line = " ".join((raw or "").split())
        if len(line) < 2 or _URL_RE.search(line) or _NOISE_RE.search(line):
            continue
        has_cjk = bool(re.search(r"[\u4e00-\u9fff]", line))
        alnum = len(re.findall(r"[\u4e00-\u9fffA-Za-z0-9]", line))
        # Latin-only OCR often emits 2-3 letter fragments ("Do", "IS", "mS");
        # require a real word unless the line is a CJK label.
        if not has_cjk and alnum < 4:
            continue
        if not re.search(r"[\u4e00-\u9fffA-Za-z]{2,}", line):
            continue
        if line not in out:
            out.append(line)
    return out


class VisionOCR:
    """macOS Vision OCR with a disk cache.

    ``__call__(blob, ext) -> {"text", "confidence", "engine", "lines"}``
    """

    engine = "macos-vision"

    def __init__(
        self,
        languages: tuple[str, ...] = ("zh-Hans", "en-US"),
        revision: int = 2,
        min_confidence: float = _MIN_LINE_CONF,
        upscale_width: int = 1000,
        max_upscale: float = 3.0,
    ) -> None:
        self.languages = list(languages)
        self.revision = revision
        self.min_confidence = min_confidence
        self.upscale_width = upscale_width
        self.max_upscale = max_upscale
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)

    def available(self) -> bool:
        try:
            # Vision / Foundation 为 macOS pyobjc 桥，已在 pyproject 的
            # [[tool.mypy.overrides]] 中统一豁免 ignore_missing_imports。
            import Vision  # noqa: F401

            return True
        except Exception:
            return False

    def _cache_path(self, key: str) -> Path:
        return _CACHE_DIR / f"{key}.json"

    def _load(self, key: str) -> dict[str, Any] | None:
        path = self._cache_path(key)
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text("utf-8"))
            if data.get("engine") != self.engine:
                return None
            return data
        except Exception:
            return None

    def _save(self, key: str, data: dict[str, Any]) -> None:
        try:
            self._cache_path(key).write_text(
                json.dumps(data, ensure_ascii=False), encoding="utf-8"
            )
        except Exception:
            pass

    def _prepare(self, blob: bytes) -> Path:
        img: Image.Image = Image.open(BytesIO(blob))
        img = ImageOps.exif_transpose(img).convert("RGB")
        w, h = img.size
        if w <= 0 or h <= 0:
            raise ValueError("empty image")
        scale = 1.0
        if w < self.upscale_width:
            scale = min(self.max_upscale, self.upscale_width / w)
        elif w > 3000:
            scale = 3000.0 / w
        if abs(scale - 1.0) > 0.01:
            img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
        img = ImageOps.autocontrast(img)
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            tmp_path = Path(tmp.name)
        try:
            img.save(tmp_path, "PNG")
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
        return tmp_path

    def __call__(self, blob: bytes, ext: str = "png") -> dict[str, Any]:
        digest = hashlib.sha256(blob).hexdigest()
        key = (
            f"{digest}-{_CACHE_VERSION}-r{self.revision}"
            f"-{'-'.join(self.languages)}"
            f"-u{self.upscale_width}-x{self.max_upscale:g}-c{self.min_confidence:g}"
        )
        cached = self._load(key)
        if cached is not None:
            return cached

        result: dict[str, Any] = {
            "text": "",
            "confidence": 0.0,
            "engine": self.engine,
            "lines": [],
            "error": "",
        }
        tmp_path: Path | None = None
        try:
            import Vision
            from Foundation import NSURL

            tmp_path = self._prepare(blob)
            url = NSURL.fileURLWithPath_(str(tmp_path))
            handler = Vision.VNImageRequestHandler.alloc().initWithURL_options_(url, None)
            request = Vision.VNRecognizeTextRequest.alloc().init()
            request.setRecognitionLevel_(0)  # accurate
            request.setRevision_(self.revision)
            request.setRecognitionLanguages_(self.languages)
            request.setUsesLanguageCorrection_(True)
            ok, err = handler.performRequests_error_([request], None)
            if not ok:
                result["error"] = str(err)
                return result

            observations = list(request.results() or [])
            # Vision bounding boxes use bottom-left origin; sort top-to-bottom,
            # then left-to-right for reading order.
            observations.sort(
                key=lambda o: (
                    -float(o.boundingBox().origin.y),
                    float(o.boundingBox().origin.x),
                )
            )
            lines: list[tuple[str, float]] = []
            for obs in observations:
                candidates = obs.topCandidates_(1)
                if not candidates:
                    continue
                best = candidates[0]
                conf = float(best.confidence())
                if conf < self.min_confidence:
                    continue
                lines.append((str(best.string()), conf))
            cleaned = _clean_lines(lines)
            result["lines"] = cleaned
            result["text"] = "\n".join(cleaned)
            result["confidence"] = (
                round(sum(c for _, c in lines) / len(lines), 4) if lines else 0.0
            )
        except Exception as exc:  # keep ingestion running; record why
            result["error"] = f"{type(exc).__name__}: {exc}"
        finally:
            if tmp_path is not None:
                try:
                    tmp_path.unlink(missing_ok=True)
                except Exception:
                    pass

        if not result.get("error"):
            self._save(key, result)
        return result


def make_ocr() -> VisionOCR | None:
    ocr = VisionOCR()
    return ocr if ocr.available() else None

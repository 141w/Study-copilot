"""OCR audit: compare native PDF text and Vision OCR on sampled pages."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import fitz

from app.experimental.netqa.ocr import make_ocr


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--pages", type=int, nargs="+", default=[1, 30, 100])
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    ocr = make_ocr()
    doc = fitz.open(args.pdf)
    rows = []
    for page_no in args.pages:
        if page_no < 1 or page_no > len(doc):
            continue
        page = doc[page_no - 1]
        native = (page.get_text() or "").strip()
        rec = {"page": page_no, "native_chars": len(native), "ocr_available": ocr is not None, "ocr_chars": 0, "confidence": 0.0, "error": ""}
        if ocr is not None:
            try:
                pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                res = ocr(pix.tobytes("png"), "png")
                text = str(res.get("text") or "")
                rec.update({"ocr_chars": len(text), "confidence": float(res.get("confidence") or 0), "error": str(res.get("error") or ""), "sample": text[:200]})
            except Exception as exc:
                rec["error"] = str(exc)
        rows.append(rec)
    doc.close()
    if not any(r["ocr_available"] for r in rows):
        print("WARNING: OCR engine unavailable; report has no OCR comparison", file=sys.stderr)
        raise SystemExit(2)
    Path(args.out).write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(rows, ensure_ascii=False)[:1200])


if __name__ == "__main__":
    main()

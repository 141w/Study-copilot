"""第 8 版（谢希仁）教材入库的「固化」配置与工具（Phase B / A3 小样结论落地）。

依据 21-A3-TEXTBOOK-SAMPLE-CHECK 的抽检结论，把正书/释疑的页范围、跳过规则、
题干/解答隔离、单元类型等参数固化为常量 + 纯函数，供后续 `netqa_ingest.py`
（--profile ed8）与切分脚本复用，避免把页码/正则散落在各处。

注意：页码是**书页**（印刷页码），与 PDF 物理页偏移需在入库脚本里另行换算。
"""

from __future__ import annotations

import re
from typing import Any

# ── 正书（谢希仁第 8 版）页范围 ──────────────────────────────────────────
ED8_TOTAL_PAGES = 485
FRONT_MATTER_RANGE = (1, 11)        # 封面/版权/序/目录：跳过
CONTENT_RANGE = (12, 455)           # 第 1–9 章正文核心
APPENDIX_A_RANGE = (456, 471)       # 附录 A 部分习题解答：跳过（防答案泄漏）
APPENDIX_B_RANGE = (472, 482)       # 附录 B 英文缩写词：仅别名映射校准，不进主检索库
TAIL_RANGE = (483, 485)             # 尾页/索引：跳过

#: 主检索语料要跳过的书页区间（前置页 + 附录 A 答案 + 附录 B + 尾页）。
SKIP_FOR_MAIN_RANGES: tuple[tuple[int, int], ...] = (
    FRONT_MATTER_RANGE,
    APPENDIX_A_RANGE,
    APPENDIX_B_RANGE,
    TAIL_RANGE,
)

CHAPTER_COUNT = 9
MAIN_UNIT_TYPE = "section"   # retrieval.py 的 CONTINUOUS_UNITS 接受 section

#: 3 页小样校准结果（2026-12-01，见 24-ED8-PAGE-OFFSET-CALIBRATION.md）：
#: 正书 PDF 物理页 == 印刷书页，**page_offset = 0**。
#: 依据：phys12=第1章(p.12)、phys455=第9章末习题(p.455)、phys456=附录A(p.456)、
#: phys472=附录B(p.472)、phys483=附录C参考文献(p.483)。故 content 12–455 对齐，
#: 跳过 1–11 前置页与 456–485 附录/索引：保留 444 页、跳过 41 页。
DEFAULT_PAGE_OFFSET = 0

# ── 释疑/习题：题干 vs 解答 物理隔离 ────────────────────────────────────
#: 解答起始标记（行首）：【解答】/解答/【分析】/分析/解：/答：
SOLUTION_MARKER_RE = re.compile(
    r"(?m)^\s*(?:【?解答\s*】?|【?解析\s*】?|【?分析\s*】?|解\s*[:：]|答\s*[:：])"
)


def classify_page(book_page: int) -> str:
    """书页 -> 分类：frontmatter | content | appendix_a | appendix_b | tail | out_of_range。"""
    if book_page < 1 or book_page > ED8_TOTAL_PAGES:
        return "out_of_range"
    if FRONT_MATTER_RANGE[0] <= book_page <= FRONT_MATTER_RANGE[1]:
        return "frontmatter"
    if CONTENT_RANGE[0] <= book_page <= CONTENT_RANGE[1]:
        return "content"
    if APPENDIX_A_RANGE[0] <= book_page <= APPENDIX_A_RANGE[1]:
        return "appendix_a"
    if APPENDIX_B_RANGE[0] <= book_page <= APPENDIX_B_RANGE[1]:
        return "appendix_b"
    return "tail"


def should_skip_for_main(book_page: int) -> bool:
    """是否应从主检索语料中跳过该页。"""
    return any(lo <= book_page <= hi for lo, hi in SKIP_FOR_MAIN_RANGES)


def split_qa(text: str) -> dict[str, str]:
    """把「题干 + 解答」文本按首个解答标记切成 question / answer。

    无解答标记时：question=原文，answer 为空串（表示仅有题干）。
    """
    raw = text or ""
    m = SOLUTION_MARKER_RE.search(raw)
    if not m:
        return {"question": raw.strip(), "answer": ""}
    question = raw[: m.start()].strip()
    answer = raw[m.end():].strip()
    return {"question": question, "answer": answer}


def main_corpus_config() -> dict[str, Any]:
    """导出给入库脚本的固化配置。"""
    return {
        "edition": "8th",
        "corpus_version": "netqa_v2_ed8",
        "total_pages": ED8_TOTAL_PAGES,
        "content_range": list(CONTENT_RANGE),
        "skip_ranges": [list(r) for r in SKIP_FOR_MAIN_RANGES],
        "appendix_a_range": list(APPENDIX_A_RANGE),
        "appendix_b_range": list(APPENDIX_B_RANGE),
        "chapter_count": CHAPTER_COUNT,
        "main_unit_type": MAIN_UNIT_TYPE,
        "default_page_offset": DEFAULT_PAGE_OFFSET,
        "qa_isolation": {"solution_marker_regex": SOLUTION_MARKER_RE.pattern},
    }

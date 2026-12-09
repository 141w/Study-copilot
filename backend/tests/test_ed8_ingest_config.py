"""Phase B：第 8 版入库固化配置（页范围/跳过/QA 隔离）单测。"""

from __future__ import annotations

from app.experimental.netqa import ed8_ingest_config as ed8cfg


def test_classify_page_boundaries():
    assert ed8cfg.classify_page(1) == "frontmatter"
    assert ed8cfg.classify_page(11) == "frontmatter"
    assert ed8cfg.classify_page(12) == "content"
    assert ed8cfg.classify_page(455) == "content"
    assert ed8cfg.classify_page(456) == "appendix_a"
    assert ed8cfg.classify_page(471) == "appendix_a"
    assert ed8cfg.classify_page(472) == "appendix_b"
    assert ed8cfg.classify_page(482) == "appendix_b"
    assert ed8cfg.classify_page(483) == "tail"
    assert ed8cfg.classify_page(485) == "tail"
    assert ed8cfg.classify_page(0) == "out_of_range"
    assert ed8cfg.classify_page(999) == "out_of_range"


def test_should_skip_for_main():
    for p in (1, 11, 456, 471, 472, 482, 485):
        assert ed8cfg.should_skip_for_main(p) is True, p
    for p in (12, 100, 455):
        assert ed8cfg.should_skip_for_main(p) is False, p


def test_split_qa_with_marker():
    txt = "问题1-2 什么是协议？\n【解答】协议是通信双方必须遵守的规则。"
    r = ed8cfg.split_qa(txt)
    assert "什么是协议" in r["question"] and "通信双方" in r["answer"]
    txt2 = "题干内容\n解：这里是解答内容"
    r2 = ed8cfg.split_qa(txt2)
    assert r2["question"] == "题干内容" and r2["answer"] == "这里是解答内容"


def test_split_qa_without_marker():
    r = ed8cfg.split_qa("只有题干没有解答")
    assert r["question"] == "只有题干没有解答" and r["answer"] == ""
    assert ed8cfg.split_qa("")["question"] == ""


def test_main_corpus_config_shape():
    cfg = ed8cfg.main_corpus_config()
    assert cfg["edition"] == "8th"
    assert cfg["corpus_version"] == "netqa_v2_ed8"
    assert cfg["content_range"] == [12, 455]
    assert cfg["chapter_count"] == 9
    assert cfg["default_page_offset"] == 0
    assert len(cfg["skip_ranges"]) == 4
    assert "solution_marker_regex" in cfg["qa_isolation"]

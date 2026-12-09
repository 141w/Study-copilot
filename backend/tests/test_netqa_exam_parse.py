from __future__ import annotations

from types import SimpleNamespace

from scripts.netqa_exam_ingest import (
    build_documents_units_chunks,
    build_stats,
    parse_exam_markdown,
    validate_questions,
)

SAMPLE = """# 408 计算机网络真题分类汇编

## 一、计算机网络体系结构

### 2026 · 第 33 题（单选，2 分）

**考点**：分层体系结构的作用

下列关于分层网络体系结构的叙述中，错误的是（）

- A. 有利于标准化
- B. 层次越多效率越高
- C. 有利于各层技术独立演化
- D. 降低网络复杂度

**答案：B**（分层越多不一定效率越高）

---

### 2025 · 第 33 题（单选，2 分）

**考点**：电路交换与分组交换

某网络拓扑如题 33 图所示，H1 向 H2 发送文件。设三种交换方式所需时间分别为 t1、t2、t3，则三者关系是（　）。

> ⚠️ 原资料缺 A–D 选项；题干已据原卷补全。答案 B 对应 t报文 > t分组 > t电路。

**答案：B**

---

## 七、综合应用题

### 2025 · 第 47 题（综合，9 分）

**考点**：卫星链路时延、GBN、子网划分

租用卫星链路连接 R1 和 R2，轨道高度 36000 km。

（1）单向传播时延是多少？

（2）发送窗口至少为多少？

**参考答案（N诺）**：

（1）240 ms。

（2）8。

---

### 2016 · 第 41 题（综合，9 分）

**考点**：TCP 窗口与连接释放

H3 向服务器 S 发送数据，MSS=1KB。

（1）第二次握手的 SYN 和 ACK 值是多少？

（2）发送窗口为 0 时序号是多少？

**答案**：原资料未附答案与解析，需对照原卷完成。

---

## 八、逐年索引

| 年份 | 题量 |
| --- | ---: |
| 2026 | 9 |
"""


def test_parse_mcq_comp_and_answer_isolation():
    qs = parse_exam_markdown(SAMPLE, source="sample.md")
    by_id = {q["id"]: q for q in qs}
    assert len(qs) == 4
    assert {q["qtype"] for q in qs} == {"mcq", "comp"}

    mcq = by_id["exam:2026:33:mcq"]
    assert mcq["answer"] == "B"
    assert mcq["answer_note"] == "分层越多不一定效率越高"
    assert len(mcq["options"]) == 4
    assert "**答案" not in mcq["content"]
    assert "分层越多不一定效率越高" not in mcq["content"]
    assert mcq["chapter"] == "一、计算机网络体系结构"

    missing = by_id["exam:2025:33:mcq"]
    assert "options_incomplete" in missing["flags"]
    assert "答案 B 对应" not in missing["content"]
    assert "答案" not in " ".join(missing["notes"])
    assert "答案 B 对应" in missing["answer_note"]
    assert missing["answer"] == "B"
    assert missing["text"] == missing["content"]
    assert missing["unit_title"].startswith("2025 第 33 题")

    comp = by_id["exam:2025:47:comp"]
    assert comp["answer"].startswith("（1）240 ms")
    assert len(comp["subquestions"]) == 2
    assert comp["shared_stem"].startswith("租用卫星链路")
    assert "参考答案" not in comp["content"]
    assert comp["section_path"] == "七、综合应用题"

    no_answer = by_id["exam:2016:41:comp"]
    assert no_answer["answer"] == ""
    assert "no_answer" in no_answer["flags"]
    assert len(no_answer["subquestions"]) == 2


def test_validate_counts_flags_and_hashes():
    qs = parse_exam_markdown(SAMPLE, source="sample.md")
    stats = validate_questions(qs)
    assert stats["questions"] == 4
    assert stats["mcq"] == 2
    assert stats["comp"] == 2
    assert stats["unique_year_qno"] == 4
    assert stats["answered"] == 3
    assert stats["no_answer"] == ["exam:2016:41:comp"]
    assert stats["missing_options"] == ["exam:2025:33:mcq"]
    assert stats["answer_marker_leaks"] == []
    assert stats["answer_not_in_options"] == []
    assert all(q["content_hash"] for q in qs)


def test_build_units_chunks_and_answer_isolation(monkeypatch):
    monkeypatch.setattr(
        "scripts.netqa_exam_ingest.ChunkConfig",
        lambda: SimpleNamespace(max_tokens=128, overlap_tokens=0, min_chars=20),
    )
    monkeypatch.setattr(
        "app.experimental.netqa.chunking.embedder.count_tokens",
        lambda text: len(text.split()),
    )
    qs = parse_exam_markdown(SAMPLE, source="sample.md")
    docs, units, chunks = build_documents_units_chunks(
        qs, source_name="sample.md", source_sha="abc"
    )
    assert len(docs) == 3  # 2016, 2025, 2026
    assert len(units) == 4
    assert chunks
    assert all(c["token_count"] <= 128 for c in chunks)
    assert all(c["low_text"] is False for c in chunks)
    assert all("**答案" not in c["content"] for c in chunks)
    assert all("参考答案" not in c["content"] for c in chunks)
    assert all(c["metadata"].get("question") for c in chunks)
    assert {c["unit_type"] for c in chunks} == {"question"}

    unit_text = {(u["doc_id"], u["ordinal"]): u["text"] for u in units}
    for c in chunks:
        text = unit_text[(c["doc_id"], c["unit_ordinal"])]
        assert c["content"] == text[c["unit_char_start"]:c["unit_char_end"]]

    comp = [c for c in chunks if c["metadata"].get("qtype") == "comp"]
    assert comp
    stats = build_stats(qs, docs, units, chunks, validate_questions(qs))
    assert stats["documents"] == 3
    assert stats["units"] == 4
    assert stats["coordinate_invariant_failures"] == 0
    assert stats["max_token_failures"] == 0
    assert stats["answer_marker_leaks_in_chunks"] == []

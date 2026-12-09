# 408 题库结构化（netqa_exam_v1）

> 日期：2026-10-26  
> 源文件：`netqa_corpus/03-真题/408计算机网络真题分类精编（2016–2026）.md`  
> 产物：`netqa_corpus/_derived/netqa_exam_v1/{questions,units,chunks}.jsonl`、`stats.json`  
> `questions_sha256`：`cd6999eca966e33e93a28566decc8ca6e110313798e5b98ec7cbf40bae31a935`  
> `chunks_sha256`：`71eac92db7661427e483856d7c79879309961f4481081b07a339805cad13cc28`  
> 解析器：`backend/scripts/netqa_exam_ingest.py`；测试：`backend/tests/test_netqa_exam_parse.py`

## 1. 结果

| 项 | 值 |
|---|---:|
| 题目总数 | **99** |
| 单选 / 综合 | **88 / 11** |
| 有答案 | **98** |
| 无答案 | **1**（2016 #41 综合） |
| 四选项齐全 | **87 / 88** |
| 缺选项 | **1**（2025 #33，原资料缺 A–D，题干预告已注明） |
| 答案泄漏（答案/解析进入 `content`） | **0** |
| 答案不在选项内 | **0** |
| 依赖原卷图/表 | **21** |
| 综合题缺共享题干 | **0** |
| 综合题缺子问 | **0** |
| 内容字符 min / median / max | 64 / 141 / 467 |
| 入库 documents / units / chunks | **11 / 99 / 159** |
| 可建向量 chunks | **159** |
| chunk token min / median / max | 22 / 94 / 128 |
| 坐标回查失败 / 超 token 失败 | **0 / 0** |
| chunk 级答案泄漏 | **0** |

按章：一 10、二 9、三 21、四 23、五 15、六 10、七 11（合计 99）。  
按年：2016–2026 每年 9 题（8 单选 + 1 综合）。

## 2. 记录结构

`questions.jsonl` 每行一题，关键字段：

| 字段 | 说明 |
|---|---|
| `id` | `exam:{year}:{qno}:{mcq\|comp}` |
| `doc_id` | 按年份生成，一册一年；`ordinal=qno` 在年内唯一 |
| `unit_type` | 固定 `question` |
| `year` / `qno` / `qtype` / `score` | 年份、题号、题型、分值 |
| `chapter` / `section_path` | 章节目录，如“四、网络层” |
| `topics` | `考点` 拆分 |
| `content` / `text` | **可检索文本**：题干 + 选项；综合题为共享题干 + 全部子问 |
| `shared_stem` | 综合题的共享背景（拓扑/参数/前提） |
| `subquestions` | 综合题子问列表（`no` + `text`） |
| `options` | 单选 A–D 选项字典 |
| `answer` | 单选为字母；综合题为参考答案；2016 #41 为空 |
| `answer_letter` / `answer_note` | 单选答案字母与答案旁注/解析 |
| `analysis` | 单选为答案旁注；综合题为参考答案 |
| `notes` | 缺图/缺项/补录说明（不含答案旁注） |
| `flags` | `options_incomplete` / `no_answer` / `figure_dependent` / `answer_transcribed` / `stem_reconstructed` |
| `content_hash` | `sha256(content)`，用于去重与审计 |

## 3. 答案隔离

- `content` 只含题干 + 选项（或综合题共享题干 + 子问）；`**答案**` / `**参考答案**` 行在解析阶段被移出。
- 题干中的 `> ⚠️` 说明进入 `notes`；若说明里带答案旁注，会把“答案…”部分拆到 `answer_note`，不留在 `notes`。
- 校验：`answer_marker_leaks=0`；`answer_not_in_options=0`；2016 #41 明确为空答案，不伪装成已答。

## 4. 限制与下一步

1. 2025 #33 原资料缺 A–D，当前只有题干与答案 B；做评测前需从原卷补选项。
2. 2016 #41 无答案；不能用于自动判分。
3. 21 题依赖原卷图/表；纯文字版不能单独作为“图题”证据，需补图或标注 `figure_dependent`。
4. 已切块并写入 `exp_netqa_units` / `exp_netqa_chunks`：`unit_type=question`，`ordinal=qno`，一册一年。当前 DB 总计 20 docs / 1,767 units / 2,820 chunks / 2,648 embedded（含 9 份课件）。
5. 408 与课件共用同一组 exp 表，但通过 `exp_netqa_documents.source_type` 区分；`retrieval.search(..., source_type="slides")` 为默认，查题库需显式 `source_type="exam"`。尚未建独立物理表/独立 HNSW 索引。
6. 综合题**没有把完整 shared_stem 前缀到每个子块**：多数题 `shared_stem` 单独就有 99–175 token，加子问会超过 128；当前做法是 shared_stem 独立成 chunk，检索命中任一子块时按 `unit_type=question` 展开整题全部 seq，因此上下文仍包含共享背景。若后续要单块独立使用，需要再做“压缩前缀”或放宽 token 上限。

## 5. 复现

```bash
cd backend
PYTHONPATH=. python3 scripts/netqa_exam_ingest.py \
  --source ../graduation-design/netqa_corpus/03-真题/408计算机网络真题分类精编（2016–2026）.md \
  --out ../graduation-design/netqa_corpus/_derived/netqa_exam_v1   --write-db
```

产物哈希见 `netqa_exam_v1/stats.json` 的 `questions_sha256` / `chunks_sha256`。

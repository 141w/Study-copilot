# 教学本体 v0（netqa_ontology_v0）

> 日期：2026-10-26  
> 依据：`05-ONTOLOGY-CONSTRUCTION-SPEC.md` §3.1–3.4、`01-GRADUATION-THESIS-PLAN.md` §3.3  
> 产物：`netqa_corpus/_derived/netqa_ontology_v0/{concepts,relations,chunk_concepts}.jsonl`、`stats.json`、`cq_report.md`  
> 代码：`backend/app/experimental/netqa/ontology.py`、`backend/scripts/netqa_ontology_build.py`  
> 测试：`backend/tests/test_netqa_ontology.py`（8 例）  
> 迁移：`c5d6e7f8a9b0_exp_netqa_ontology.py`（新增 3 张表）

## 1. 结果

| 项 | 值 |
|---|---:|
| 词表概念 | **208**（CONCEPT 136 / ALGORITHM 54 / HARDWARE 7 / DATASTRUCTURE 3 / STATE 8，另含别名共 376 条）〔2026-10-28 更正：原记 130/35/8/4/6 求和仅 183，与 `seed_concepts.json` 和 `stats.json` 的 `concept_types` 均不符，现按二者实测值改正〕 |
| 标注 chunk | **2,498 / 2,820（覆盖 88.6%）** |
| 标注关系（chunk→concept） | **7,462**，平均每块 2.99 个概念 |
| 被语料用到的概念 | **198 / 208**（10 个未被命中，见 §5） |
| 候选关系 | **458**（PrerequisiteOf 433 / ContrastsWith 19 / SolvesProblem 6） |
| 强关系 / 弱关系 | **39 / 419**（注：该统计覆盖全部 458 条边，weak 含 19 条 ContrastsWith + 6 条 SolvesProblem；weak **先修**边实为 394 = 433−39。初稿表 3-2 写作「强/弱先修边」属标签错，见 `12-LITERATURE-AUDIT.md` T14） |
| 图中环 | **0** |
| 传递约简删除 | **0**（无冗余直连边） |
| 关系状态 | 全部 `pending`（未做 LLM 复判，不参与检索路由） |
| 5 项 CQ 候选覆盖 | **5/5 pass** |

## 2. 关系来源（多信号融合）

| 信号 | 条数 | 说明 |
|---|---:|---|
| `chapter_order_cooccurrence` | 400 | 弱信号：两概念同块共现且章节号递增，只生成有向候选 |
| `layer_stack` | 21 | 强信号：课件协议栈页（以太网/IP/TCP/HTTP 同页出现）按层序建边 |
| `curated_prerequisite` | 8 | 人工校准的先修对（如 序号/确认/滑动窗口/RTT → 拥塞控制） |
| `exam_contrast` | 10 | 强证据：408 题目中同时出现的一对易混概念，附题目 ID |
| `curated_pair` | 9 | 易混对但语料中无题证据，仅入 pending |
| `curated_mapping` | 6 | 算法→问题映射（慢开始/拥塞避免/快重传→拥塞崩溃、CRC→比特差错、NAT→地址枯竭、不重数→重放攻击） |
| `definition_phrase` | 1 | 句式强信号：“基于 X 实现 Y / 在 X 的基础上 / X 是 Y 的前提 / Y 依赖于 X” |

证据留存：PrerequisiteOf 记 `evidence_chunk_ids`，ContrastsWith 记 `evidence_question_ids`，可回到具体切片/题目。

## 3. 0-LLM 标注

- 匹配：最长匹配优先、非重叠扫描；同一别名映射到多个概念时**跳过**（当前词表已消歧，测试断言别名一对一）。
- 打分：`weight = 出现次数 + 标题命中(+2) + 定义句命中(+1)`；单块最多保留 8 个概念（对应 05 规范 ≤8）。
- 命中最高的前 15 个概念：服务、协议、路由器、IP、互联网、TCP、IPv4、帧。

## 4. 图质量护栏

- **防环**：强关系子图做 DFS 环检测 → 0 环。
- **传递约简**：强关系中去掉可由多跳推导的直连边 → 本轮删除 0 条（候选本身已无冗余）。
- **状态机**：全部候选写 `status=pending`，`confidence` 记录信号强度；未做 LLM 终审前不参与检索路由。

## 5. 已知缺口

1. **10 个概念未被语料命中**：端到端原则、量化、IPv4 地址枯竭、尽力而为交付、链路状态算法、SLAAC、邻居发现、热土豆路由、拥塞崩溃、端到端加密——多为教材文字或题干缩写，课件里没有对应表述。
2. **强信号偏薄**：`definition_phrase` 只命中 1 条，说明课件基本不写“基于 X 实现 Y”这类显式依赖句；强关系主要靠 `layer_stack` 与人工校准。
3. **未做 LLM 复判**：458 条关系全部 pending，尚无“终审信号”。
4. **CQ 覆盖是候选级**：5 项 CQ 的 pass 表示“图里能查到候选边”，不等于关系已被验证为真。

## 6. 复现

```bash
cd backend
alembic upgrade head
PYTHONPATH=. python3 scripts/netqa_ontology_build.py \
  --exam ../graduation-design/netqa_corpus/_derived/netqa_exam_v1/questions.jsonl \
  --out ../graduation-design/netqa_corpus/_derived/netqa_ontology_v0 \
  --write-db
```

入库后：208 概念 / 458 关系（pending）/ 7,462 标注。

## 7. 下一步

1. 补词表：把 10 个未命中概念与课件实际用词对齐（如“拥塞崩溃”↔“拥塞”/“碰撞信道”），并扩到 05 规范要求的 500–800 词。
2. 强关系增信：对 `pending` 候选跑 LLM 结构化复判（05 §3.3 终审信号），过阈值再转 `active`。
3. 用 `chunk_concepts` 做共现统计升级：从“同块共现”升级为“跨块 Jaccard”，给弱候选排序。
4. 关系接入检索：先在实验通道里用 `active` 边做先修回溯与对比消歧，与基线做消融。

# 仲裁与金标组装规范（AI 仲裁，非人工）

> 本目录下所有判定均为 **AI 评审 / AI 仲裁**。禁止任何 human、human_verdict、human_note、人工 κ、人工标注 表述。禁止声称本批金标由人工判定。

## 1. 仲裁通道（channel E）的输入

| 输入 | 说明 |
|---|---|
| `channels/blind_packet.md` | 24 条边的端点、关系类型、教材片段（唯一一手证据来源） |
| `review_evidence.md` | 同一批片段的完整版，可读更长的上下文（**只能用原文片段，不得引用学科常识**） |
| `ai_review_A.csv` / `ai_review_B.csv` | 既有两路 AI 评审的 verdict 与 note（可看，但只作为"被复核对象"） |
| `channels/channel_C_review.csv` / `channel_D_review.csv` | 两路独立复核通道结论（可看） |
| `RUBRIC.md` | 修正后的关系边界 |

仲裁**不是投票**：C/D/A/B 谁对谁错由片段原文决定。若四方给出 2:2，或三方一致但与片段相反，必须以片段为准并在 note 中写明"票数与证据不一致"。

## 2. adjudication.csv（14 条分歧专用）

绝对路径：`graduation-design/blind-review/adjudication.csv`
编码 UTF-8，表头固定为：

```csv
edge_id,source_name,target_name,relation_type,verdict,evidence_readable,evidence_quote,note,channel_A,channel_B,channel_C,channel_D,arbiter_rule,ai_consensus
```

字段约束：
- `verdict` ∈ `correct` / `uncertain` / `wrong`
- `evidence_readable` ∈ `0` / `1`；凡 `verdict=uncertain` 必须为 `0`，且 `evidence_quote` 写 `无`
- `evidence_quote`：从 `review_evidence.md` / `blind_packet.md` **逐字**摘录的 ≤40 字原文（可含 OCR 乱码原样），禁止改写、禁止用"教材指出……"这类转述
- `note`：≤80 字，说明"片段如何支持/否证该关系"，必须落在类型边界上（方向、器件口径、State 口径、先修 vs 并列）
- `channel_A/…/channel_D`：各自原始 verdict 原样填入
- `arbiter_rule`：本次判定触发的一条规则编号，取值固定为 `R1_方向反` / `R2_器件非实现` / `R3_目标非State` / `R4_并列非先修` / `R5_片段仅共现` / `R6_片段明确支持` / `R7_片段不可读` / `R8_子类非实现` / `R9_使用非实现`
  - `R8`：target 是 source 的子类/变体（is-a），不是实现关系（例：NAPT 是使用端口号的 NAT）
  - `R9`：片段只说明调用、查找、承载、依赖，未说明"由 target 算法实现"（例：BGP 协议交换路由信息 ≠ 路由选择由该协议算法实现）
- `ai_consensus`：`unanimous`（四路一致）/ `majority`（三路一致）/ `split`（2:2）/ `arbiter_overrides`（仲裁与多数相反）

## 3. spotcheck.csv（10 条抽检专用）

绝对路径：`graduation-design/blind-review/spotcheck.csv`
样本固定为 `channels/spotcheck_ids.json` 的 10 条（seed=20261203，按 5 类关系分层，每类 ≥1）。表头固定：

```csv
edge_id,source_name,target_name,relation_type,A_verdict,B_verdict,C_verdict,D_verdict,arbiter_verdict,ab_hit,ai_all_wrong,evidence_readable,evidence_quote,note
```

- `ab_hit` ∈ `0/1`：以 `arbiter_verdict=correct` 为命中；A/B 原本都判 correct，若仲裁也判 correct 则 1，否则 0
- `ai_all_wrong` ∈ `0/1`：`ab_hit=0` 时为 1（即 A、B 一起判错，且 C/D 也未纠正，或 C/D 纠正但 A/B 一致错）
- 抽检命中率 = sum(ab_hit)/10，必须写进 `kappa_ai.md` 与 README

## 4. 金标组装

- `gold_subgraph.jsonl`：**只收** `verdict=correct` 的边。每行：
  `{"source_id","target_id","relation_type","edge_id","review":"AI_arbitrated_correct","channels":"A,B,C,D,E"}`
  - 来源范围：86 条评审域中所有经仲裁确认 correct 的边 = 24 条抽检里仲裁 correct 的 + 14 条分歧里仲裁 correct 的 + 其余 62 条（A/B 一致 correct、但不在 24 条初筛里）**必须逐条复核后才可入金标**
  - 若时间/证据不足以复核这 62 条，必须在 README 写明"金标仅覆盖 24 条已复核边（14 分歧 + 10 抽检），其余 62 条未复核不入金标"，不得把未复核边直接塞进金标
- `negative_edges.csv`：`verdict=wrong` 的边，表头 `edge_id,source_id,target_id,relation_type,evidence_quote,note`，用于封闭域评测负例
- `uncertain` 一律不入金标，也不入负例，单独在 README 统计
- **不得覆盖** `gold_subgraph.v0.jsonl` 与 `gold_subgraph.preliminary.jsonl`

## 5. kappa_ai.json / kappa_ai.md

必须包含，且每节明确标注样本量 n：
- `A_vs_B`（n=86）：二元 κ（correct vs 非）、三类 κ —— 复用既有 `compute_kappa.py` 口径
- `C_vs_D`（n=24）：二元 + 三类
- `A_vs_C`、`B_vs_D`（n=24）
- `three_way_full_agreement`（A、B、C 三者完全一致的比例，n=24）
- 文件首行写：`AI 评审 κ（inter-rater reliability among AI review channels），非人工 κ；本批无人工标注。`
- md 中必须报告 10 条抽检命中率与 `ai_all_wrong` 条目清单

## 6. 汇报口径

任何给用户的汇报都用：`AI 评审通道 A/B/C/D + AI 仲裁通道 E`。不得写"两位评审"“导师仲裁”“人工复核”。

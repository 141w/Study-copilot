# 通道评审规范（AI 评审，非人工）

> 本目录所有评审均为 **AI 评审通道**，不存在人工标注、人工 κ 或人工仲裁。任何产物不得出现 human / human_verdict / 人工 等字样。

## 1. 输入（只允许读这些）

| 文件 | 用途 |
|---|---|
| `channels/blind_packet.md` | 本通道要判的 24 条边：端点、关系类型、教材片段（已按固定种子打乱，且**不区分**分歧/抽检） |
| `../RUBRIC.md` | 判定细则；§2.1（PartOf / ImplementedBy 方向与器件口径）为**修正后**版本，以此为准 |

关系方向的唯一权威定义在 `backend/app/experimental/netqa/llm_extractor.py` 的 `EXTRACTOR_SYSTEM_PROMPT`，可由通道自行只读查看，用于确认类型边界：
- PartOf：source 是 target 的组成部分
- ImplementedBy：source 机制由 target 算法/数据结构实现；**物理器件（路由器/交换机等）不算实现**
- SolvesProblem：target 必须是 State（故障/异常状态）
- PrerequisiteOf：source 是 target 的先修
- ContrastsWith：对称，易混需对比

## 2. 禁止

- 不得打开 `ai_review_A.csv`、`ai_review_B.csv`、`disputed_edges.csv`、`kappa_report.*`、`gold_subgraph.preliminary.jsonl`、`gold_subgraph.v0.jsonl`，也不得查看其它通道的 `channel_*.csv`。
- 不得与其它通道交流任何结论；不得因为"两边应该一致"而调整判定。
- 不得用学科常识补证；不得写"根据常识""一般来说""教材通常"。

## 3. 输出

`channels/channel_<X>_review.csv`（UTF-8，逗号分隔，带表头，**24 行全判**，按 `edge_id` 升序）：

```csv
edge_id,verdict,evidence_readable,note
E005,uncertain,0,证据：“网络拥塞往往是由许多因素引起的”；片段只描述拥塞成因未说明该算法解决拥塞；依据：第5章 拥塞控制
```

- `verdict` ∈ `correct` / `uncertain` / `wrong`
- `evidence_readable` ∈ `0` / `1`
- `note`：一句话，≤80 字，固定句式：`证据：“<≤20字原文引文或无>”；<判定理由>；依据：<图号/式号/小节>`
  - 引文必须逐字来自片段（可含 OCR 乱码原样）；找不到引文写 `证据：无`
  - 页码无从得知时写小节名或图号/式号（如 `图5-24`、`式5-7`、`第5章 拥塞控制`），不得编造页码

## 4. 判定纪律（严格执行）

1. **片段明确支持**关系类型与方向 → `correct`，`evidence_readable=1`
2. **片段沉默**（只提到两个概念、或只提到使用/相关/并列）→ `uncertain`，`evidence_readable=0`；这是本批的主要陷阱，不要为了"看起来合理"判 correct
3. **片段给出反证**（方向相反、把器件当实现、把协议当问题状态、把并列当先修）→ `wrong`
4. 端点类型与关系类型结构性冲突（例如 target 明显不是 State 而关系是 SolvesProblem）→ 片段有反证判 `wrong`，无证据则 `uncertain`
5. 片段读不通 / OCR 乱码严重 / 与端点无关 → `uncertain`，`evidence_readable=0`

## 5. 方法留痕

`channels/channel_<X>_method.md`，包含：
- 协议名称与决策步骤（本通道的提示策略）
- 一句话声明：`AI 评审通道，逐边单次判定，无采样，temperature=0 等价`
- 评判顺序与耗时

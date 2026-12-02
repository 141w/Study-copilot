# 金标子图盲审判定细则（A/B 通用，评审前必读）

## 1. 背景与范围
- 本批待评审边共 **86 条**：覆盖《计算机网络（第8版）》第4章（网络层）与第5章（运输层）的候选关系。
- 评审只判“**教材语义是否成立**”，不看程序是否已收录。请**独立判定**，A/B 不得交流答案。
- 每个边只判一个结论：
  - `correct`：关系类型与方向都正确、教材可支持；
  - `uncertain`：证据不足/存在歧义/拿不准；
  - `wrong`：关系类型或方向错误，或教材明确不支持。
- `evidence_readable`：填 `1` 表示你知道教材/资料中可找到支撑原文，`0` 表示找不到或不确定。
- `note`：一句话理由或教材页码/章节（可留空）。

## 2. 关系类型边界（避免 κ 偏低）
| 类型 | 定义 | 判 correct 的条件 | 常见误判 |
|---|---|---|---|
| **PrerequisiteOf** | 学 B 之前必须先掌握 A（A→B） | 无 A 则 B 难以理解/推演 | 把“相关/并列”当先修 |
| **ContrastsWith** | 两个概念易混、需对比区分（对称） | 存在真实混淆风险（同类/同名易错） | 把“补充/组合”当对比 |
| **PartOf** | B 是 A 的组成部分/子模块（A→B） | 组成关系明确（非“类别归属”） | 把“是一种(is-a)”当组成 |
| **ImplementedBy** | 抽象机制 A 由具体算法/器件 B 实现（A→B） | A 是机制、B 是其落地实现 | 把“调用/使用”当实现 |
| **SolvesProblem** | A 用于解决异常/问题状态 B（A→B） | **B 必须是 State（故障/异常状态）** | 把协议/算法当“问题状态” |

> 方向很重要：A→B 与 B→A 是不同边；`PrerequisiteOf` 与 `PartOf` 方向写反即判 wrong。

## 3. 流程
1. 拿 `gold_review_A.csv` 或 `gold_review_B.csv`（每人一份，内容相同）；
2. 按 `edge_id` 逐行填写 verdict / evidence_readable / note；
3. 保存后运行 `python compute_kappa.py gold_review_A.csv gold_review_B.csv`；
4. 输出 `kappa_report.json` / `kappa_report.md`（含 2×2 与 3 类 κ、分歧清单）。
5. 分歧项由第三人（导师）按教材原文仲裁，写进 `adjudication.md`，合并为正式 `gold_subgraph.jsonl`。

## 4. 合格线
- 二元 κ（correct vs 非 correct）目标 **≥ 0.6**；
- 若 < 0.6，先对齐本细则与分歧样例，再重评一轮。

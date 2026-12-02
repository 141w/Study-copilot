# 金标双人盲审包（Phase 1.2 / S1-9）

## 文件
| 文件 | 用途 |
|---|---|
| `gold_review_A.csv` / `gold_review_B.csv` | 评审 A/B 各一份，填写 verdict/evidence_readable/note |
| `review_manifest.json` | 内部映射：edge_id → 端点/类型/来源集合（评审时不要给评审人看） |
| `RUBRIC.md` | 判定细则（必须先读） |
| `compute_kappa.py` | 填完后计算 Cohen κ 并输出分歧 |
| `gold_subgraph.v0.jsonl` | 候选边原始集（59 条） |

## 步骤
1. 把 `RUBRIC.md` + `gold_review_A.csv` 给评审 A，`gold_review_B.csv` 给评审 B（互相独立）。
2. 各自按行填 `correct / uncertain / wrong`，evidence_readable 填 0/1。
3. 运行：
   ```bash
   cd graduation-design/blind-review
   python compute_kappa.py gold_review_A.csv gold_review_B.csv
   ```
4. κ≥0.6 后，仲裁分歧 → 生成正式 `gold_subgraph.jsonl`（覆盖 59 候选 + 新增边）。
5. 用正式金标重跑：
   ```bash
   cd backend
   PYTHONPATH=. python scripts/netqa_ontology_v2_run.py --step intrinsic-eval --gold ../graduation-design/blind-review/gold_subgraph.jsonl
   ```

> 注意：v0 金标由 v1 active 边导出，**不是独立金标**；正式金标必须由评审依据教材原文独立判定。

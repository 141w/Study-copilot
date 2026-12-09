# Phase 1.2 · 金标子图与双人盲审准备（2026-12-02）

> 对应 27 号计划 Phase 1.2。目标：为 Phase 2 的「构建期内在评测（B-Rule vs B-LLM vs B-Hybrid + Cohen's κ）」提前锁定金标范围、产出候选骨架、备好评审分工与判定细则，避免寒假临时手标赶工。

## 一、金标章节范围（已锁定）
- **第 4 章 网络层** + **第 5 章 运输层**。
- 概念按**显式 ID 清单**锁定（注意：v1 `exp_netqa_concepts.section_path` 目前全为空，无法用 section_path 自动分章，故用 ID 清单固化，避免歧义）：
  - 第 4 章网络层：**42** 个概念；
  - 第 5 章运输层：**31** 个概念；
  - 合计 **73** 个概念。
- 完整 id→name 清单见 `blind-review/ch45_scope.json`。

## 二、金标候选骨架（自动生成，待人工终审）
- 文件：`blind-review/gold_subgraph.v0.jsonl`（**candidate** 状态，非最终金标）。
- 来源：v1 本体中**两端均在上述 73 概念内**的 `status='active'` 关系，共 **59 条**候选边。
- 每条字段：`edge_id, source_id, target_id, relation_type, strength, review_status="candidate", note`。
- 同时已导出纯三元组版到 `_derived/phase_c/blind_review/gold_subgraph.jsonl`，供 `netqa_ontology_v2_run.py --step intrinsic-eval` 直接读取。

> **重要**：候选 ≠ 金标。必须经双人独立盲审裁定（正确/存疑/错误）后，才可写为正式 `gold_subgraph.jsonl`（决定 P/R/F1 与 κ）。

## 三、评审分工与纪律（参照 23 号模板）
| 角色 | 人选 | 职责 |
|---|---|---|
| 评审 A | 本人 | 独立判定全部候选边 |
| 评审 B | **待联系 1 位计算机专业同学**（需锁定） | 独立判定全部候选边，不得看 A 结果 |
| 仲裁 | 导师/第三人 | 对 A/B 分歧项按《谢希仁第 8 版》原文页码裁定 |

纪律：两人独立、互不可见；分歧项记录教材页码原文作为仲裁依据；评分表 CSV 各存一份（`edge_id,source_id,target_id,relation_type,verdict,evidence_readable,note`）。

## 四、判定细则（关系边界，避免 κ 偏低）
- **PrerequisiteOf（先修）**：强/弱边界需明确——「无该前置则本概念无法理解/推演」判强；仅「有帮助」判弱。
- **ContrastsWith（易混对比）**：对称；须存在真实混淆风险（如同层同位概念）。
- **PartOf（组成）**：传递，注意避免把「类别归属」误判为组成。
- **ImplementedBy（机制实现）**：抽象机制由具体算法/硬件实现。
- **SolvesProblem（解决问题）**：目标必须是异常/状态（C1：range=State）。

## 五、κ 计算与产出
- 方法见 `23-BLIND-REVIEW-TEMPLATE.md`（2×2 混淆矩阵、po/pe/κ；目标 **κ ≥ 0.6**）。
- 产出归档：`_derived/phase_c/blind_review/`（A/B 评分表、κ 计算 json、正式 gold_subgraph.jsonl）。

## 六、执行清单
- [x] 锁定金标章节范围与 73 概念 ID 清单
- [x] 生成候选骨架 `gold_subgraph.v0.jsonl`（59 边）并导出 intrinsic-eval 输入
- [ ] 联系并锁定评审 B（同学）
- [ ] 双人独立盲审 59 条候选边（并补充遗漏边）
- [ ] 仲裁分歧 → 定版正式 `gold_subgraph.jsonl`
- [ ] 运行 `python scripts/netqa_ontology_v2_run.py --step intrinsic-eval` 出 B-Rule/B-LLM/B-Hybrid 指标

## 七、如何被评测脚本使用
```bash
cd backend
PYTHONPATH=. python scripts/netqa_ontology_v2_run.py --step intrinsic-eval \
  --gold ../graduation-design/netqa_corpus/_derived/phase_c/blind_review/gold_subgraph.jsonl
```
输出：`_derived/phase_c/ontology_v2/intrinsic_eval.json` + `blind_review_sample.csv` 骨架。

# 本体先修边修复尝试报告（2026-12-06）

## 结论
- 从 30 道有 gold prerequisites 的题中导出 **187 条候选 PrerequisiteOf 边**（source=gold 先修概念，target=目标概念）；
- 直接写入 active 关系后，本体质检出现 **C2 5 处 / C3 2 处违例**（C1–C3 不再全零）；
- 已**全部回滚**（DELETE 161 条实际新增边），数据库恢复：active PrerequisiteOf **219**、**C1–C3 = 0/0/0**、**CQ 20/20 PASS**；
- 候选边保留在 `out_gold_candidate/gold_prereq_edges_candidate.csv`，需人工逐条审核（或按 C2/C3 规则裁剪）后再入库。

## 候选边的敏感性（仅评测 overlay，不入库）
用全部候选边做评测 overlay（不改生产本体）：
| 指标 | G0′ | G3+ | 配对差（n=83） |
|---|---:|---:|---|
| SC_det | 0.2404 | 0.4415 | +0.2011，CI [0.1378, 0.2673] |
| SC_pre | 0.7831 | 0.9398 | +0.1566，CI [0.0723, 0.253] |
| ORDER | 0.1193 | 0.3723 | +0.2530 |

- 覆盖从 63 题升到 **83 题**（37 空闭包 → 17 空闭包），但绝对值从 0.602 降到 0.441（分母变大、candidate 含更完整先修）；
- **配对方向仍显著为正**，结论“G3+ 先修覆盖更高”不变；
- 未入库，因此当前正式评测仍以 63 题基线为准；候选边仅作敏感性分析。

## 下一步（人工）
1. 逐条审核 `gold_prereq_edges_candidate.csv`（187 条，含 evidence_question_ids）；
2. 先按 C2/C3 规则过滤：类型/层级别冲突的边剔除；
3. 小批入库→复跑 `build_ontology_report` 校验 C1–C3/CQ→通过后再全量入库；
4. 入库后重跑 `det_prereq.py`，目标覆盖 83+ 题、C1–C3 保持 0。

> 备份表：`exp_netqa_relations_bak_20261206`（2945 行，插入前快照）。
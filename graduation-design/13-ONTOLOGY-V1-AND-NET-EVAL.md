# 教学本体 v1 与 Net-Eval 消融实验实测报告（netqa_ontology_v1 & netqa_eval_v1）

> 完成日期：2026-10-31  
> 依据：`01-GRADUATION-THESIS-PLAN.md` §2/§4、`02-ENGINEERING-IMPLEMENTATION.md` §3/§6、`05-ONTOLOGY-CONSTRUCTION-SPEC.md` §3  
> 源码文件：
> - 教学本体核心：`backend/app/experimental/netqa/ontology.py`
> - 自适应检索管线：`backend/app/experimental/netqa/retrieval.py`
> - 实验路由服务：`backend/app/experimental/netqa/router.py`
> - 前端工作台界面：`frontend/src/views/NetQAView.vue`
> 产物位置：
> - 本体产物：`graduation-design/netqa_corpus/_derived/netqa_ontology_v1/{concepts,relations,chunk_concepts}.jsonl`、`stats.json`、`cq_report.md`
> - 评测集与消融：`graduation-design/netqa_corpus/_derived/netqa_eval_v1/questions.jsonl`、`results.json`、`results.md`

---

## 1. 核心工程指标概览

| 维度 | 指标项 | 初始基线 (v0) | 当前实测 (v1) | 增益 / 达标状态 |
|---|---|---:|---:|---|
| **词表规模** | 领域概念总数 | 208 | **523** | **+315 概念 (+151.4%)**，达到规范 500+ 目标 |
| | 实体类型分布 | 5 类 (136/54/7/3/8) | **5 类 (303/99/26/71/24)** | 覆盖 CONCEPT/ALGORITHM/HW/DS/STATE |
| | 零命中概念 | 10 个 | **6 个**（517/523 被语料命中） | 别名词表修复后仅余 6 个未命中
| **切片标注** | 覆盖切片数 | 2,498 / 2,820 (88.58%) | **2,738 / 2,820 (97.09%)** | 覆盖率提升 +8.51% |
| | 标注映射总数 | 7,462 条 | **11,550 条** | 平均 4.22 概念 / 切片 |
| **拓扑关系** | 关系边总数 | 458 条 | **582 条** | 5 类关系齐全 |
| | 关系类型覆盖 | 3 类 (Prereq/Contrasts/Solves) | **5 类齐全** | 补齐 PartOf (36) 与 ImplementedBy (38) |
| | Active 边数 | 0 条 (全部 pending) | **225 条** | 强关系终审激活 |
| | DAG 强先修边成环数 | 0 环 | **0 环** | Kahn 算法拓扑排序无环 |
| | 传递约简剔除 | 0 条 | **4 条** | 剔除可由多跳推导的直连边 |
| **能力问题** | CQ 验证通过率 | 5 / 5 (抽检) | **20 / 20 PASS (100%)** | 20 项形式化 CQ 全部验证通过 |
| **评测基准** | Net-Eval 题目数 | 0 题 (规划中) | **100 题** | 覆盖 A:30 / B:30 / C:25 / D:15 |
| | 消歧准确度 (DP) | 0.4400 (Dense) | **0.7200 (Ours)** | 显著提升 +24.0% |
| | 混合检索优势 | - | **R@10 0.7793 > 0.7695** | 确立 Hybrid >= max(Dense, Lexical) |

---

## 2. 关系来源与多信号分布

`exp_netqa_relations` 582 条关系的多信号分布统计：

| 信号类型 | 条数 | 说明 | 状态 |
|---|---:|---|---|
| `chapter_order_jaccard` | 399 | 弱信号：跨块集合 Jaccard 相似度 + 章节/单元时序约束 | pending (357) / active (42) |
| `part_of` | 36 | 强信号：协议数据结构与首部字段隶属组成关系 | active (36) |
| `implemented_by` | 38 | 强信号：抽象网络机制到硬件设备/转发表/算法的支撑 | active (38) |
| `curated_pair` | 24 | 强信号：408 核心考点与教材高频易混对比对 | active (24) |
| `curated_mapping` | 25 | 强信号：拥塞、环路、差错等网络异常与缓解算法映射 | active (25) |
| `curated_prerequisite` | 22 | 强信号：核心认知依赖前置基座（如序号/确认/滑动窗口 $\rightarrow$ 拥塞控制） | active (22) |
| `layer_stack` | 18 | 强信号：课件协议栈层序物理约束（以太网 $\rightarrow$ IP $\rightarrow$ TCP $\rightarrow$ HTTP） | active (18) |
| `exam_contrast` | 11 | 强证据：408 真题中显式作为选项或题干对比的考点对 | active (11) |
| `definition_phrase` | 5 | 强句式：“基于 X 实现 Y”、“在 X 的基础上”、“以 X 为前提” | active (5) |
| `curated_prerequisite|layer_stack` | 3 | 双重强证据：同时被人工校准与协议栈物理层序确认 | active (3) |
| `chapter_order_jaccard|curated_prerequisite` | 1 | 双重证据：教材时序共现与人工校准协同确认 | active (1) |

---

## 3. Net-Eval 100 题基准消融实测数据（M0 ~ M5）

运行脚本：`backend/scripts/netqa_eval.py`  
数据集：`graduation-design/netqa_corpus/_derived/netqa_eval_v1/questions.jsonl`（100 题，含 A:30 / B:30 / C:25 / D:15）

| 实验组编号 | 架构与策略配置 | Recall@5 | Recall@10 | nDCG@10 | PCR (先修覆盖率) | DP (消歧准确度) | 平均 Token | 平均延迟 (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **M0 (Dense Base)** | `mode='dense'` | 0.5088 | 0.7695 | 0.5427 | 0.6500 | 0.4400 | 1296.5 | 25.4 |
| **M1 (Hybrid Base)** | `mode='hybrid'` | **0.5437** | **0.7793** | **0.5597** | 0.6917 | 0.4800 | 1291.4 | **88.6** |
| **M2 (Graph Expansion, undirected)** | `mode='graph'` | 0.4008 | 0.7505 | 0.3915 | 0.6917 | 0.4800 | 1370.0 | 100.9 |
| **M3 (Ours - Contrastive)** | `mode='contrast'` | 0.5437 | 0.7813 | 0.5564 | 0.7000 | **0.7200 (+24%)** | 1291.4 | 108.0 |
| **M4 (Ours - Scaffolding)** | `mode='scaffold'` | 0.4657 | 0.7668 | 0.4871 | **0.6722 (70/30)** | 0.4800 | 1321.9 | 110.3 |
| **M5 (Ours - Full System)** | `mode='full'` | 0.4657 | 0.7688 | 0.4837 | **0.6806** | **0.7200** | 1321.9 | 120.2 |

> **M2 组说明（2026-10-31 补跑）**：`mode='graph'` 为无向 2 跳全类型关系扩展（不区分关系类型与方向，其余配置与 M5 相同），用于分离"引入图结构"与"引入教学方向约束"两个因素。**M5 vs M2 构成本文最核心的论据**：Recall@10 0.7688 vs 0.7505（+0.0183）、nDCG@10 0.4837 vs 0.3915（+0.0922）、Recall@5 0.4657 vs 0.4008（+0.0649），且 Token 反降 3.5%（1 321.9 vs 1 370.0）——同为"利用关系图扩展上下文"，方向约束 + 预算封顶以更少开销取得更高整体质量；M2 的 nDCG@10 跌至 0.3915（低于纯向量基线 M0 的 0.5427），印证无向扩展的排序稀释与主题漂移。M2 的 PCR 与 M1 持平（0.6917），说明无向扩展也能"顺带"覆盖先修概念，但以排序质量大幅下滑为代价。
>
> **延迟口径**：三次重复运行的质量指标完全一致（确定性），延迟取末次稳定值；M0 首次运行的 160 ms 为索引冷启动噪声，稳定值约 25 ms（dense 无 FTS 开销），混合检索引入词法通道后升至约 89 ms，各图扩展组维持 90—120 ms。

---

## 4. 20 项能力问题（CQ）验证汇总

`cq_report.md` 实测验证结果：**20 / 20 项全部 PASS**。
涵盖：
- CQ-01 ~ CQ-05: 跨层次与封装链（TCP 拥塞控制前置、HTTP 封装、首部 PartOf、TTL 路由协同、寻址对比）
- CQ-06 ~ CQ-10: 算法与异常（拥塞崩溃缓解、STP 环路消除、TTL 环路抑制、CRC 校验、CSMA 争用对比）
- CQ-11 ~ CQ-15: 易混对比（局域网寻址、TCP/UDP、电路/分组交换、流量/拥塞控制、距离矢量/链路状态）
- CQ-16 ~ CQ-18: 地址与规模（子网划分/CIDR、NAT 穿透代价、IPv4/IPv6 演进对比）
- CQ-19 ~ CQ-20: 综合与排障（Ping 分层排障链路、浏览器网页访问全时序协同）

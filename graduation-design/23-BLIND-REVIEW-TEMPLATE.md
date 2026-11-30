# 双人独立盲审模板（B6 · 构建期内在评测 + 生成层人工评估）

> 用途：Phase C（在 01-11~01-31）对 ontology_v2 的**构建期内在评测**（B-Rule vs B-LLM vs B-Hybrid）
> 与 G0–G3 **生成层**做双人独立盲审，计算 Cohen's κ，保证论文第 3/5/6 章数据可信度。

## 一、金标子图范围（建议）

选取「网络层（第 4 章）+ 传输层（第 5 章）」的代表性概念与关系作金标，覆盖先修/对比/组成/实现四类关系：

| 章 | 代表概念（示例 id） |
|---|---|
| 第4章 网络层 | NET_CON_IPv4, NET_CON_SubnetMask, NET_CON_CIDR, NET_CON_Supernet, NET_CON_NAT, NET_CON_IPv6, NET_ALG_ARP, NET_ALG_ICMP, NET_ALG_RIP, NET_ALG_OSPF, NET_ALG_BGP |
| 第5章 传输层 | NET_CON_Transport, NET_CON_Port, NET_ALG_TCP, NET_ALG_UDP, NET_CON_SlidingWindow, NET_CON_CongestionControl, NET_ALG_SlowStart, NET_ALG_CongestionAvoid, NET_ALG_FastRetransmit, NET_ALG_FastRecovery |

- 金标边：对上述概念人工标注其 PrerequisiteOf / ContrastsWith / PartOf / ImplementedBy / SolvesProblem 关系，形成金标子图 JSONL（字段：source_id,target_id,relation_type,strength,evidences）。
- 金标一旦定版即冻结，三方（B-Rule/B-LLM/B-Hybrid）共用同一金标比对。

## 二、构建期内在评测 · 逐边判定

每位评审**独立、互不沟通**，对每个候选边按 3 级判定 + 证据可读性打分：

| 字段 | 取值 | 说明 |
|---|---|---|
| 判定 verdict | 1 正确 / 0 存疑 / -1 错误 | 关系语义是否成立 |
| 证据可读 evidence_readable | 0–2 | 2=原文证据句直接支撑；1=间接；0=无/不相关 |
| 备注 note | 文本 | 争议理由 |

评审表 CSV 模板（每人一份，互不可见对方结果）：
```csv
edge_id,source_id,target_id,relation_type,verdict,evidence_readable,note
```

## 三、Cohen's κ 计算（两评审一致性）

按二分类（正确=1 / 非正确=0）统计 2×2 混淆矩阵：
```
              B=0   B=1
  A=0         n00   n01
  A=1         n10   n11
  po = (n00 + n11) / N
  pe = ((n00+n01)/N)*((n00+n10)/N) + ((n10+n11)/N)*((n01+n11)/N)
  kappa = (po - pe) / (1 - pe)   # pe=1 时按 1.0 处理
```
判定阈值（Landis & Koch）：κ<0 差；0–0.20 轻微；0.21–0.40 一般；0.41–0.60 中等；0.61–0.80 较强；0.81–1.00 强。论文目标 **κ ≥ 0.6**（较强以上）。

> 三分类（1/0/-1）必要时用加权 κ（线性/二次权重）。

## 四、生成层人工双盲（30 题子集）

从 100 题中抽取 30 题（每子集 A/B/C/D 各若干），对 G0/G1/G2/G3 四组答案**匿名打乱**后评分（评审不知道系统身份）：

| 维度 | 1 分 | 3 分 | 5 分 |
|---|---|---|---|
| KR 知识要点召回 | 大量缺失 | 基本覆盖 | 完整且有深度 |
| SC 先修支架 | 无先修回顾 | 部分回顾 | 先修链清晰递进 |
| CA 易混辨析 | 混淆/未辨析 | 有对比但粗略 | 表格化精准对比 |
| HR 幻觉（反向） | 多处编造 | 少量不精确 | 全程有据 |

- 双人各自打分，计算每维度评分的 Spearman/κ（分档后）；生成层主结果用 LLM Judge 的连续分，人工分用于**校验 Judge 信度**。

## 五、组织与纪律

| 事项 | 要求 |
|---|---|
| 评审人数 | 2 人（+1 仲裁用于分歧） |
| 盲审 | 评审间不可见彼此结果；生成层需对系统身份匿名化 |
| 抽样 | 构建期：从待审边按关系类型分层抽样（每类≥30 条）；生成层：30 题 |
| 留痕 | 每人评分表存档（CSV），κ 计算脚本与结果存档 |
| 冻结 | 金标子图定版后不再改动；如需修订须记版本号 |

## 六、执行清单
- [ ] 圈定金标子图范围（上表概念）→ 产出 gold_subgraph.jsonl
- [ ] 导出三方案候选边 → 盲审表（每人一份，随机排序）
- [ ] 双人独立打分 → 汇总算 κ（≥0.6 通过，否则仲裁复核）
- [ ] 生成层 30 题匿名盲评 → 校验 LLM Judge 信度
- [ ] 结果写入论文第 3 章（构建期）与第 6 章（生成层）

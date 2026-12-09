# Phase 1.3 · 应用层班级测验题集（v1，2026-12-02）

> 对应 27 号计划 Phase 1.3：为 Phase 3 教师端 /quiz 按班级发布准备题集，驱动 /analysis 薄弱知识点交叉预警。

## 一、概况
- 共 **18** 题：选择题 16 + 简答题 2。
- 覆盖第 2 章（数据链路层）、第 4 章（网络层）、第 5 章（运输层）高频易混与先修概念。
- 每题带精确 concept_ids（已校验全部存在于 exp_netqa_concepts，缺失 0）。
- 目标班级：23计科1班；难度 1–4。
- 机器可读文件：blind-review/class_quiz_v1.jsonl（字段：id, question_type, chapter, question, options, answer, explanation, concept_ids, difficulty, assigned_class）。

## 二、题目清单

| 题号 | 章节 | 类型 | 题干（节选） | 涉及概念 | 难度 |
|---|---|---|---|---|---:|
| Q01 | 第4章 网络层 | 选择 | TCP 与 UDP 的主要区别，下列哪项说法错误？ | NET_ALG_TCP, NET_ALG_UDP | 1 |
| Q02 | 第5章 运输层 | 选择 | TCP 慢开始阶段拥塞窗口 cwnd 的增长方式是？ | NET_ALG_SlowStart, NET_CON_CongestionWindow | 2 |
| Q03 | 第5章 运输层 | 选择 | 拥塞避免阶段 cwnd 的典型变化是？ | NET_ALG_CongestionAvoid, NET_CON_CongestionWindow | 2 |
| Q04 | 第5章 运输层 | 选择 | 快重传算法的触发条件是？ | NET_ALG_FastRetransmit | 3 |
| Q05 | 第5章 运输层 | 选择 | 快恢复算法中 ssthresh 与 cwnd 的调整通常是？ | NET_ALG_FastRecovery, NET_CON_Ssthresh | 4 |
| Q06 | 第5章 运输层 | 选择 | TCP 的流量控制主要依靠什么机制？ | NET_CON_FlowControl, NET_CON_SlidingWindow | 2 |
| Q07 | 第5章 运输层 | 选择 | TCP/UDP 端口号的取值范围是？ | NET_CON_Port, NET_CON_WellKnownPort | 1 |
| Q08 | 第4章 网络层 | 选择 | ARP 协议的作用是？ | NET_ALG_ARP, NET_CON_MACAddress | 1 |
| Q09 | 第4章 网络层 | 选择 | ICMP 协议属于哪一层？ | NET_ALG_ICMP, NET_CON_NetworkLayer | 1 |
| Q10 | 第4章 网络层 | 选择 | CIDR 的核心作用是？ | NET_CON_CIDR, NET_CON_Supernet | 3 |
| Q11 | 第4章 网络层 | 选择 | NAT 的主要用途是？ | NET_CON_NAT, NET_CON_NAPT | 2 |
| Q12 | 第4章 网络层 | 选择 | IPv6 相比 IPv4 的主要改进是？ | NET_CON_IPv6, NET_DS_IPv6BaseHeader | 2 |
| Q13 | 第4章 网络层 | 选择 | RIP 协议使用的路由算法是？ | NET_ALG_RIP | 2 |
| Q14 | 第4章 网络层 | 选择 | OSPF 协议使用的路由算法是？ | NET_ALG_OSPF | 3 |
| Q15 | 第5章 运输层 | 选择 | 慢开始门限 ssthresh 的作用是？ | NET_CON_Ssthresh | 2 |
| Q16 | 第5章 运输层 | 选择 | 滑动窗口在可靠传输中的作用是？ | NET_CON_SlidingWindow, NET_CON_FlowControl | 2 |
| Q17 | 第2章 数据链路层 | 简答 | 简述 CSMA/CD 与 CSMA/CA 的主要区别。 | NET_ALG_CSMACD, NET_ALG_CSMACA | 3 |
| Q18 | 第5章 运输层 | 简答 | 简述 TCP 三次握手的过程及其目的。 | NET_ALG_TCP | 3 |

## 三、使用方式（Phase 3）
1. 教师端 /quiz 生成/导入题目后，POST /api/teacher/quizzes/assign 按 assigned_class=23计科1班 一键发布为「班级待办测验」。
2. 学生端 /quiz 出现「班级待办测验」，提交后 quiz_results 落库。
3. 教师端 /analysis 与 /teacher/analytics/weak-alerts 依据 quizzes.concept_ids × 错题率生成双维薄弱点预警，可点击跳回 /courses/:id/kg 图谱定位。

> 说明：quizzes 表当前无现成导入脚本；Phase 3 前可将本 JSONL 通过一次性脚本或教师端手工录入转为 quizzes 行（created_by=教师、assigned_class=23计科1班、concept_ids 原样写入）。

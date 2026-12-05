# 核实状态快照（VERIFIED STATUS · 2026-12-05）

| 属性 | 内容 |
|---|---|
| 核实时间 | 2026-12-05 22:20（Asia/Shanghai） |
| 核实人 | Agent（root/lead） |
| 核实方式 | 逐项执行只读命令 / 查询真实库 / 读取归档产物；本文件数字均为本轮实测 |
| 代码基线 | master @ 1f3974b，工作区干净 |
| 用途 | 作为对外复述/写论文引用时的唯一可信快照，替代此前口头汇总中的过期数字 |

---

## 一、本轮实测结果（通过）

| # | 项目 | 实测值 | 来源命令/文件 |
|---|---|---|---|
| 1 | Git HEAD | 1f3974b | git log --oneline -1 |
| 2 | 工作区 | 干净（0 改动） | git status --short 统计 |
| 3 | 领先 origin | 95 个提交 | git rev-list --count origin/master..HEAD |
| 4 | 后端 8000 | OPEN；/health = healthy（database ok / fts_config zh / chunk_count_sync ok） | nc + curl /health |
| 5 | 前端 3000 / Neo4j 7474 / 7687 | 全部 OPEN | nc 各端口 |
| 6 | 语料规模 | 28 文档 / 10,372 切片 | psql 查询 exp_netqa_documents / exp_netqa_chunks |
| 7 | 概念 | 2,318（959 active） | psql 查询 exp_netqa_concepts |
| 8 | 关系 | 2,945（1,001 active / 1,944 pending） | psql 查询 exp_netqa_relations |
| 9 | 问答日志 | 105 条（exp_netqa_qa_logs） | psql 查询 |
| 10 | 审计日志 / T-Box | 8 条 / 1 条 | psql 查询 exp_netqa_action_logs / exp_netqa_tbox_extensions |
| 11 | CQ | 20/20 PASS | _derived/phase_c/ontology_v2/export_report.json → report.cq_summary |
| 12 | C1–C3 违例 | 0 | 同一 JSON → report.validation.total_violations |
| 13 | G3+ 生成评测 | KR 0.73 / SC 0.955 / CA 0.955 / HR 0.24（n=100） | _derived/netqa_gen_eval_v1/full_v3_g3p/summary.json |
| 14 | ruff | 0（app / tests / scripts） | ruff check app tests scripts |
| 15 | mypy | 0（145 文件） | mypy app |

---

## 二、与前一份口头汇总的差异（已更正）

| 项目 | 旧汇总说法 | 本轮实测 | 说明 |
|---|---|---|---|
| HEAD | 1d43bc0 | 1f3974b | 旧值是 12-05 18:08 快照；此后完成 README/材料夹整理产生 5 个提交 |
| 领先 origin | 90 | 95 | 同上 |
| pytest | 1222 passed / 0 failed | 1218 passed / 1 skipped / 4 failed（SQLite） | 旧值来自另一环境/时点；本机 SQLite 的 4 个失败均为已知 PG 特性（pg_ts_config / pgvector 等） |

---

## 三、本轮未重新核验的项目（明确豁免）

| 项目 | 处理 | 原因 |
|---|---|---|
| 前端 vitest 519 / vue-tsc 0 / build | 沿用 12-05 报告值 | 本轮未改前端，未重跑 |
| AI-only 内在评测（金标 11、负例 9、B-Rule F1 .2703、AI κ .764/.909） | 引用 12-05 归档产物 | 本轮未重复计算，产物在 blind-review/ |
| Phase 3 模拟数据细节（18 题、20 学生、360 作答、26 预警） | 引用 12-05 归档与真机截图 | 本轮未重跑种子脚本，库内 qa_logs=105 已实测一致 |
| 综合完成度约 85% | 估算口径（Stage 35/41） | 任务计数非物理度量，见 16 号进度表 |

---

## 四、可复现命令清单（只读）

```bash
cd /Users/wweiqi/Desktop/update plan/Study-copilot
# Git
git log --oneline -1 && git status --short | wc -l
git rev-list --count origin/master..HEAD
# 服务
for p in 8000 3000 7474 7687; do nc -z 127.0.0.1 $p && echo "$p OPEN"; done
curl -s http://127.0.0.1:8000/health
# 数据库快照（各表 count；本文件实测已在 2026-12-05 执行）
psql -h 127.0.0.1 -d study_copilot -c "SELECT count(*) FROM exp_netqa_documents;"
# 其余计数表：exp_netqa_chunks / exp_netqa_concepts / exp_netqa_relations / exp_netqa_qa_logs / exp_netqa_action_logs / exp_netqa_tbox_extensions
# CQ / C1-C3
python3 -m json.tool graduation-design/netqa_corpus/_derived/phase_c/ontology_v2/export_report.json
# G3+
cat graduation-design/netqa_corpus/_derived/netqa_gen_eval_v1/full_v3_g3p/summary.json
# 门禁
cd backend && ruff check app tests scripts && mypy app
pytest tests/ -q  # SQLite 环境：已知 4 例 PG 特性失败；连真实 PG 应通过
```

---

## 五、结论

当前系统、数据库与实验产物的核心事实已逐项实测：代码 1f3974b、服务四件套在线、28 文档/10372 切片、2318 概念/2945 关系、CQ 20/20、C1–C3 零违例、G3+ SC 0.955、ruff/mypy 0。

唯一需要更正的对外数字：pytest 本机为 1218 passed / 1 skipped / 4 failed（SQLite），此前“1222 passed / 0 failed”不应再引用。
---

## 附录 A：G3+ 原始 scores 与 summary（2026-12-05）

### A.1 汇总（summary.json 原文）

    {"G3p": {"KR": 0.73, "SC": 0.955, "CA": 0.955, "HR": 0.24, "n": 100}}

### A.2 数据来源与完整性

- 原始文件：graduation-design/netqa_corpus/_derived/netqa_gen_eval_v1/full_v3_g3p/scores.jsonl
- 行数：**100**（每题一行，n=100）
- SHA256：3422675b1b48aea40c81a195b56d4148b03525aaa3d802edac71f8e292baf9fc
- 字节数：80687
- 配置：step-5（reasoning_effort=low），Judge v2（锚点版），语料 netqa_v2_ed8，v3 检索策略（教材 top3 / max_context 1200），生成侧引用约束
- 机器可读副本：graduation-design/phase3/g3p_scores.csv（含 id/subset/KR/SC/CA/HR/backend）
- 配对分析原始文件：paired_analysis_vs_G0p.json、paired_analysis_vs_G3.json

### A.3 各维度统计（n=100）

| 维度 | mean | median | min | max | std | =1.0 | =0.5 | =0.0 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| KR | 0.73 | 0.5 | 0.5 | 1.0 | 0.2492 | 46 | 54 | 0 |
| SC | 0.955 | 1.0 | 0.0 | 1.0 | 0.1596 | 92 | 7 | 1 |
| CA | 0.955 | 1.0 | 0.5 | 1.0 | 0.1431 | 91 | 9 | 0 |
| HR | 0.24 | 0.0 | 0.0 | 1.0 | 0.2691 | 2 | 44 | 54 |

### A.4 按题型子集统计（A/B/C/D）

| subset | n | KR | SC | CA | HR |
|---|---:|---:|---:|---:|---:|
| A | 30 | 0.8 | 0.95 | 0.9667 | 0.15 |
| B | 30 | 0.7167 | 0.9333 | 1.0 | 0.2333 |
| C | 25 | 0.74 | 0.96 | 0.86 | 0.28 |
| D | 15 | 0.6 | 1.0 | 1.0 | 0.3667 |

### A.5 逐题原始 scores（100 行）

| id | subset | KR | SC | CA | HR | backend |
|---|---|---:|---:|---:|---:|---|
| eval:A:01 | A | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:A:02 | A | 0.5 | 1.0 | 1.0 | 0.0 | judge |
| eval:A:03 | A | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:A:04 | A | 1.0 | 1.0 | 1.0 | 0.5 | judge |
| eval:A:05 | A | 1.0 | 1.0 | 1.0 | 0.5 | judge |
| eval:A:06 | A | 0.5 | 1.0 | 1.0 | 0.0 | judge |
| eval:A:07 | A | 0.5 | 1.0 | 1.0 | 0.5 | judge |
| eval:A:08 | A | 1.0 | 0.5 | 1.0 | 0.0 | judge |
| eval:A:09 | A | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:A:10 | A | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:A:11 | A | 0.5 | 0.5 | 1.0 | 0.0 | judge |
| eval:A:12 | A | 0.5 | 1.0 | 0.5 | 0.5 | judge |
| eval:A:13 | A | 0.5 | 1.0 | 1.0 | 0.0 | judge |
| eval:A:14 | A | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:A:15 | A | 0.5 | 1.0 | 1.0 | 0.5 | judge |
| eval:A:16 | A | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:A:17 | A | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:A:18 | A | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:A:19 | A | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:A:20 | A | 1.0 | 1.0 | 1.0 | 0.5 | judge |
| eval:A:21 | A | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:A:22 | A | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:A:23 | A | 0.5 | 1.0 | 1.0 | 0.5 | judge |
| eval:A:24 | A | 0.5 | 1.0 | 1.0 | 0.0 | judge |
| eval:A:25 | A | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:A:26 | A | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:A:27 | A | 0.5 | 1.0 | 1.0 | 0.5 | judge |
| eval:A:28 | A | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:A:29 | A | 0.5 | 0.5 | 0.5 | 0.5 | judge |
| eval:A:30 | A | 0.5 | 1.0 | 1.0 | 0.0 | judge |
| eval:B:01 | B | 0.5 | 1.0 | 1.0 | 0.5 | judge |
| eval:B:02 | B | 0.5 | 1.0 | 1.0 | 0.5 | judge |
| eval:B:03 | B | 0.5 | 0.5 | 1.0 | 0.5 | judge |
| eval:B:04 | B | 0.5 | 1.0 | 1.0 | 0.0 | judge |
| eval:B:05 | B | 0.5 | 1.0 | 1.0 | 0.5 | judge |
| eval:B:06 | B | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:B:07 | B | 1.0 | 1.0 | 1.0 | 0.5 | judge |
| eval:B:08 | B | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:B:09 | B | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:B:10 | B | 0.5 | 1.0 | 1.0 | 0.0 | judge |
| eval:B:11 | B | 0.5 | 1.0 | 1.0 | 0.5 | judge |
| eval:B:12 | B | 0.5 | 1.0 | 1.0 | 0.0 | judge |
| eval:B:13 | B | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:B:14 | B | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:B:15 | B | 0.5 | 0.5 | 1.0 | 0.0 | judge |
| eval:B:16 | B | 0.5 | 1.0 | 1.0 | 0.5 | judge |
| eval:B:17 | B | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:B:18 | B | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:B:19 | B | 0.5 | 0.5 | 1.0 | 0.5 | judge |
| eval:B:20 | B | 1.0 | 1.0 | 1.0 | 0.5 | judge |
| eval:B:21 | B | 1.0 | 0.5 | 1.0 | 0.0 | judge |
| eval:B:22 | B | 0.5 | 1.0 | 1.0 | 0.5 | judge |
| eval:B:23 | B | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:B:24 | B | 0.5 | 1.0 | 1.0 | 0.0 | judge |
| eval:B:25 | B | 0.5 | 1.0 | 1.0 | 0.5 | judge |
| eval:B:26 | B | 0.5 | 1.0 | 1.0 | 0.0 | judge |
| eval:B:27 | B | 0.5 | 1.0 | 1.0 | 0.5 | judge |
| eval:B:28 | B | 1.0 | 1.0 | 1.0 | 0.5 | judge |
| eval:B:29 | B | 0.5 | 1.0 | 1.0 | 0.5 | judge |
| eval:B:30 | B | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:C:01 | C | 0.5 | 1.0 | 1.0 | 0.0 | judge |
| eval:C:02 | C | 1.0 | 1.0 | 1.0 | 0.5 | judge |
| eval:C:03 | C | 1.0 | 1.0 | 1.0 | 0.5 | judge |
| eval:C:04 | C | 1.0 | 1.0 | 1.0 | 0.5 | judge |
| eval:C:05 | C | 0.5 | 1.0 | 0.5 | 0.0 | judge |
| eval:C:06 | C | 1.0 | 1.0 | 1.0 | 0.5 | judge |
| eval:C:07 | C | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:C:08 | C | 0.5 | 1.0 | 1.0 | 0.5 | judge |
| eval:C:09 | C | 0.5 | 1.0 | 1.0 | 0.0 | judge |
| eval:C:10 | C | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:C:11 | C | 1.0 | 1.0 | 1.0 | 0.5 | judge |
| eval:C:12 | C | 0.5 | 1.0 | 0.5 | 0.5 | judge |
| eval:C:13 | C | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:C:14 | C | 0.5 | 1.0 | 1.0 | 0.5 | judge |
| eval:C:15 | C | 0.5 | 1.0 | 1.0 | 0.0 | judge |
| eval:C:16 | C | 0.5 | 1.0 | 0.5 | 0.5 | judge |
| eval:C:17 | C | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:C:18 | C | 0.5 | 1.0 | 0.5 | 0.5 | judge |
| eval:C:19 | C | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:C:20 | C | 0.5 | 1.0 | 0.5 | 0.0 | judge |
| eval:C:21 | C | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:C:22 | C | 0.5 | 0.0 | 0.5 | 0.5 | judge |
| eval:C:23 | C | 1.0 | 1.0 | 1.0 | 0.5 | judge |
| eval:C:24 | C | 0.5 | 1.0 | 1.0 | 0.0 | judge |
| eval:C:25 | C | 0.5 | 1.0 | 0.5 | 1.0 | judge |
| eval:D:01 | D | 0.5 | 1.0 | 1.0 | 0.5 | judge |
| eval:D:02 | D | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:D:03 | D | 1.0 | 1.0 | 1.0 | 0.0 | judge |
| eval:D:04 | D | 0.5 | 1.0 | 1.0 | 0.5 | judge |
| eval:D:05 | D | 0.5 | 1.0 | 1.0 | 0.5 | judge |
| eval:D:06 | D | 1.0 | 1.0 | 1.0 | 0.5 | judge |
| eval:D:07 | D | 0.5 | 1.0 | 1.0 | 0.0 | judge |
| eval:D:08 | D | 0.5 | 1.0 | 1.0 | 0.5 | judge |
| eval:D:09 | D | 0.5 | 1.0 | 1.0 | 0.5 | judge |
| eval:D:10 | D | 0.5 | 1.0 | 1.0 | 0.0 | judge |
| eval:D:11 | D | 0.5 | 1.0 | 1.0 | 1.0 | judge |
| eval:D:12 | D | 0.5 | 1.0 | 1.0 | 0.0 | judge |
| eval:D:13 | D | 0.5 | 1.0 | 1.0 | 0.5 | judge |
| eval:D:14 | D | 0.5 | 1.0 | 1.0 | 0.5 | judge |
| eval:D:15 | D | 0.5 | 1.0 | 1.0 | 0.5 | judge |

> 说明：scores 为 Judge v2 输出；rationale 原文在 scores.jsonl 中逐行保留（本附录未展开长文本）。

---

## 附录 B：Grounded-Judge 证据感知复评（G0′ vs G3+，2026-12-05）

### B.1 目的

原始 Judge 为无参考盲评，会把生成答案中的 [片段N] 引用标注误判为幻觉（HR 偏高）。证据感知复评（grounded-judge）把检索上下文与先修标准一并提供给 Judge，独立写入 scores_grounded.jsonl，不覆盖原始 scores.jsonl。

### B.2 汇总（grounded）

| 系统 | KR | SC | CA | HR | n |
|---|---:|---:|---:|---:|---:|
| G0′ | 0.95 | 0.81 | 1.0 | 0.035 | 100 |
| G3+ | 0.805 | 0.975 | 0.92 | 0.06 | 100 |

### B.3 与无参考 Judge 对比

| 系统 | 指标 | 无参考 | grounded | 变化 |
|---|---|---:|---:|---:|
| G0′ | HR | 0.06 | 0.035 | -0.025 |
| G3+ | HR | 0.24 | 0.06 | -0.18 |
| G3+ | SC | 0.955 | 0.975 | 0.02 |

### B.4 配对差异（G3+ − G0′，grounded，n=100）

| 维度 | 均值差 | 95% CI | G3+更优/更差题数 |
|---|---:|---|---|
| KR | -0.145 | [-0.1918, -0.0982] | 1/30 |
| SC | 0.165 | [0.1075, 0.2225] | 29/1 |
| CA | -0.08 | [-0.1161, -0.0439] | 0/16 |
| HR | 0.025 | [-0.0073, 0.0573] | 8/3 |

### B.5 结论

- Grounded 复评将 G3+ 的 HR 从 0.24 降至 **0.06**（G0′ 0.035），说明原 HR 差异主要来自无参考 Judge 对 [片段N] 的误判；
- G3+ 的 SC 为 **0.975**，显著高于 G0′ 0.81（+0.165，95% CI [0.1075, 0.2225]）；
- KR 仍为 **−0.145**（G3+ 更差），CA −0.08，HR +0.025（CI 含 0，不显著）；论文应表述为“SC 显著提升、KR 存在权衡、HR 在证据感知复评下无显著劣化”。

### B.6 文件与完整性

- grounded scores：full_v3_g0p/scores_grounded.jsonl（SHA256 16c16f5fad3f4d1dfc7608ec5293cfdd4fbe79d9b3fad8c7581b9cb5f4fc964f）、full_v3_g3p/scores_grounded.jsonl（SHA256 116d9709399696b640762167e861f6d842b5d6797e6f5e0f50dbca5523f56738）；
- 机器可读副本：phase3/g0p_scores_grounded.csv、phase3/g3p_scores_grounded.csv。
- **2026-12-06 可复算补丁**：`run_generation` 已保存 `context` / `context_chunk_ids`；`full_v3_g3p/generations.jsonl` 已回填 100 行（平均 11.04 个 context chunks，备份 `.pre_context.bak`），grounded scores 可按落盘 context 重算。

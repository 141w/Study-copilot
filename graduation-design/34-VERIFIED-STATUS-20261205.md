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
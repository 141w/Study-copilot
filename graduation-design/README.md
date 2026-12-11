# 毕业设计文档工作区 —— 总索引

> **课题**：基于本体与大模型的课程智能问答系统设计与实现（实证课程：《计算机网络（第8版）》）
> **学生**：王玮琦（202306024111）　**指导教师**：黄猛　**学院**：计算机科学与工程学院
> **工程底座**：Study-Copilot（FastAPI + Vue3 + PostgreSQL 16/pgvector + Neo4j）
> **本文件是 graduation-design/ 工作区的权威导航**；每份文档的定位、状态与阅读顺序以此为准。
> **最近整理**：2026-12-05（文档全量重整：补齐 19–33 号索引、更新当前状态、标注历史/现行文档与待办）

---

## 0. 当前状态（2026-12-05 18:08 实测）

| 维度 | 状态 |
|---|---|
| 代码 | `master @ 1d43bc0`（工作区干净）；领先 `origin/master` **90 个提交（未 push）** |
| 质量门禁 | 后端 `pytest 1222 passed / 0 failed`（cov 77.94%）· `mypy 0` · `ruff 0`；前端 `vue-tsc 0` · `vitest 519 passed` · build 通过 |
| 服务 | 后端 8000（healthy，仅监听 127.0.0.1）· 前端 3000 · PostgreSQL 5432（Alembic 单头 `c2d3e4f5a6b7`）· Neo4j 7474/7687 |
| 语料 | 五源 **28 篇文档 / 10,372 切片**（v2 = 7,552 片） |
| 本体 | **2,318 概念（959 active）/ 2,945 关系（1,001 active / 1,944 pending）**；**CQ 20/20 PASS**；C1–C3 零违例 |
| 评测 | v1 零漂移 ✅；v2 检索 M0–M5 ✅；内在评测（AI-only，金标 11/负例 9）；生成层 G0/G0′/G1/G2/G3/G3+ 100 题 ✅（**G3+ SC 0.955 显著反超 G0′ 0.845**） |
| 应用层 | 18 题班级测验 + 20 模拟学生 + 360 作答 + 105 问答日志；薄弱点预警 26 个；真机彩排 14 张截图 |
| 综合完成度 | **约 85%（Stage 任务 35/41）**；Phase 0 90% / Phase 1 100% / Phase 2 92% / Phase 3 50% / Phase 4 0% |

> **当前权威结论文档**：[32-PROGRESS-REPORT-20261205.md](32-PROGRESS-REPORT-20261205.md)（进度与计划完成度）+ [33-ENGINEERING-REVIEW-WORKLOG-20261205.md](33-ENGINEERING-REVIEW-WORKLOG-20261205.md)（工程复核与 E1–E7 修复记录）。

---

## 1. 文档清单（01–33 号；30 号未使用，编号保留）

| # | 文件 | 定位 | 状态 |
|---|---|---|---|
| 01 | [01-GRADUATION-THESIS-PLAN.md](01-GRADUATION-THESIS-PLAN.md) | 开题规划：背景、ZPD/认知支架、创新点、CQ 矩阵 | 历史定稿（10-31 开题前） |
| 02 | [02-ENGINEERING-IMPLEMENTATION.md](02-ENGINEERING-IMPLEMENTATION.md) | 工程规格：源码锚点、DB Schema、隔离式实验通道 | 有效（v2 已落地） |
| 03 | [03-DEFENSE-AND-QA-STRATEGY.md](03-DEFENSE-AND-QA-STRATEGY.md) | 答辩策略与质询预案 | **待更新**（10-18 v1 口径） |
| 04 | [04-TRACEABILITY-AUDIT.md](04-TRACEABILITY-AUDIT.md) | 溯源核查方法与结论 | 有效 |
| 05 | [05-ONTOLOGY-CONSTRUCTION-SPEC.md](05-ONTOLOGY-CONSTRUCTION-SPEC.md) | 本体构建规格（5 类实体/关系、防环、传递约简、CQ） | 有效 |
| 06 | [06-FACTCHECK-AND-LITERATURE-REVIEW.md](06-FACTCHECK-AND-LITERATURE-REVIEW.md) | 文献核查协议（三步校验） | 有效（引用前必读） |
| 07 | [07-CHUNKING-STRATEGY.md](07-CHUNKING-STRATEGY.md) | 切块策略 v1→v3、答案隔离契约 | 有效（v1 基线） |
| 08 | [08-ACTUAL-PROGRESS.md](08-ACTUAL-PROGRESS.md) | 逐轮执行留痕（append-only） | 历史日志（查历史决策） |
| 09 | [09-CHUNK-SPOT-CHECK.md](09-CHUNK-SPOT-CHECK.md) | 切片质量抽检记录 | 历史留痕 |
| 10 | [10-EXAM-QUESTIONBANK.md](10-EXAM-QUESTIONBANK.md) | 408 题库工程（99 题、题面/答案隔离） | 有效 |
| 11 | [11-ONTOLOGY-V0.md](11-ONTOLOGY-V0.md) | 本体 v0 报告 | **历史（被 13 号取代）** |
| 12 | [12-LITERATURE-AUDIT.md](12-LITERATURE-AUDIT.md) | 62 条参考文献逐条评级 | 有效（v2 需扩到 66 条） |
| 13 | [13-ONTOLOGY-V1-AND-NET-EVAL.md](13-ONTOLOGY-V1-AND-NET-EVAL.md) | 本体 v1 实测 + Net-Eval M0–M5 | 有效（v1 基线事实源） |
| 14 | [14-AUTO-ONTOLOGY-BORROW-PLAN.md](14-AUTO-ONTOLOGY-BORROW-PLAN.md) | auto-ontology 借鉴与 A/B/C 分级 | 有效 |
| 15 | [15-NEW-TASKBOOK-IMPLEMENTATION-PLAN.md](15-NEW-TASKBOOK-IMPLEMENTATION-PLAN.md) | 任务书 v2.1 实施总方案（双层评测/Stage 0–4） | 有效（任务书基线） |
| 16 | [16-PROGRESS-TRACKER.md](16-PROGRESS-TRACKER.md) | **实际完成进度表（活文档）** | **活文档（最新 12-05，85%）** |
| 17 | [17-DYNAMIC-ONTOLOGY-AND-DUAL-ROLE-DESIGN.md](17-DYNAMIC-ONTOLOGY-AND-DUAL-ROLE-DESIGN.md) | 11-27 导师沟通纪要 | 历史备忘（18 号已订正） |
| 18 | [18-PALANTIR-DUAL-ROLE-EXECUTION-PLAN.md](18-PALANTIR-DUAL-ROLE-EXECUTION-PLAN.md) | Palantir 三层 + 双端 Wave 0–5 计划 | 架构参考（施工已完成） |
| 19 | [19-FRONTEND-API-CONTRACT.md](19-FRONTEND-API-CONTRACT.md) | 前端接口契约（双端路由/字段/错误码） | 有效 |
| 20 | [20-PROJECT-STATUS-REPORT.md](20-PROJECT-STATUS-REPORT.md) | 11-30 项目状态报告 | 历史（以 32 号为准） |
| 21 | [21-A3-TEXTBOOK-SAMPLE-CHECK.md](21-A3-TEXTBOOK-SAMPLE-CHECK.md) | 第8版教材小样质检记录 | 历史留痕 |
| 22 | [22-PHASE-B-GEN-EVAL-AND-ED8-PROFILE.md](22-PHASE-B-GEN-EVAL-AND-ED8-PROFILE.md) | G0–G3 框架 + ed8 入库固化 | 有效（方法背景） |
| 23 | [23-BLIND-REVIEW-TEMPLATE.md](23-BLIND-REVIEW-TEMPLATE.md) | 金标/双人盲审模板 | 有效（模板） |
| 24 | [24-ED8-PAGE-OFFSET-CALIBRATION.md](24-ED8-PAGE-OFFSET-CALIBRATION.md) | 第8版 page_offset=0 校准 | 有效 |
| 25 | [25-PHASE-C-ONESHOT.md](25-PHASE-C-ONESHOT.md) | **Phase C 执行手册与实测日志（§7.1–§7.29）** | **现行（执行记录）** |
| 26 | [26-WORK-SUMMARY-AND-PROGRESS-20261202.md](26-WORK-SUMMARY-AND-PROGRESS-20261202.md) | 12-02 阶段总结 | 历史（12-05 以 32 号为准） |
| 27 | [27-POST-DEC02-EXECUTION-PLAN.md](27-POST-DEC02-EXECUTION-PLAN.md) | 12-02 起全链路执行总计划 | 计划基线（Phase 0–4） |
| 28 | [28-PHASE1.2-GOLD-SUBGRAPH-AND-BLIND-REVIEW.md](28-PHASE1.2-GOLD-SUBGRAPH-AND-BLIND-REVIEW.md) | 金标子图范围与盲审准备 | 历史（AI-only 定版见 blind-review） |
| 29 | [29-PHASE1.3-CLASS-QUIZ-BANK.md](29-PHASE1.3-CLASS-QUIZ-BANK.md) | 18 题班级测验题集 | 有效（Phase 3 输入） |
| 30 | （未使用） | — | 编号保留 |
| 31 | [31-PHASE3-DUAL-ROLE-REHEARSAL.md](31-PHASE3-DUAL-ROLE-REHEARSAL.md) | 双端 6 步彩排清单与执行记录 | 现行（14 张截图） |
| 32 | [32-PROGRESS-REPORT-20261205.md](32-PROGRESS-REPORT-20261205.md) | **项目进展总结与计划完成度（12-05 修订）** | **现行权威总结** |
| 33 | [33-ENGINEERING-REVIEW-WORKLOG-20261205.md](33-ENGINEERING-REVIEW-WORKLOG-20261205.md) | 工程复核 + E1–E7 修复 + G0′/G3+ 实验记录 | 现行工作记录 |
| 34 | [34-VERIFIED-STATUS-20261205.md](34-VERIFIED-STATUS-20261205.md) | **核实状态快照**：逐项实测 + 命令来源 + 两处更正 + 附录A G3+ scores / 附录B grounded 复评 | **现行（对外引用以此为准）** |
| 35 | [35-MIDTERM-REPORT-DRAFT-20261205.md](35-MIDTERM-REPORT-DRAFT-20261205.md) | **中期检查报告（阶段稿）**：任务进度、系统/语料/本体/评测/应用、问题与计划 | 现行草稿（待导师审阅） |
| 36 | [36-REMAINING-WORK-PLAN-20261205.md](36-REMAINING-WORK-PLAN-20261205.md) | **剩余工作执行计划（用户执行版）**：T1–T7、步骤、产出、验收、时间、风险 | 现行（用户执行） |
| 37 | [37-AI-REPLACEMENT-PLAN-20261206.md](37-AI-REPLACEMENT-PLAN-20261206.md) | **AI 替代人工推进方案**：确定性 SC_det + 10 题抽检，T1–T7 替代矩阵与红线 | 现行（AI 替代路线） |
| 38 | [38-AI-ONLY-EXECUTION-PLAN-20261206.md](38-AI-ONLY-EXECUTION-PLAN-20261206.md) | **AI-only 执行方案**：AI-only T1/T2 替代、T4–T6 起草、红线与可执行顺序 | 现行（AI-only 执行） |
| 39 | [39-T4-LITERATURE-EXPANSION-DRAFT-20261206.md](39-T4-LITERATURE-EXPANSION-DRAFT-20261206.md) | T4 最终补 4 条新文献：**[63] Li VGAE / [64] Qu GNN / [65] Zuev-Stavrinides / [66] Xu 多粒度**；均按 06 号核验 A 级，论文 66 条 | 已完成（A 级/已验证） |
| 40 | [40-T5-DEFENSE-STRATEGY-DRAFT-20261206.md](40-T5-DEFENSE-STRATEGY-DRAFT-20261206.md) | T5 答辩策略 AI 草稿（20+ 质询、6 步演示、红线） | 草稿（待您确认口径） |
| 41 | [41-T6-THESIS-SYNC-DRAFT-20261206.md](41-T6-THESIS-SYNC-DRAFT-20261206.md) | T6 论文初稿同步：**已落地到数据修订版 docx**（66 条文献、v2 数据/表格/T10 敏感性/摘要/局限） | 已落地修订版（原稿未覆盖） |
| 42 | [42-THESIS-DATA-CONSISTENCY-REVIEW-20261206.md](42-THESIS-DATA-CONSISTENCY-REVIEW-20261206.md) | **全文数据一致性复核**：关键指标/表格/旧值/占位逐项核对，结论通过 | 现行复核报告 |
| 43 | [43-THESIS-POLISH-PDF-REPORT-20261206.md](43-THESIS-POLISH-PDF-REPORT-20261206.md) | 论文润色候选与 PDF 导出记录（55 页） | 交付候选（人工终审后提交） |
| 44 | [44-DEFENSE-QA-REHEARSAL-20261206.md](44-DEFENSE-QA-REHEARSAL-20261206.md) | 答辩 20+ 质询与追问链演练 | 现行（答辩准备） |
| 45 | [45-GATE-REPORT-20261206.md](45-GATE-REPORT-20261206.md) | 全量质量门禁报告（pytest/ruff/mypy/vitest/vue-tsc/build） | 现行（实测） |
| 46 | [46-KAITI-ANNOTATION-ANALYSIS-20261207.md](46-KAITI-ANNOTATION-ANALYSIS-20261207.md) | 开题报告 v2 批注分析 + v3 提交版 + **版式修正**：引号/引注/蓝色/批注/表格行高 | **v3 版式修正版（3页）** |
| 47 | [47-THESIS-QUOTE-FONT-FIX-20261207.md](47-THESIS-QUOTE-FONT-FIX-20261207.md) | 论文正文引号字体修复记录（4 runs/8 pairs；PDF 55页） | 已完成 |
| 48 | [48-LITERATURE-REVIEW-YU-CHAOFU-2026.md](48-LITERATURE-REVIEW-YU-CHAOFU-2026.md) | 庾朝富《本体增强行业智能体的关键技术及应用》精读：五类语义/四层架构/验证数据/对本项目启示 | 文献精读（[67] 已入参考文献） |
| 49 | [49-ACTION-STATE-EVAL-PLAN-20261211.md](49-ACTION-STATE-EVAL-PLAN-20261211.md) | 动作语义/状态语义/整题通过率改造清单（P0–P4） | 改造方案（已开始实施） |
| 50 | [50-TASKPASS-REPORT-20261211.md](50-TASKPASS-REPORT-20261211.md) | TaskPass@1：G0′ .34 vs G3+ .65 | 实测报告 |
| 51 | [51-ACTION-STATE-IMPLEMENTATION-REPORT-20261211.md](51-ACTION-STATE-IMPLEMENTATION-REPORT-20261211.md) | 动作/状态/OCR 实施报告：已完成项与缺口 | 实施记录 |
| 52 | [52-OCR-REVIEW-20261211.md](52-OCR-REVIEW-20261211.md) | OCR 代码评审：2 high/4 medium → 0/0/0 | 评审汇总 |

---

## 2. 按用途的阅读路径

| 你要做什么 | 按这个顺序读 |
|---|---|
| **第一次了解全貌** | README（本文件）→ 15 号（方案）→ 32 号（当前进展）→ 16 号（进度表） |
| **写论文/实验章** | 12 号（文献）→ 06 号（引用核查）→ 13 号（v1 基线）→ 32 号 §5（v2/本体/生成评测） |
| **工程实现/复现** | 02 号（架构）→ 05 号（本体规格）→ 07 号（切块）→ 25 号（Phase C 执行）→ 33 号（复核记录） |
| **答辩/演示** | 03 号（策略，待更新）→ 31 号（6 步彩排）→ 32 号（数据口径） |
| **查历史决策** | 08 号（逐轮留痕）→ 11 号（v0）→ 33 号（工程债） |
| **核对数字真伪** | **34 号（核实快照+命令）** → 16 号（活进度表） |
| **准备中期检查** | **35 号（中期报告草稿）** → 34 号（核实附录）→ 16 号（进度） |
| **执行剩余任务** | **36 号（用户执行计划 T1–T7）** → 如需 AI 替代人工见 **37 号** |

---

## 3. 子目录与提交物

| 目录/文件 | 内容 |
|---|---|
| artifacts/ | 架构图（SVG/PNG）、交互网页 index.html、实机截图 |
| netqa_corpus/ | 原始语料 + _derived 派生产物（切片/本体/评测/冷备份；PDF 等大文件不进版本库） |
| blind-review/ | 金标子图、负例、AI 通道评分、κ 报告、盲审包与规范 |
| phase3/ | 应用层模拟数据（application_data.json、quiz_results.csv、weak_alerts.md、phase3_summary.md）与 screenshots/（14 张） |
| geneval-det/ | 生成层确定性判据（det_prereq / det_gen_eval / compare）、10 题抽检包、候选边与修复说明；报告见 WORK-REPORT-20261206.md |
| 参考论文/ | 文献池（55 篇 PDF；按领域分组） |
| 毕业论文所需材料20261012/ | 官方材料夹：**模板与参考/**（空白模板/参考模板/规范）+ **最新材料-20261205/**（01-任务书 / 02-开题报告 / 03-中期检查 / 04-外文翻译；每类只留定稿 docx+PDF，旧版本归 `_历史版本/`） |
| working-notes/ | 工作草稿（非交付物） |
| 毕业论文初稿-*.docx | 论文初稿（内容待同步 12-05 最新数据） |

---

## 4. 2026-12-05 文档整理记录

1. 重写本 README：补齐 19–33 号文档索引、状态标注（现行/历史/待更新/活文档）与阅读路径；
2. 更新“当前状态”为 12-05 18:08 实测值（HEAD 1d43bc0、90 提交领先、1222 passed、CQ 20/20、G3+ 结论）；
3. 明确以 **32 号（进展总结）+ 33 号（工程复核）** 为当前权威，20/26 号等历史报告不再作为数据来源；
4. 标注需更新文档：03（答辩策略仍 10-18 v1 口径）、12（文献需扩到 66 条）、论文初稿（未同步 12-05 数据）；
5. 清理多余 `.DS_Store`（不影响版本库）。

---

## 5. 当前待办（需用户/后续处理）

| # | 事项 | 说明 |
|---|---|---|
| 1 | **推送远端** | 本地领先 origin/master 90 个提交，尚未 `git push` |
| 2 | 证据感知复评（--grounded-judge） | 代码已上线，尚未对现有生成产物跑实测 |
| 3 | 模拟学生清理 | `sim_stu*` 20 个仍 active；补拍/验收后可停用 |
| 4 | 30 题人工双盲 κ | 生成层人工抽检未启动 |
| 5 | 中期报告 + 论文同步 | 中期报告未写；论文初稿未同步 12-05 最新数据 |
| 6 | 03 号答辩策略更新 | 仍为 v1 时代口径 |

---

## 6. 文档健康度（速查）

| 等级 | 文档 |
|---|---|
| ✅ 现行权威 | 16（活）、25（执行日志）、32（总结）、33（复核）、34（核实快照）、35（中期草稿）、31（彩排）、19（接口契约） |
| ✅ 有效方法论 | 02、04、05、06、07、10、12、14、15、22、23、24、29 |
| 🕘 历史留痕 | 01、08、09、11、13、17、18、20、21、26、27、28 |
| ⚠️ 待更新 | 03（答辩策略）、12（文献扩充）、毕业论文初稿（数据同步） |

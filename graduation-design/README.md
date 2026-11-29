# 毕业设计文档工作区 —— 总索引

> **课题**：基于本体与大模型的课程智能问答系统设计与实现（实证课程：《计算机网络》）
> **学生**：王玮琦（202306024111）　**指导教师**：黄猛　**学院**：计算机科学与工程学院 · 计算机科学与技术 · 2023 级 1 班
> **工程底座**：Study-Copilot（FastAPI + Vue3 + PostgreSQL 16/pgvector + Neo4j）
> **本文件是 graduation-design/ 工作区的权威导航**：每份文档的定位、状态与阅读路径以此为准。
> **最近更新**：2026-11-26（Stage 0 开题交付完成后的文档整理）

---

## 0. 当前状态与当前位置

| 维度 | 状态 |
|---|---|
| **任务书阶段** | Stage 0（开题与文献）已交付：开题报告 v1 已于 2026-11-25 发送导师（9204572@qq.com）；外文翻译（[8] Oyewale）已完成；4 篇新增外文已入库 |
| **下一阶段** | Stage 1（2027-01-11 起）：五源语料入库 → LLM 增量抽取与证据复判 → 构建层内在评测，方案见 [15-NEW-TASKBOOK-IMPLEMENTATION-PLAN.md](15-NEW-TASKBOOK-IMPLEMENTATION-PLAN.md) |
| **核心实测资产** | 教学本体 v1：523 概念 / 582 关系（225 active）/ 20 项 CQ 全过 / 标注覆盖 97.09%；Net-Eval 100 题 M0–M5 消融已跑通（M1 Hybrid R@10 0.7793，DP 0.44→0.72） |
| **未完成** | 任务书新增三块：OWL/RDF + Neo4j 图存储、LLM 自动化构建本体 + 人工审核台、G0–G3 生成层评测；论文第 5 章实验数据待 v2 实测回填 |

---

## 1. 文档清单（01–18 编号文档 + README）

| # | 文件 | 定位 | 状态 |
|---|---|---|---|
| 01 | [01-GRADUATION-THESIS-PLAN.md](01-GRADUATION-THESIS-PLAN.md) | 开题规划：背景、理论根基（ZPD/认知支架）、四大创新点、20 项 CQ 矩阵、评测方案 | 历史定稿（10-31，开题前）；创新点表述部分被 15 号"双驱动"范式扩展 |
| 02 | [02-ENGINEERING-IMPLEMENTATION.md](02-ENGINEERING-IMPLEMENTATION.md) | 工程规格：源码锚点、DB Schema、隔离式实验通道（3 条缝合线） | 有效；实验通道已落地，§2.1 表已随 v1 迁移更新 |
| 03 | [03-DEFENSE-AND-QA-STRATEGY.md](03-DEFENSE-AND-QA-STRATEGY.md) | 答辩策略：评委质询预案、攻防话术、演示指南 | **待更新**（10-18 v1 时代口径，需按 15 号双驱动方案改写） |
| 04 | [04-TRACEABILITY-AUDIT.md](04-TRACEABILITY-AUDIT.md) | 溯源核查：全文档逐条断言的实证性审计方法与结论 | 有效（方法仍适用） |
| 05 | [05-ONTOLOGY-CONSTRUCTION-SPEC.md](05-ONTOLOGY-CONSTRUCTION-SPEC.md) | 本体构建规格：5 类实体/关系 Schema、多信号融合流水线、Kahn 防环、传递约简、CQ | 有效；v2 阶段将在此基础上加 OWL 2 DL 公理约束与推理规则 |
| 06 | [06-FACTCHECK-AND-LITERATURE-REVIEW.md](06-FACTCHECK-AND-LITERATURE-REVIEW.md) | 文献核查协议（三步：页锚抽取→NFKC+grep→未命中整份弃用）与核查结论 | 有效；引用任何外文数值前的必读协议 |
| 07 | [07-CHUNKING-STRATEGY.md](07-CHUNKING-STRATEGY.md) | 切块策略：PPTX 视觉切片 v1→v3 演进、答案隔离契约、质量门禁 | 有效（v1 基线依据） |
| 08 | [08-ACTUAL-PROGRESS.md](08-ACTUAL-PROGRESS.md) | **实际进度工作留痕**：甘特对照、逐轮执行记录（7 轮判读）、DB 表计数 | 有效（append-only 日志，约 100KB，查历史决策看这里） |
| 09 | [09-CHUNK-SPOT-CHECK.md](09-CHUNK-SPOT-CHECK.md) | 切片质量抽检记录（含 OCR 评审修复） | 历史留痕 |
| 10 | [10-EXAM-QUESTIONBANK.md](10-EXAM-QUESTIONBANK.md) | 408 题库工程：99 题结构化、题面/答案物理隔离 | 有效 |
| 11 | [11-ONTOLOGY-V0.md](11-ONTOLOGY-V0.md) | 本体 v0 报告（208 概念 / 458 候选 / 5 项 CQ 抽检） | **历史留痕**（已被 13 号 v1 报告取代，读 13 即可） |
| 12 | [12-LITERATURE-AUDIT.md](12-LITERATURE-AUDIT.md) | 文献审计：62 条参考文献逐条评级（A 37/B 1/C 0）、引注分布 | 有效；v2 需扩至含 [7]–[10] 的 66 条 |
| 13 | [13-ONTOLOGY-V1-AND-NET-EVAL.md](13-ONTOLOGY-V1-AND-NET-EVAL.md) | **本体 v1 实测报告**：523 概念/582 关系/20 CQ 全过 + Net-Eval M0–M5 消融数据 | 有效（v1 基线事实来源） |
| 14 | [14-AUTO-ONTOLOGY-BORROW-PLAN.md](14-AUTO-ONTOLOGY-BORROW-PLAN.md) | NVIDIA auto-ontology 对照与借鉴（A/B/C 分级） | 有效；pending→active ≙ Certify 论证可直接用于论文 |
| 15 | [15-NEW-TASKBOOK-IMPLEMENTATION-PLAN.md](15-NEW-TASKBOOK-IMPLEMENTATION-PLAN.md) | **新任务书 v2.0/v2.1 实施计划**：双驱动范式、LLM 建本体、OWL+Neo4j、五模块、M0–M5+G0–G3 双层评测、Stage 0–4 里程碑 | 有效（任务书基线总方案） |
| 16 | [16-PROGRESS-TRACKER.md](16-PROGRESS-TRACKER.md) | **实际完成进度表**：活文档，逐项记录 Stage 0–4 完成状态、门禁基线与外部阻塞 | **活文档**（当前总体进度 73%） |
| 17 | [17-DYNAMIC-ONTOLOGY-AND-DUAL-ROLE-DESIGN.md](17-DYNAMIC-ONTOLOGY-AND-DUAL-ROLE-DESIGN.md) | 2026-11-27 导师沟通纪要：动态本体、Palantir 初步对比、双端需求与代码出处索引 | 沟通备忘（4 处代码事实偏差已在 18 号订正） |
| 18 | [18-PALANTIR-DUAL-ROLE-EXECUTION-PLAN.md](18-PALANTIR-DUAL-ROLE-EXECUTION-PLAN.md) | **第 8 版基准 + Palantir 三层架构 + 双端详细设计与 Wave 0–5 推进计划**：6 个 Action Type + 3 个 Function、教师 T1–T5 / 学生 S1–S4 规格与答辩剧本 | **当前施工总计划**（2026-11-27 定稿） |

---

## 2. 按用途的阅读路径

| 你要做什么 | 按这个顺序读 |
|---|---|
| **了解课题全貌**（第一次看） | README（本文件）→ 15 号 §1 → 13 号 |
| **开题/答辩陈述** | 01 号（学术框架）→ 15 号（当前方案）→ 13 号（实测证据）→ 03 号（质询预案，待更新） |
| **工程实现** | 02 号（架构与缝合线）→ 05 号（本体规格）→ 07 号（切块）→ 10 号（题库）→ 15 号 §3 |
| **写论文** | 12 号（文献）→ 06 号（引用核查协议）→ 13 号（实验数据）→ 08 号（进度事实） |
| **查历史决策** | 08 号（逐轮留痕）→ 11 号（v0）→ 09 号（切片抽检） |

---

## 3. 子目录与提交物

```
graduation-design/
├── README.md                    ← 本文件（权威索引）
├── 01–15 号文档                 ← 编号文档，见上表
├── artifacts/                   ← 架构图（dark/light SVG+PNG）+ 交互网页 index.html + 实机截图
├── netqa_corpus/                ← 语料与派生产物
│   ├── 01-教材/ 02-课件/ 03-真题/    ← 原始语料（v1 基线）
│   └── _derived/                ← 切片/本体/题库/评测产物 + refs_fulltext_foreign/（4 篇新外文页锚文本）
│                                    + exp_netqa_v1_backup.dump（v1 冷备份）+ v1_artifacts.sha256
├── 参考论文/                    ← 文献池（PDF 共 55 篇 = 原 51 + 新增 4）
│   ├── 1-领域本体构建/ 2-RAG与GraphRAG/ 3-领域问答系统应用/
│   ├── 4-任务书新增外文[7]-[10]/   ← 2026-11-24 任务书新增，著录已外部核验
│   ├── README.md                ← 文献池索引（分组表/采纳结论）
│   ├── 外文精读档案与引用定稿.md / 补充文献候选清单.md
│   └── .gitignore               ← 忽略 *.pdf（约 100MB 二进制不进版本库）
├── 毕业论文所需材料20261012/      ← 官方表格与提交物（仅放应提交/归档的材料）
│   ├── 王玮琦 …开题报告v1.docx     ← **已发送导师的定稿**（11-25）
│   ├── 外文翻译_Oyewale_LLM驱动本体构建.docx ← 已完成的指定篇翻译
│   ├── 王玮琦 …设计与实现 .doc    ← 导师 2026-11-24 返回版任务书（正式版）
│   └── 0/1/2/4–8 号官方表格 + 参考模版 + 撰写规范
├── working-notes/               ← 工作草稿（非交付物，本次整理移入）
│   ├── 给黄老师的开题口径确认-消息稿.txt
│   ├── 新增外文下载清单.txt
│   ├── 任务书-导师返回版-文本提取.txt
│   └── 材料清单-文本提取.txt
└── 毕业论文初稿-*.docx           ← 论文初稿（651 段；**文件名与正文仍为旧题名**，待改名与内容同步，见 §5）
```

---

## 4. 2026-11-26 整理记录

1. **清理**：删除 4 处 `.DS_Store`、2 个空目录（`User-todo/`、`netqa_corpus/99-待归类/`）；
2. **归档**：4 篇任务书新增外文 PDF 从 `参考论文/` 根目录移入 `4-任务书新增外文[7]-[10]/`（按任务书编号命名），并在 `参考论文/README.md` 补第 4 节索引表；
3. **分流**：4 个工作草稿 txt 从官方材料夹 `毕业论文所需材料20261012/` 移入 `working-notes/`（官方材料夹只保留应提交/归档材料，24 项）；
4. **重建索引**：本 README 重写为权威导航（旧版为 10-18 开题规划期口径，缺 14/15 导航且题名为旧题）。
5. **论文初稿改名（11-26 追加）**：文件名与封面题名统一为新题名《基于本体与大模型的课程智能问答系统设计与实现》（英文题名同步为 `...Based on Ontology and Large Language Models`）；旧题名全文 0 处残留。

---

## 5. 待办（需用户决定）

| # | 事项 | 说明 |
|---|---|---|
| 1 | ~~论文初稿改名~~ **（2026-11-26 已完成）** | 文件名已改为 `毕业论文初稿-王玮琦-基于本体与大模型的课程智能问答系统设计与实现.docx`；封面中文题名与英文题名核查均已是新题（旧题在正文 0 处残留）。注：正文内如各章标题、致谢等处如再出现旧题表述，属论文内容修改，需在论文修订轮处理。 |
| 2 | 03 号答辩策略更新 | 仍为 10-18 v1 口径，未反映双驱动范式与 M0–M5/G0–G3 双层评测；建议 Stage 3 前改写。 |

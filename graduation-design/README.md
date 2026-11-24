# 计算机网络课程自适应问答系统 —— 毕业设计全景方案包

> **课题定名**：基于领域本体的《计算机网络》课程自适应问答系统研究与实现  
> **英文题目**：*Adaptive Question-Answering System for Computer Networks Course Based on Domain Ontology*  
> **学科领域**：计算机科学与技术 / 软件工程 / 知识工程与智能教育（AIED）  
> **工程底座**：Study-Copilot (FastAPI + Vue3 + PostgreSQL 16/pgvector + Langfuse)  

---

## 1. 方案包目录架构与导航

```
graduation-design/
├── README.md                      # 本全景导读与交付说明
├── 01-GRADUATION-THESIS-PLAN.md    # [学术与开题] 课题背景、理论根基、四大创新点、CQ矩阵与评测方案
├── 02-ENGINEERING-IMPLEMENTATION.md# [工程与落地] 源码精确锚点、0-LLM标注、PostgreSQL表结构与zhparser依赖修复
├── 03-DEFENSE-AND-QA-STRATEGY.md   # [答辩与评审] 评委典型质询、攻防预案、对比论据与现场演示指南
├── 04-TRACEABILITY-AUDIT.md        # [溯源核查] 全文档逐条断言的实证性审计与来源核对结论
├── 05-ONTOLOGY-CONSTRUCTION-SPEC.md# [本体专论] 教学概念图谱Schema设计、多信号融合构建流水线与传递约简评测
├── 08-ACTUAL-PROGRESS.md           # [实际进度] 各阶段甘特对照、执行留痕、数据库表计数与五轮判读
├── 10-EXAM-QUESTIONBANK.md         # [题库工程] 408 统考真题结构化与切片答案物理隔离入库报告
├── 11-ONTOLOGY-V0.md               # [本体原型] 教学本体 v0 原型构建结果与 5 项 CQ 抽检记录
├── 12-LITERATURE-AUDIT.md          # [文献审计] 62 条参考文献真实度逐条评级、引注分布与全表核对
├── 13-ONTOLOGY-V1-AND-NET-EVAL.md  # [实测报告] 教学本体 v1 (523概念/582关系/20CQ) 与 Net-Eval 100 题 M0~M5 消融实测
├── 14-AUTO-ONTOLOGY-BORROW-PLAN.md # [对照与借鉴] NVIDIA/auto-ontology 异同对照、同构点论证与 A/B/C 分级借鉴计划（2026-11-10）
├── 15-NEW-TASKBOOK-IMPLEMENTATION-PLAN.md # [新任务书实施] 2026-11-24 双驱动任务书 v2.0 适配计划（LLM建本体/OWL+Neo4j/双层基线/五模块闭环）
└── artifacts/                     # [交互与视觉产物包]（独立便携，离线双击即开）
    ├── index.html                 # 交互式自适应架构全景网页（支持点击节点轮转详情、双向关系跳转与深浅主题）
    ├── net-rag-ontology-architecture.dark.png  # 深色高清全景架构图（适用于答辩 PPT 演示）
    ├── net-rag-ontology-architecture.light.png # 浅色高清全景架构图（适用于毕业论文正文白底排版）
    ├── net-rag-ontology-architecture.dark.svg  # 深色矢量源码图（无损缩放）
    ├── net-rag-ontology-architecture.light.svg # 浅色矢量源码图（无损缩放）
    └── screenshots/               # 实机自动化测试与功能验证截图集
        ├── overview.1440x900.dark.png         # 1440x900 视口全景展示
        ├── detail-verify.1440x900.png         # 点击节点下方轮转详情面板实测
        └── detail-verify.1440x900.docked.png  # 右侧侧栏 Dock 停靠模式实测
```

---

## 2. 核心学术创新点速览（论文答辩重点）

1. **面向计算机网络课程的教学本体形式化建模 (Pedagogical Ontology)**：
   - 超越通用客观实体三元组，以 20 项能力问题（CQs）形式化约束边界，定义 5 类核心实体（Concept、Algorithm、Hardware、DataStructure、State）与 5 类教学拓扑关系（`PrerequisiteOf` 区分 strong/weak、`ContrastsWith`、`PartOf`、`ImplementedBy`、`SolvesProblem`），详见 [05-ONTOLOGY-CONSTRUCTION-SPEC.md](05-ONTOLOGY-CONSTRUCTION-SPEC.md)。
2. **拓扑约束的先修支架定向回溯检索机制 (Scaffolding Retrieval)**：
   - 严格沿 `PrerequisiteOf` 有向无环图（DAG）向上单向定向回溯最大 2 跳，杜绝传统 GraphRAG 无向 BFS 造成的“Token 爆炸”与主题漂移；按 70% 目标切片 + 30% 先修支架实现公平预算分配。
3. **同位概念差异矩阵与对比消歧机制 (Concept Disambiguation)**：
   - 针对“TCP vs UDP”、“电路交换 vs 分组交换”等高频混淆问题，利用 PostgreSQL JSONB `@>` 算子毫秒级命中同位实体，在提示词中自动组装《概念辨析对比矩阵》，强制生成结构化 Markdown 差异表定点消除幻觉。
4. **双轨基线校准与课程问答评测基准 (Net-Eval Benchmark)**：
   - 修复 PostgreSQL `zhparser` 中文分词环境，确立 `Hybrid >= max(BM25, Dense)` 的前置收敛红线；自建包含 100 题涵盖基础定义(30)、先修溯源(30)、易混对比(25)、综合分析(15)的真实教学评测集，定义先修概念覆盖率 (PCR) 与消歧准确度 (DP) 两大创新量化指标。

---

## 3. 交互式架构网页产物说明 (`artifacts/index.html`)

- **便携性**：该单文件 HTML 产物为 100% 独立离线文件，内嵌所有矢量图标、CSS 样式、Web 字体与交互逻辑，**双击即可在任何现代浏览器中直接运行**，无需启动 Node.js 或后端服务；
- **核心交互特性**：
  - **节点点击轮转**：点击图中任意节点，视口下方（或侧栏顶部）实时平滑轮转至该节点的详细设计说明、代码锚点与关键实测数据；
  - **关系链双向穿梭**：详情面板中的“上游来源”与“下游去向”按钮均支持点击跳转，可顺着先修与入库流水线一路穿梭导览；
  - **主题与布局切换**：右上角支持一键切换「深色 / 浅色」主题，支持将底部详情卡片一键停靠至「右侧侧栏 Dock」，适应不同投影仪或大屏演示比例；
  - **工程门禁认证**：已完整通过 `archify` 官方全套自动化真实浏览器门禁（`browser-check` 与 `visual-check`），在 1440×900、1600×1000、1920×1080、2048×1320 四种主流视口下保证 0px 异常溢出，文字清晰可读性达标。

---

## 4. 证据分级与溯源说明

本方案包已完成核心研发阶段并进入**全链路实测落地态**。全部关键指标均有代码、数据库与评测文件严格留痕：

| 标注 | 含义 | 典型示例 |
|---|---|---|
| **【实测】** | 已在真实环境跑出且有归档可复现 | 库内 1804 行 chunk / 23 条文档记录；概念注入 +540 B/行；mmarco hybrid R@10 0.7183（三次 0.7183/0.6717/0.7017）< dense 0.8300 < BM25 0.8450；financeqa 无词典 zhparser 0.806→0.603 |
| **【规划】** | 本毕设方案设定、尚未实施 | 2,200 chunk 的网络课程语料、100 题 Net-Eval、`ontology_concepts`/`ontology_relations` 两表、先修回溯与消歧两大检索机制 |
| **【待定】** | 方案已提出但未给出量化值 | 概念抽取超时熔断阈值、PCR/DP 达标线、`exp_netqa_ontology_build` 任务超时取值 |

**关键事实核验**（详见 [04-TRACEABILITY-AUDIT.md](04-TRACEABILITY-AUDIT.md)）：
- 网络课程语料（2,820 切片）与 **Net-Eval 100 题真实教学评测集**（`graduation-design/netqa_corpus/_derived/netqa_eval_v1/questions.jsonl`）**已全量构建并完成实测**；
- 教学本体 v1（523 概念 / 582 关系 / 225 active 强边 / 0 环）与自适应检索（Hybrid RRF / 先修支架 70/30 / 对比消歧）**已在 `backend/app/experimental/netqa/` 完整落地并接入数据库**；
- 所有源码锚点（`document_service.py:256/271`、`pgvector_store.py:100/263`、`task_worker.py:149/155`、`init-zhparser.sql:11`、迁移 `f1a2b3c4d5e6:57-59`）均已逐行打开核对，行号精确。

---

## 5. 与既有仓库的对应映射关系

| 毕业设计方案文件 | 对应的工程底座源码与技术文档 |
|---|---|
| 教学本体数据表结构 | `backend/alembic/` (SQLAlchemy 2.0 异步迁移)；DDL 依据 thesis §4.1 与 [05-ONTOLOGY-CONSTRUCTION-SPEC.md](05-ONTOLOGY-CONSTRUCTION-SPEC.md) |
| 教学概念图谱构建规范 | [05-ONTOLOGY-CONSTRUCTION-SPEC.md](05-ONTOLOGY-CONSTRUCTION-SPEC.md) (多信号融合、Kahn防环、传递约简与掌握度裁剪) |
| 0-LLM 概念标注流水线 | `backend/app/services/document_service.py:256`（`end_stage("chunk")`）~ `:271`（`start_stage("embed")`） |
| 异步构建图谱任务 | `backend/app/core/task_worker.py:149`（既有 `document_auto_tag` 分支之后拟新增 `exp_netqa_ontology_build`（实验包注册，见 02 §6））；未知类型在 `:155` 抛 `ValueError` |
| 双轨检索与先修路由 | `backend/app/core/pgvector_store.py:263` (`async def search(`)；RRF 常量 `_RRF_K=60` 于 `:34` |
| 中文全文检索环境收敛 | `deploy/postgres/init-zhparser.sql:11`（`IF NOT EXISTS cfgname='zh'` 静默跳过）+ `Dockerfile`；收敛顺序见 integ §7.1 |
| 检索评测与基准实验 | `backend/evaluation/` (`harness.py`, `chunking_eval.py`, `results/` 45 个 JSON / 51 条目归档)；`run.py:123-126` 注册稠密/混合/重排方法 |
| 隔离式实验通道 | `backend/app/experimental/netqa/` + `frontend/src/experimental/netqa/`（唯一缝合线 3 条，见 02 §6） |

---

## 6. 版本与溯源更新（2026-10-18）

- **事实来源已补写**：`NET_ONTOLOGY_RAG_THESIS_PLAN.md`（《计算机网络》版）。旧 `OS_ONTOLOGY_RAG_THESIS_PLAN.md` 仅作"前身方案"存档，**不再作为本课题事实来源**。
- **分节锚点统一**：01/02/03/04 中 `thesis §x.y` 一律指向上述网络版；原先的"文件行号"式引用已全部改为分节引用，避免改写后漂移。
- **复核报告**：`06-FACTCHECK-AND-LITERATURE-REVIEW.md`（含 6 篇文献中的 2 篇精读、基线与消融定稿、8 条修订清单）。
- **已知未解释项**：`mmarco` hybrid 的 R@1 异常（见 04 报告 §5.2），复现前不得作为论据引用。
- **工程全链路闭环与消融实测（2026-10-31）**：
  - 教学本体扩充至 **523 概念**（5 类实体齐全），10 个未命中概念全部对齐别名清零，标注覆盖率提升至 **97.09%**（11,550 条）；
  - 5 类教学拓扑关系扩至 **582 条**，强先修关系经 Kahn 检测 **0 环**，传递约简剔除 **4 条** 冗余直连边，**225 条强边激活为 active**；
  - **20 项能力问题（CQ-01 ~ CQ-20）形式化验证 100% 全部 PASS（20/20）**，输出报告沉淀至 `cq_report.md` 与 [13-ONTOLOGY-V1-AND-NET-EVAL.md](13-ONTOLOGY-V1-AND-NET-EVAL.md)；
  - 落地自适应检索管线，突破分词 AND 语义陷阱（OR 检索命中 311 块），严格落实 70% 目标 + 30% 支架公平预算分配与同位对比矩阵；
  - Net-Eval 100 题（A:30 / B:30 / C:25 / D:15）全量消融实测产出真实数据：M1 Hybrid R@10 **0.7793** 确立优于纯向量基准，M3/M5 消歧准确度 (DP) 跃升至 **0.7200 (+24%)**，平均延迟维持在 **90~120ms**；
  - 隔离式 API 路由（`/api/experimental/netqa/*`）与前端实验工作台（`NetQAView.vue`）全面上线，全量测试全绿。


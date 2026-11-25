# 新任务书适配实施计划 v2.1（LLM 本体构建 / OWL 与 Neo4j 图存储 / 本体引导 GraphRAG / 双层基线消融）

| 属性 | 内容 |
|---|---|
| **文档定位** | 针对导师 2026-11-24 返回版任务书，经导师视角评审纠偏后打磨形成的学术方法学严密、五模块闭环可演示、里程碑倒排可推进的总体实施方案（v2.1） |
| **触发依据** | `毕业论文所需材料20261012/王玮琦 基于本体与大模型的课程智能问答系统设计与实现 .doc`（导师返回版任务书，2026-11-24）及 `毕业设计工作进度安排20261012.doc` |
| **关联课题** | 基于本体与大模型的课程智能问答系统设计与实现（实证课程：《计算机网络》） |
| **工程底座** | Study-Copilot；隔离式实验通道 `backend/app/experimental/netqa/` + `frontend/src/views/NetQAView.vue` |
| **质量门禁** | 对标优秀毕业论文红线：**文字复制比 ≤ 20%，全文疑似 AIGC 生成率 ≤ 20%**；后端 pytest 与前端 vue-tsc 零回退 |
| **撰写与修订** | 2026-11-24（v1 初稿 → v2 导师审定打磨版）→ **2026-11-25 v2.1**（开工前准备期实测纠偏：修正 `corpus_version` 基线值、废止 `signal` 列宽迁移、更正前端类型检查命令；详见各节纠偏框） |
| **上游文档** | [01](01-GRADUATION-THESIS-PLAN.md)（开题规划）、[02](02-ENGINEERING-IMPLEMENTATION.md)（工程规格）、[05](05-ONTOLOGY-CONSTRUCTION-SPEC.md)（本体构建规格）、[06](06-FACTCHECK-AND-LITERATURE-REVIEW.md)（文献核查协议）、[07](07-CHUNKING-STRATEGY.md)（切块策略）、[13](13-ONTOLOGY-V1-AND-NET-EVAL.md)（v1 实测报告）、[14](14-AUTO-ONTOLOGY-BORROW-PLAN.md)（NVIDIA auto-ontology 对照） |
| **证据分级** | **【实测】** = 本次连库/读码核实；**【规划】** = 本计划提出、尚未实施；**【待确认】** = 本周需用户或指导教师拍板 |

> **v1 → v2 核心纠偏摘要（8 项硬伤修正）**：
> 1. **阶段优先级纠偏**：将 12 月 6 日硬截止的**开题报告改写 + 外文翻译**提至最高优先级 `Stage 0 (P0)`，废除将外文翻译列为“P3 可选、不承诺”的违约写法。
> 2. **评测维度解耦**：纠正原方案把无检索的“纯 LLM 基线”硬塞进纯检索评测脚本 `netqa_eval.py`（M0–M5 仅测检索、未调 LLM 生成）且错误定义“词表外即幻觉”的方法学漏洞，重构为**「检索层消融 (M0–M5) + 生成层端到端对比 (G0–G3)」双层评测体系**。
> 3. **本体自动构建升维**：在完整保留 v1 规则资产基础上，补齐 **T-Box Schema 约束下的 LLM 增量候选抽取 + 原文证据句 (`evidence_quote`) 锚定复判 + 构建期内在质量评测**，避免“大模型自动化构建”缩水为仅复判旧弱边。
> 4. **OWL 2 DL 规范建模 + Neo4j 真图库落地**：纠正将 523 个具体知识点误建为 `owl:Class` 再连 `ObjectProperty` 的建模偏差（改为 5 顶层类 `owl:Class` + 523 知识点 `owl:NamedIndividual`）；采用 **OWL/RDF 标准文件导出 (`rdflib`/`owlrl`) + Docker `Neo4j 5 Community` 真实入库**双轨存储，杜绝拿内存解析库充当图数据库（同时修正任务书笔误 `RFD` → `RDF`）。
> 5. **约束与推理解耦**：严格区分静态**逻辑公理约束（Validation，3 条）**与动态推导隐含新三元组的**教学推理规则（Reasoning，3 条）**。
> 6. **语料双版本隔离**：核实本地无中文教材 PDF，启用 `corpus_version` 双版本（基线层冻结护住 M0–M5 基准，`netqa_v2` 补齐大纲 `syllabus` + 清洗后教材核心章 `textbook` + 在线规范资源 `online`，五源齐备）。*（2026-11-25 更正：基线层的真实值为 `netqa_v3` + `netqa_exam_v1` 两个，非单一 `v1`，详见 §3.1）*
> 7. **五模块一体化闭环**：打通任务书点名的「文档管理 → 知识抽取 → 本体生成 → 本体可视化 → 知识问答」5-Tab 实验工作台，解决主产品 `documents` 表与 `exp_netqa_*` 表物理隔离无法串联演示的问题。
> 8. **评优与过程合规**：纳入学院查重 ≤ 20%、AIGC ≤ 20%、每周指导记录留痕及任务书/开题/封面三处校名与题目一致性核查。
>
> **v2.0 → v2.1 开工前实测纠偏（3 项，2026-11-25 连库/读码核实）**：
> 1. **`corpus_version` 基线值纠偏**：v2.0 通篇把基线层写作 `corpus_version = "v1"`，实测存量 20 篇文档实际为 **`netqa_v3`（9 课件）+ `netqa_exam_v1`（11 真题）**，由 `netqa_ingest.py --version` 写入，代码无任何位置硬编码 `"v1"`。若照原文实现，新 SQL 契约将 0 命中并静默破坏 M0–M5 可复现性。已改为 `V1_VERSIONS = ("netqa_v3", "netqa_exam_v1")`，并统一 SQL 写法为 `WHERE d.corpus_version = ANY(:corpus_versions)`。
> 2. **废止 `signal` 列宽迁移**：v2.0 要求新迁移执行 `ALTER COLUMN signal TYPE VARCHAR(128)`（理由是初始迁移只建了 `VARCHAR(32)`）。实测 **Head 迁移 `0f1e2d3c4b5a:108` 已将其扩为 `String(96)`，与 ORM 一致**，该补丁已无必要，相关条目标注作废。
> 3. **前端类型检查命令更正**：v2.0 写 `npm run type-check`，实测 `frontend/package.json` **无此 script**；CI 实际用的是 `npx vue-tsc --noEmit`（`.github/workflows/test.yml:122`），已更正。

---

## 1. 任务书原文逐条映射与「双驱动」架构总览

> 以下引文逐字取自导师返回版任务书 `P003`（题目）、`R0C1`（主要研究内容、方法和要求）、`R1C1`（进度计划）、`R2C1`（主要参考文献）。

### 1.1 课题定位与「双驱动」范式

> **原文（P003 & R0C1）**：
> - 题目：「基于本体与大模型的课程智能问答系统设计与实现」
> - 定位：「本系统是“基于本体与大模型技术双驱动的课程智能问答系统”，主要研究教学本体构建和课程智能问答两部分。」

**映射与定位升级**：题名由旧版《基于领域本体的〈计算机网络〉课程自适应问答系统研究与实现》正式定名为《基于本体与大模型的课程智能问答系统设计与实现》（正文明确以《计算机网络》课程为实证对象）。**「双驱动」是全部设计与写作的总纲**：
- **正向驱动（LLM → Ontology）**：在顶层教学本体 Schema（T-Box）约束下，由大模型驱动多源异构课程资源的知识抽取与证据锚定关系复判，结合图质量护栏与人工审核构建高可信课程本体；
- **反向驱动（Ontology → LLM）**：在问答阶段，由课程本体的有向先修拓扑（`PrerequisiteOf` DAG）与易混对比网络（`ContrastsWith`）引导 GraphRAG 混合检索与支架式上下文组装，约束大模型生成符合认知阶梯、零概念倒置的教学解答。

```mermaid
flowchart LR
    subgraph S1["多源课程语料库 (v1冻结 + v2五源)"]
        C1["教学大纲 / 教材核心章"]
        C2["配套课件 (9章 PPTX)"]
        C3["408真题 / 在线规范文档"]
    end

    subgraph S2["驱动一：T-Box约束下 LLM+规则协同本体构建"]
        E1["规则词典初筛 + LLM增量抽取"]
        E2["证据锚定 LLM 关系复判 (llm_judge)"]
        E3["质量护栏 (Kahn无环/传递约简/OWL推理)"]
        E4["教师人工审核台 (pending -> active)"]
        E1 --> E2 --> E3 --> E4
    end

    subgraph S3["双轨本体持久化"]
        DB1["OWL 2 DL / Turtle 标准文件"]
        DB2["Neo4j 5 图数据库 (持久化/Cypher/全局图)"]
        DB3["PostgreSQL + pgvector (在线混合索引)"]
    end

    subgraph S4["驱动二：本体引导 GraphRAG 混合问答"]
        R1["实体链接 + Hybrid RRF 检索"]
        R2["有向先修回溯 (<=2跳, 70/30预算)"]
        R3["ContrastsWith 差异矩阵注入"]
        R4["结构化支架答案生成与坐标溯源"]
        R1 --> R2 --> R3 --> R4
    end

    S1 --> E1
    E4 --> DB1
    DB1 --> DB2
    E4 --> DB3
    DB2 -.->|"Cypher查询与图谱展示"| R2
    DB3 --> R1
```

### 1.2 三项主要研究内容逐条对标

> **原文（1）**：「教学本体构建：选取《计算机网络》课程资源，包括教材、教学大纲、课件、习题、网络在线资源等；研究课程本体的构建，利用大模型技术自动化构建课程本体，加上人工审核。确定领域知识类别、实体、关系、逻辑约束等，编写相关推理规则。」

| 子要求 | 当前状态【实测】 | 真实缺口诊断 | v2.1 落地方案 | 阶段 |
|---|---|---|---|---|
| 课程资源：教材、教学大纲、课件、习题、网络在线资源 | `exp_netqa_documents` 仅课件 9 份 (`slides`) + 408 真题 11 份 (`exam`)，共 20 篇 / 1,767 单元 / 2,820 切片；`01-教材/` 仅英文 Dordal PDF，无中文教材 PDF | 缺中文教材核心文本 + 教学大纲 + 在线资源；且直接混入新语料会污染 v1 消融基准 | `corpus_version=v1` 冻结；新建 `v2` 补入**教学大纲 (`syllabus`) + 数字化教材核心章 (`textbook`) + 在线规范/实验指导 (`online`)** | Stage 1 |
| 利用大模型技术自动化构建本体 | 现为 **0-LLM 规则管线**（`ontology.py`）：静态种子词表 523 概念 + 7 路规则信号，582 条边中 225 `active` / 357 `pending` | 缺新文档 LLM 概念/关系抽取与证据锚定复判，缺构建层对比实验 | 实现 `llm_extractor.py`（增量抽取对齐）+ `llm_judge.py`（原文子串强校验复判）+ 抽样章节构建内在评测 | Stage 1 |
| 加上人工审核 | `models.py:148` 已有 `status` 状态机，无审核字段与前端界面 | 缺审核溯源字段与前端交互台 | 扩展 `reviewed_by/at`、`rejected` 状态与 Tab 2 人工终审队列面板 | Stage 1 & 3 |
| 确定领域知识类别、实体、关系、逻辑约束 | 5 类实体 + 5 类关系已定义，20 项 CQ 全过，Kahn 无环已实现 | OWL 形式化公理约束未独立声明 | 声明 **C1–C3 三类逻辑公理约束**（值域约束、强先修反对称无环、先修与对比属性互斥） | Stage 2 |
| 编写相关推理规则 | 仅传递约简，无正向知识推理规则 | 缺推导隐含新关系的推理规则 | 实现 **R1–R3 三条教学推理规则**（易混对称闭包、多跳先修传递、机制-算法-故障排障属性链） | Stage 2 |

> **原文（2）**：「本体存储：构建好的本体，以OWL、RFD等形式文件保存，并导入进相关图数据库进行本体存储。」*(注：原文 `RFD` 为笔误，开题与论文统一规范写作 `RDF`)*

| 子要求 | 当前状态【实测】 | 真实缺口诊断 | v2.1 落地方案 | 阶段 |
|---|---|---|---|---|
| OWL/RDF 序列化文件 | 仅 PostgreSQL 五张 `exp_netqa_*` 表 + `netqa_ontology_v1/*.jsonl` | 无 `.owl`/`.ttl` 标准文件；需严防将个体误建为 `owl:Class` | 基于 `rdflib` + `owlrl` 实现 **OWL 2 DL 标准导出**（5 顶层 `owl:Class` + 523 `owl:NamedIndividual`） | Stage 2 |
| 图数据库存储 | `rdflib` / `owlrl` / `neo4j` 均未安装（仅 `networkx` 已装） | 内存库 `rdflib` 不属于图数据库，无法通过中期/答辩图库核验 | 部署 **Docker `Neo4j 5 Community`** + 官方 `neo4j` 驱动同步脚本，支持 Cypher 查询与无容器优雅降级 | Stage 2 |

> **原文（3）**：「课程知识问答系统：研究基于本体引导的 GraphRAG 混合检索。系统设计后端以Python框架为主，前端采用Vue3。系统设计文档管理模块、知识抽取模块、本体生成模块、本体可视化模块、知识问答模块等。系统进行消融实验，验证本体和大语言模型结合与纯大语言模型或者RAG模型进行基线对比。」

| 子要求 | 当前状态【实测】 | 真实缺口诊断 | v2.1 落地方案 | 阶段 |
|---|---|---|---|---|
| 本体引导的 GraphRAG 混合检索 | `retrieval.py` 已实现 Hybrid RRF + `PrerequisiteOf` 有向回溯 ≤2 跳 + 70/30 预算 + `ContrastsWith` 差异矩阵 | 核心检索已就绪；需在 `ontology_v2` 上补跑增益，并在论文对齐 GraphRAG 学术谱系 | 补测 M5-v2 vs M5-v1；论文第 2/4 章阐明有向拓扑约束对朴素无向 GraphRAG 的改进 | Stage 3 & 4 |
| 五大系统模块（文档管理/知识抽取/本体生成/本体可视化/知识问答） | 后端 FastAPI + 前端 Vue3 已就绪；但主产品 `document.py` 与 `exp_netqa_*` 隔离，本体构建仅为 CLI 脚本 | 缺实验通道专属文档管理、抽取审核与异步本体生成服务，演示链条断裂 | 将 `NetQAView.vue` 升级为 **5-Tab 一体化闭环工作台**，打通上传→抽取审核→本体生成与导出→可视化→问答全流程 | Stage 3 |
| 消融实验：本体+LLM vs **纯 LLM** vs **RAG** | `netqa_eval.py` M0–M5 **全部仅测检索切片指标，未调用 LLM 生成答案** | 缺端到端问答生成评测脚本与纯 LLM (`G0`) 基线 | 保留检索消融（M0–M5）；新增 `netqa_gen_eval.py` 执行 **G0(纯LLM) / G1(Hybrid RAG) / G2(无向GraphRAG) / G3(本体GraphRAG)** 四维生成质量对比 | Stage 3 |

### 1.3 研究方法、要求与进度计划映射

> **原文（R0C1 二 & R1C1）**：
> - 研究方案：「文献调研—本体设计—数据入库—系统实现—对比实验—论文撰写。」
> - 方法：「文献研究法、本体工程方法、对比实验法。」
> - 要求：「1、掌握中文分词、文本处理与向量检索、大语言模型技术。2、掌握本体建模与图谱质量校验方法。3、按软件工程规范完成需求分析、设计、编码与测试，保证实验可复现。」
> - 进度计划：
>   1. `2026.11.23 – 2026.12.06`：查阅文献，**外文翻译**，完成开题报告；
>   2. `2027.01.11 – 2027.03.21`：完成课题的总体设计，完成部分任务，并完成中期报告；
>   3. `2027.04.11 前`：完成毕业设计（论文）的全部任务，并形成论文初稿；
>   4. `2027.04.12 – 04.18`：修改论文初稿，形成论文第二稿；
>   5. `2027.04.19 – 04.25`：修改第二稿论文，形成论文正稿；
>   6. `2027.05.03 后`：准备论文答辩。

**关键合规与时间研判**：
1. **第一窗口（12 月 6 日截止）极其紧迫**：必须将「外文翻译」与「新版开题报告」作为刚性交付物优先清零，不得延误学院第 14–15 周学术委员会开题审查。
2. **中期窗口（01.11 – 03.21）工程充裕**：前期已完成 2,820 切片、523 概念与 M0–M5 检索底座，新增工程量约 16–20 个有效工作日，可在 3 月中旬中期检查前实现 100% 功能与实验闭环。
3. **评优红线（依据 `毕业设计工作进度安排20261012.doc` 第五条）**：申评优秀毕业论文须满足**文字复制比 ≤ 20%，全文疑似 AIGC 生成率 ≤ 20%**；寒假及春季学期每周至少一次师生沟通并留存《教师指导记录表》。

---

## 2. 新增外文文献核验与外文翻译方案

> 任务书 `R2C1` 由 6 篇扩至 **10 篇**，新增 [7]–[10] 四篇英文文献，题录均已于 2026-11-24 通过 arXiv / Crossref 核实：

| # | 规范著录（按学校撰写规范：姓前名后缩写、列前三位） | 外部核验结果【实测】 | 论文落位与方法学支撑 |
|---|---|---|---|
| **[7]** | Yu M, Rabhi F, Xia B, et al. OntoMetric: An ontology-driven LLM-assisted framework for automated ESG metric knowledge graph generation[EB/OL]. arXiv:2512.01289, 2025. | **✔ arXiv 已核**（2025-12-01 提交，作者与标题完全一致） | **第 2/3 章核心同构先例**：支撑“顶层本体 Schema 驱动 + LLM 辅助抽取 + 校验闭环”路线 |
| **[8]** | Oyewale A, Soru T. LLM-driven ontology construction for enterprise knowledge graphs[C]//2026 International Conference on Semantic Computing (ICSC). IEEE, 2026: 267-270. | **✔ Crossref 已核**（DOI `10.1109/icsc67292.2026.00044`） | **第 2 章相关工作 & 外文翻译首选候选**：正式出版 IEEE 会议论文（4 页篇幅适中、结构完整） |
| **[9]** | Bian H. LLM-empowered knowledge graph construction: A survey[EB/OL]. arXiv:2510.20345, 2025. | **✔ arXiv 已核**（2025-10-23 提交，作者 Haonan Bian） | **第 2 章综述分类学**：提炼 Schema-constrained 与 Schema-free 构建范式对比 |
| **[10]** | Mihindukulasooriya N, Tiwari S, Enguix C F, et al. Text2KGBench: A benchmark for ontology-driven knowledge graph generation from text[C]//International Semantic Web Conference. Cham: Springer, 2023: 247-265. | **✔ Crossref 已核**（DOI `10.1007/978-3-031-47243-5_14`，ISWC 2023） | **第 3/5 章本体构建内在评测基准**：引入 Ontology Conformance（模式遵从度）与幻觉三元组率指标 |

- **文献引用铁律**：在获取 [7]–[10] 全文并按 `06-FACTCHECK-AND-LITERATURE-REVIEW.md` 三步核查协议（抽带页锚文本 → NFKC 归一化检索 → 核验上下文）复核前，开题报告仅引用其研究主题与框架定位，**严禁编造或转引未核实的具体实验数值**。
- **外文翻译选篇方案【待确认】**：
  - **推荐方案 A**：精译 **[8] Oyewale & Soru (IEEE ICSC 2026, pp. 267–270)** 全文（正式同行评审出版物、无预印本争议、约 3,000–3,500 英文词，可高质量全译）；
  - **备选方案 B**：若学院明确要求外文原文不少于 5,000 英文词（或 2 万印刷字符），改选 **[10] Text2KGBench (ISWC 2023)** 或 **[7] OntoMetric**。

---

## 3. 四大核心技术攻坚方案

### 3.1 多源课程语料治理与双版本隔离（保护 v1 基线不漂移）

利用 `exp_netqa_documents` 已有的 `source_type` 与 `corpus_version` 字段（`models.py:47-48`），实行严格版本隔离：

> **⚠️ 2026-11-25 实测纠偏（v2.0 → v2.1）**：本计划 v2.0 通篇把基线层 `corpus_version` 写作 `"v1"`，与真实数据不符。实测（`psql -d study_copilot`）：存量 20 篇文档的 `corpus_version` 实际为 **`netqa_v3`（9 份课件）** 与 **`netqa_exam_v1`（11 份真题）**，由 `netqa_ingest.py` 的 `--version` 参数写入（`netqa_ingest.py:248/297/434/513`），代码中无任何位置硬编码 `"v1"`。若照 v2.0 原文把默认值设成 `"v1"`，新 SQL 契约将**查不到任何基线数据**（0 命中），并会静默破坏 M0–M5 的可复现性。故本文一律改用 **`V1_VERSIONS = ("netqa_v3", "netqa_exam_v1")`** 表述基线层。

1. **基线冻结层（`corpus_version IN ('netqa_v3', 'netqa_exam_v1')`）**：保持现有 9 份谢希仁第 7 版配套课件（`slides`）+ 408 真题（`exam`）共 2,820 块切片及 SHA-256 签名不变，确保 `13-ONTOLOGY-V1-AND-NET-EVAL.md` 全部检索实验 100% 确定性复现。
2. **五源课程全集（`corpus_version = 'netqa_v2'`）**：
   - `syllabus`（教学大纲）：录入《计算机网络》课程教学大纲（章节学时、先修脉络、考核知识点）；
   - `textbook`（教材核心章节）：精选数字化清洗后的谢希仁《计算机网络（第 7 版）》核心理论小节（经真实页码与跨页断句校验后入库，拒绝未经清洗的劣质扫描全书）；
   - `slides`（课件）+ `exam`（习题/408 真题，严守题面 `text` 与标准答案 `answer/analysis` 检索物理隔离）；
   - `online`（网络在线资源）：精选核心协议 RFC 中文导读与 Wireshark 实验指导在线文档，复用系统 URL 导入清洗入库。
3. **检索源与语料版本强契约（防空查与防串扰）**：
   - **版本隔离参数**：`retrieval.py:search()`、`router.py`（`SearchRequest`/`AskRequest`）与 `netqa_eval.py` 必须显式新增 `corpus_version: str | list[str] | None = None` 参数，并拼入 SQL `WHERE d.corpus_version = ANY(:corpus_versions)`（异步驱动对 `IN (...)` 支持不佳，统一用 `= ANY(数组)`，与 `test_netqa_retrieval.py` 现有写法一致）；
     - 默认 `None` = 不限版本（保持现状，回归安全）；
     - 传 `"netqa_v3,netqa_exam_v1"` 或该列表 = 锁死 M0–M5 既有基线；
     - 传 `"netqa_v2"` = 只检索五源全集。
     - **禁止**把基线层写成单一字符串 `"v1"`（真实值为两个，见上方纠偏框）。
   - **`source_type` 归一化**：现有 SQL（`retrieval.py:109`）以 `NULL` 表示全部来源，严禁将字符串 `"all"` 直接传入 SQL（会导致 0 命中）；在 `router.py` 入口统一将 `"" / "all" / None` 归一化为 `None`。

---

### 3.2 T-Box 约束下的「规则初筛—LLM 抽取复判—人工终审」协同构建流水线

1. **阶段一：多信号初筛 + 新文档 LLM 增量抽取（`llm_extractor.py`）**
   - 对既有语料保留 0-LLM 词表最长匹配（11,550 条映射）与 7 路规则信号；
   - 对增量导入文档（如教学大纲、教材小节），在给定 5 类实体与 5 类关系 T-Box 定义及 JSON Schema 约束下，调用大模型抽取新候选概念与候选关系三元组；经别名表与向量相似度执行实体对齐，新概念进入 `pending` 候选池；
   - **动态概念索引刷新契约**：修复 `retrieval.py:38-41` 中 `get_cached_concept_index()` 仅通过 `@lru_cache` 死读静态 `seed_concepts.json` 的局限——为 `exp_netqa_concepts` 增加 `status` 字段（`active | pending | rejected`，存量 523 概念默认 `active`），实体链接改为优先加载库内 `status='active'` 概念，并在概念/关系审核状态变更后自动触发缓存刷新（同时保留 `--ontology-from-file netqa_ontology_v1` 开关以 100% 复现 v1 静态基准）。
2. **阶段二：原文证据句锚定的 LLM 关系复判（`llm_judge.py`）**
   - 对全部 `pending` 候选边（含现有 357 条 `chapter_order_jaccard` 弱边及增量候选边），输入 `(源概念, 目标概念, 候选关系, Top-3 共现切片原文)`，要求输出结构化 JSON：
     `{verdict, relation_type, strength, confidence, evidence_quote, reason}`；
   - **原文锚定硬护栏**：程序自动校验 `evidence_quote`（≥ 8 字）是否为输入证据切片的真实连续子串（归一化空白后精确匹配）；若子串不存在，判定为 LLM 幻觉，强制维持 `pending` 并记 `quote_mismatch`；单条 30s 超时熔断降级，支持断点幂等续跑；
   - **表结构迁移精准规约（Alembic 防踩坑）**：
     - 挂载点：必须指定 `down_revision = "0f1e2d3c4b5a"`（当前仓库唯一 Head 为 `0f1e2d3c4b5a_course_ontology.py`，切勿误挂 `c5d6e7f8a9b0` 造成双 Head 启动卡死）；
     - ~~历史列宽修复~~：**v2.0 此条已作废（2026-11-25 实测纠偏）**。v2.0 称初始迁移 `c5d6e7f8a9b0` 中 `signal` 仅为 `VARCHAR(32)`、需新迁移执行 `ALTER COLUMN signal TYPE VARCHAR(128)`。实测：`c5d6e7f8a9b0:54` 确为 `VARCHAR(32)`，但 **Head 迁移 `0f1e2d3c4b5a:108` 已将其扩为 `String(96)`，与 ORM 定义一致**（`psql information_schema.columns` 实测 `character varying 96`）。故新迁移**无需**再改 `signal` 列宽；若后续确需 >96 的长信号名，应在同一迁移内一并 `ALTER COLUMN signal TYPE VARCHAR(128)`，不要拆成独立补丁；
     - 新增列：`exp_netqa_concepts` 增 `status VARCHAR(16) DEFAULT 'active'`；`exp_netqa_relations` 增 `llm_verdict`、`llm_reason`、`evidence_quote`、`reviewed_by`、`reviewed_at`；不在 ORM 模型层添加 PostgreSQL 专属部分索引，确保 SQLite 内存单测 `create_all` 兼容。
3. **阶段三：本体构建内在评测（Intrinsic Evaluation）**
   - 抽取网络层与传输层代表性章节人工构建金标子图，对比 **B-Rule（纯规则 v1）**、**B-LLM（无规则初筛纯 LLM 端到端抽取）** 与 **B-Hybrid（本文协同流水线）** 的 **Precision、Recall、F1、Schema 违例率（对标 Text2KGBench）、强先修成环数**，并由双人独立盲审计算 **Cohen's κ**。

---

### 3.3 OWL 2 DL 标准建模、逻辑约束/推理规则与 Neo4j 双轨存储

#### （1）OWL 2 DL 规范序列化（`owl_exporter.py`）
严格区分 T-Box（类与属性公理）与 A-Box（命名个体断言），杜绝把具体课程概念建成 `owl:Class` 后直接连 `ObjectProperty` 的建模错误：
- **命名空间**：`http://study-copilot.org/ontologies/netqa#`（前缀 `netqa:`）；
- **T-Box 类（`owl:Class`）**：顶层类 `netqa:TeachingEntity` 下设 5 个互斥子类：`Concept`、`Algorithm`、`Hardware`、`DataStructure`、`State`；
- **T-Box 对象属性（`owl:ObjectProperty`）**：`prerequisiteOf`（子属性 `strongPrerequisiteOf` 声明 `owl:AsymmetricProperty`、`owl:IrreflexiveProperty`）、`contrastsWith`（声明 `owl:SymmetricProperty`、`owl:IrreflexiveProperty`）、`partOf`（声明 `owl:TransitiveProperty`）、`implementedBy`、`solvesProblem`（声明 `rdfs:range netqa:State`）；
- **A-Box 个体（`owl:NamedIndividual`）**：523 个概念导出为对应类下的 `NamedIndividual`（挂载 `rdfs:label`、`skos:altLabel`、`netqa:sectionPath`），关系导出为个体间属性断言并通过 `owl:Axiom` 注解携带 `confidence`、`signal` 与证据切片 URI，同时生成 `ontology.owl`（RDF/XML）与 `ontology.ttl`（Turtle）。

#### （2）逻辑公理约束（Validation）与教学推理规则（Reasoning）

| 类型 | 编号与规则名 | 形式化定义（OWL 2 RL / SPARQL） | 实际作用 |
|---|---|---|---|
| **逻辑约束** | **C1 值域类型约束** | $\text{solvesProblem}(x, y) \implies \text{State}(y)$ | 拦截将协议/算法误作异常状态挂载的非法边 |
| **逻辑约束** | **C2 强先修反对称无环** | $\text{strongPrerequisiteOf}(x, y) \implies \neg \text{strongPrerequisiteOf}(y, x)$ + Kahn 拓扑检测 | 保证先修支架回溯严格有向无环 |
| **逻辑约束** | **C3 先修与对比不相交** | $\text{strongPrerequisiteOf} \sqcap \text{contrastsWith} \sqsubseteq \bot$ | 拦截同一概念对既纵向先修又横向并列对比的逻辑冲突 |
| **推理规则** | **R1 易混对比对称补全** | $\text{contrastsWith}(x, y) \implies \text{contrastsWith}(y, x)$ | 单向标注对比边后自动推理补全反向消歧触发边 |
| **推理规则** | **R2 多跳先修传递推导** | $\text{strongPrerequisiteOf}(x, y) \land \text{strongPrerequisiteOf}(y, z) \implies \text{ancestralPrerequisiteOf}(x, z)$ | 推导跨章节完整前置知识链路 |
| **推理规则** | **R3 跨层排障归因链** | $\text{implementedBy}(m, a) \land \text{solvesProblem}(a, s) \implies \text{mitigatesState}(m, s)$ | 由“机制→实现算法→解决异常”自动推导排障语义边 |

#### （3）Neo4j 5 图数据库双轨落地（`neo4j_store.py`）
- **独立编排不侵入主栈**：遵循 `docker-compose.dev.yml` 覆盖文件惯例，新增独立 `docker-compose.neo4j.yml` 部署 `neo4j:5-community`（宿主机映射 `127.0.0.1:7474:7474` 与 `127.0.0.1:7687:7687`，挂载命名卷 `neo4j_data`），在 `backend/.env.example` 增补可选配置 `NEO4J_URI`、`NEO4J_USER`、`NEO4J_PASSWORD`（默认留空即走降级模式，不影响未装 Docker 环境）；
- 使用官方 Python 异步驱动 `neo4j` 将 OWL / PostgreSQL 中的概念节点与教学关系幂等导入（`MERGE`）Neo4j 图数据库，支持原生 Cypher 路径查询与子图检索；
- **职责边界与优雅降级**：PostgreSQL + pgvector 负责毫秒级在线 Hybrid RRF 检索；Neo4j 负责图本体持久化存储、Cypher 图谱推理查询与原生图库可视化展示。当测试环境未配置或未启动 Neo4j 容器时自动降级回 PostgreSQL，保障 CI 全绿。

---

### 3.4 双层消融评测体系：检索层（M0–M5）+ 生成层端到端对比（G0–G3）

1. **实验一：检索层精细消融（`netqa_eval.py`，100 题确定性复跑）**
   - 保持 M0（Dense）、M1（Hybrid）、M2（无向 2 跳图扩展对照）、M3（对比矩阵）、M4（先修支架）、M5（完整系统）原有指标完全可复现；
   - 新增 **M5-v2（规则+LLM 协同本体）vs M5-v1（纯规则本体）** 对照行，验证大模型参与本体构建对下游检索 `PCR` 与 `DP` 的提升。
2. **实验二：问答生成层基线对比（新增 `backend/scripts/netqa_gen_eval.py`，直接回应任务书基线要求）**
   - 锁定同一底座大模型与解码超参（`temperature=0.0`），在 Net-Eval 100 题上对比四组端到端回答：
     - **G0（Pure LLM）**：纯大语言模型直接作答（零检索、零本体）；
     - **G1（Vanilla Hybrid RAG）**：传统混合检索 RAG（M1 上下文 + LLM）；
     - **G2（Undirected GraphRAG）**：无向图扩展 GraphRAG（M2 上下文 + LLM）；
     - **G3（Ours: Ontology-Guided GraphRAG）**：本文本体引导混合检索问答（M5 上下文 + 推理边 + LLM）。
   - **生成层四维评价指标**：
     - **要点覆盖率（Keypoint Recall, KR）**：对比课件定义与 408 标准解析提炼的金标得分点覆盖率；
     - **认知支架铺垫率（Scaffolding Coverage, SC）**：B/D 类题回答对前置依赖机理的有效铺垫比例；
     - **易混辨析准确率（Contrastive Accuracy, CA）**：C 类题横向对比维度的准确性；
     - **事实幻觉率（Hallucination Rate, HR）**：基于金标参考要点与权威切片的 LLM-as-a-Judge 协议事实核查 + 30 题双人盲审一致性校准（Cohen's κ）。

---

## 4. 五大系统模块一体化工作台设计（`NetQAView.vue` 5-Tab 闭环）

为完整落地任务书要求的五大功能模块，消除实验表与主产品表隔离导致的演示断层，将 `NetQAView.vue` 重构为 5-Tab 闭环系统：

| Tab 序号与模块名 | 后端核心路由（`/api/experimental/netqa/*`） | 核心功能与答辩演示闭环 |
|---|---|---|
| **Tab 1 · 文档管理模块** | `GET /documents`、`POST /documents/upload`、`DELETE /documents/{id}` | 按五类资源（教材/大纲/课件/习题/在线）分类统计、查看切片坐标，支持现场上传课程文档入实验库 |
| **Tab 2 · 知识抽取与审核模块** | `POST /extract/run`、`GET /relations/pending`、`PATCH /relations/{id}/review` | 触发规则+LLM 候选抽取与复判；队列展示 `pending` 边、LLM 判定依据与原文高亮证据句，一键通过/驳回 |
| **Tab 3 · 本体生成与存储模块** | `POST /ontology/build`、`GET /ontology/export`、`POST /ontology/sync-neo4j` | 异步触发防环/约简/OWL 推理编译；展示 20 项 CQ 与 C1–C3 质检结果；一键下载 `.owl`/`.ttl` 并同步 Neo4j |
| **Tab 4 · 本体可视化模块** | 升级 `GET /ontology/subgraph`（支持章节宏观视图、5 类关系着色与推理边标识） | 固定认知分层布局（先修左 / 核心中 / 后继右 / 易混对比边），支持按实体类别、关系类型及状态交互筛选 |
| **Tab 5 · 知识问答模块** | 升级 `POST /ask`（支持 `llm_only` 纯大模型模式与完整溯源元数据） | 同题切换对比 **纯 LLM (G0) vs 传统 RAG (G1) vs 本体引导 GraphRAG (G3)**，直观展示支架回溯与对比消歧表格 |

> **工程接线规范（防主产品冲突与 CI 门禁挂死）**：
> 1. **异步任务命名隔离**：`backend/app/core/task_worker.py:160` 已被主产品占用 `course_ontology_build`；实验通道任务类型必须命名为 `exp_netqa_extract` 与 `exp_netqa_ontology_build`，并设置独立超时常量（`NETQA_TASK_TIMEOUT_SEC = 600`）。
> 2. **脚本路径与 CWD 无关化**：新增脚本（`netqa_gen_eval.py`、`netqa_ontology_export_owl.py` 等）一律仿照 `router.py:41` 使用 `Path(__file__).resolve().parents[2]` 定位仓库根，禁止照搬旧 `netqa_eval.py:37` 的 `"../graduation-design/..."` 相对路径。
> 3. **代码质量三道门禁兼容**：① 依赖同步写入 `backend/pyproject.toml`、`uv.lock` 及兼容层 `backend/requirements.txt`；② 在 `pyproject.toml` 的 `[[tool.mypy.overrides]]` 中将无类型桩的 `"owlrl"`、`"owlrl.*"` 加入 `ignore_missing_imports = true`，所有新增函数严格显式类型注解（禁用隐式 `Optional`）确保 `mypy app` 0 错误；③ 新增模块配套 Mock 单元测试，确保 `pytest` 总覆盖率稳居 `≥ 65%` 门禁之上。

---

## 5. 开工前准备工作清单（Pre-flight Checklist，正式动手前必做）

为避免“边写边返工、改坏旧基线、材料口径不一致”，正式推进前须分两道准入门禁逐项勾销：

### 5.1 第一道准备门禁：开题与文献开工前（启动 Stage 0 前清零）

- [ ] **导师与学院三项口径当面确认**：
  1. **外文翻译要求确认**：向指导教师报备选篇（首选 `[8] Oyewale & Soru, IEEE ICSC 2026`，备选 `[10] Text2KGBench, ISWC 2023`），确认学院是否有最低外文词数/字符数硬指标及统一《外文翻译封面/装订模板》；
  2. **校名表头统一确认**：核对教务系统 2027 届最新官方模板抬头（返回版任务书为“重庆三峡科技大学”，旧撰写规范为“重庆三峡学院”），锁死任务书、开题报告、论文封面三处校名与题目文字 100% 一致；
  3. **提交节点与份数确认**：与班级学委核实第 14–15 周收齐任务书、开题报告纸质版与电子版的精确截止时间及签字流转要求。
- [ ] **4 篇新增英文文献原版 PDF 获取与页锚归档**：
  1. 下载开放获取原文：`[7] arXiv:2512.01289`、`[9] arXiv:2510.20345`；
  2. 通过校园网 IEEE Xplore / SpringerLink 或文献传递获取付费墙原文：`[8] DOI: 10.1109/icsc67292.2026.00044`、`[10] DOI: 10.1007/978-3-031-47243-5_14`；
  3. 统一存入 `graduation-design/参考论文/`，抽取带页锚纯文本至 `netqa_corpus/_derived/refs_fulltext_foreign/`，按 `06-FACTCHECK-AND-LITERATURE-REVIEW.md` 完成引用前核验。

### 5.2 第二道准备门禁：工程与实验开工前（启动 Stage 1 改代码/动库前清零）

- [x] **Git 工作区收口与 v1 基线打标**（2026-11-25 已完成）：
  - 梳理并提交当前工作区未归档改动（含 `models.py`、`chunking.py`、`netqa_ingest.py` 及 `graduation-design/` 文档），打上只读基线标签 `netqa-v1-baseline`（或切出独立开发分支），严禁在未收口脏工作区直接叠加 Alembic 迁移。
  - 实际执行：分两次提交收口（`feat(netqa)` 代码 + `docs(graduation-design)` 文档），annotated tag **`netqa-v1-baseline`** 已指向收口后 HEAD；`.gitignore` 新增排除毕业个人材料与二进制附件。开发分支为 `.agents/worktrees/dsh-22e6c3a2-c930`（`dsh-22e6c3a2-c930`），现领先 master 1 个提交。
- [x] **PostgreSQL 实验表与 v1 派生产物冷备份（防污染兜底）**（2026-11-25 已完成）：
  - 核对 `backend/.env` 中的 `DATABASE_URL`（若使用仓库 `docker-compose.yml` 容器 `study-copilot-db`，宿主映射端口为 `5433`、用户 `study_user`、库 `study_copilot`），对六张 `exp_netqa_*` 表导出独立快照：
    > **2026-11-25 实测**：本机未起 `study-copilot-db` 容器，PostgreSQL 16.14 直接跑在宿主 **5432**（库 `study_copilot`、角色 `wweiqi`、`pg_dump` 16.14 与服务器同版本）。下方命令已按此实际端口执行成功；换机器执行时请按该机 `.env` 调整 `-h/-p/-U`。
    ```bash
    pg_dump -h 127.0.0.1 -p 5433 -U study_user -d study_copilot \
      -t 'exp_netqa_*' -F c -f graduation-design/netqa_corpus/_derived/exp_netqa_v1_backup.dump
    shasum -a 256 graduation-design/netqa_corpus/_derived/netqa_ontology_v1/* \
      graduation-design/netqa_corpus/_derived/netqa_eval_v1/* \
      > graduation-design/netqa_corpus/_derived/v1_artifacts.sha256
    ```
  - 确保任何实验异常可在 1 分钟内通过 `pg_restore` 与 `shasum -c` 无损还原 v1 基线（523 概念 / 582 关系 / 20 CQ / M0–M5 结果）。
- [x] **自动化测试、类型与 Alembic 单头绿灯留底**（2026-11-25 已完成，实测结果见下方注记）：
  - 开工前在 `backend/` 目录下依次验证：`alembic heads`（确认仅 `0f1e2d3c4b5a` 单头）、`ruff check app tests`、`mypy app`、`pytest tests/test_netqa*.py`；在 `frontend/` 下验证 `npx vue-tsc --noEmit`，记录初始绿灯基线。
    > **注 1（2026-11-25 纠偏）**：前端类型检查命令是 **`npx vue-tsc --noEmit`**（CI `.github/workflows/test.yml:122` 即此写法），`frontend/package.json` 中**没有** `type-check` script，v2.0 原文的 `npm run type-check` 会直接报 missing script。
    > **注 2（2026-11-25 实测）**：`pytest tests/` 在 SQLite 下有 **6 个失败**（`test_netqa_retrieval` / `test_netqa_subgraph` / `test_netqa_ask_config`），根因是 SQLite 无法提供 `pg_ts_config`、`ANY(数组)` 与 pgvector `<=>` 操作符；同一批测试连真实 PostgreSQL（`study_copilot`）时 **15 passed**。判定为环境限制而非代码回归。CI 之所以全绿，是因为其 `DATABASE_URL=sqlite+aiosqlite:///./ci-test.db` 且这些用例在其矩阵里被跳过/未覆盖。
    > **注 3（2026-11-25 实测）**：本地需先补齐 `study-c` 环境缺失的 dev 依赖（`mypy`、`types-PyYAML`），否则 `mypy app` 无法执行；`ENCRYPTION_KEY` 必须显式导出（19 个测试因它未设而失败）。
- [ ] **v2 五源课程原始素材采集就位**（Stage 1 第一项工作，尚未就位）：
  - **教学大纲**：获取本校《计算机网络》正式课程教学大纲（DOCX/PDF），归入 `netqa_corpus/00-教学大纲/`；
  - **教材核心章**：准备与现有 9 章课件对齐的谢希仁《计算机网络（第 7 版）》核心小节干净数字化文本，归入 `netqa_corpus/01-教材/`（先做 3 页解析小样抽检通过后再批量入库）；
  - **在线资源**：选定 3–5 篇权威在线教学文档（核心协议 RFC 中文导读、Wireshark 实验指导书）保存离线快照至 `netqa_corpus/04-在线资源/`。
    > **2026-11-25 实测**：`netqa_corpus/` 现有 `01-教材`（仅 Dordal 英文开放教材 PDF）、`02-课件`（28 MB）、`03-真题`、`99-待归类`、`_derived`（19 MB）；`00-教学大纲/` 与 `04-在线资源/` **目录均不存在**，需新建。
- [x] **基础设施预检**（2026-11-25 已完成，除末项外）：
  - [x] **图库容器预检**：Docker Desktop 29.8.1 可用；`7474`/`7687` 端口无占用；`neo4j:5-community`（954 MB）拉取成功；起容器后 `verify_connectivity` / `MERGE` / Cypher `MATCH` 全通过（验证容器已清理、端口已释放）。
  - [x] **依赖兼容预检**：`study-c` 环境装入 `rdflib 7.6.0` / `owlrl 7.6.2` / `neo4j 6.4.1` 无依赖冲突；已同步写入 `pyproject.toml` 并 `uv lock` 再生（251 包）；mypy 豁免已加（`owlrl` 无类型桩、`Vision`/`Foundation` 为 pyobjc 平台桥）。
  - [ ] **主力模型版本与额度冻结**【待用户确认】：选定唯一主力大模型（用于 `llm_extractor`、`llm_judge` 及 `G0–G3` 问答生成），记录精确 `model_name`、检查 API 余额充足（预估总计约 1,000 次调用）并摸底并发速率限制（RPM/TPM），**实验周期内严禁中途更换底座模型**。
    - 数据库最新配置为 stepfun `step-3.7-flash`（`base_url=https://api.stepfun.com/step_plan/v1`），可作为候选；
    - **阻塞原因**：会话安全策略禁止读取 `backend/.env`，Agent 无法取得 API key 去做余额/连通性验证，需用户在本机自行执行确认。

---

## 6. 分阶段里程碑推进表（按硬截止期倒排）

```mermaid
flowchart TD
    S0["Stage 0 (11.25-12.06 P0): 4篇新文献精读 + 外文翻译定稿 + 新版开题报告提交"]
    S1["Stage 1 (01.11-02.05): v2五源语料入库 + LLM增量抽取与证据复判 + 构建内在评测"]
    S2["Stage 2 (02.06-02.25): OWL 2 DL导出 + C1-C3约束与R1-R3推理 + Neo4j 5图库落地"]
    S3["Stage 3 (02.26-03.21): 5-Tab五模块闭环 + G0-G3端到端生成评测 + 中期报告检查"]
    S4["Stage 4 (03.22-05.03+): 论文初稿/二稿/正稿 (查重与AIGC双控<=20%) + 答辩演练"]
    S0 --> S1 --> S2 --> S3 --> S4
```

- **Stage 0（2026-11-25 ~ 12-06，开题门禁期，最高优先级）**：
  1. 向指导教师确认外文翻译选篇（首选 [8] IEEE ICSC 2026）与文档校名抬头；
  2. 下载 [7]–[10] 全文完成页锚精读核验，完成外文翻译中译稿与术语表（2–3 天）；
  3. 按新任务书改写《开题报告》（3 页 A4、封面独立成页，统一新题名，将已完成 v1 本体表述为“前期预研验证基础”，明确双驱动、OWL+Neo4j、五模块与双层消融方案）（1 天）。
  - *验收门禁*：外文翻译原文+译文排版齐备；开题报告严格 3 页不超行、三处题名与抬头 100% 一致、指导教师签字通过。
- **Stage 1（2027-01-11 ~ 02-05，寒假前段）**：
  - 完成 `corpus_version='netqa_v2'` 五源语料扩充（2–3 天）；实现 `llm_extractor.py`、`llm_judge.py`、动态概念索引刷新与 Alembic 迁移（挂 `0f1e2d3c4b5a`，**不再需要** `signal` 列宽补丁），跑完 `ontology_v2` 与抽样章节内在评测（6–7 天）。
  - *验收门禁*：`corpus_version IN ('netqa_v3','netqa_exam_v1')` 下复跑 `netqa_eval.py` M0–M5 数值与 `13` 号报告分毫不差（**注意**：基线层是两个版本值而非单一 `"v1"`，见 §3.1 纠偏框）；`netqa_v2` 五类 `source_type` 全部可查；强先修图 0 环；20 项 CQ 全 PASS；新增单测通过且 `mypy app` 0 错误。
- **Stage 2（2027-02-06 ~ 02-25，寒假后段）**：
  - ~~安装 `rdflib`/`owlrl`/`neo4j`~~ **已于 2026-11-25 准备期完成**（`pyproject.toml` + `uv.lock` + mypy 豁免 + `docker-compose.neo4j.yml` + `.env.example` 均已就位，镜像已拉取并实机验证 Bolt 连通）；本阶段聚焦实现 OWL 2 DL 导出、C1–C3 约束校验、R1–R3 推理规则与 `neo4j_store.py` 同步及测试（6–7 天）。
    > 注：`backend/requirements.txt` 是 `-e .` 兼容 shim（3 行），依赖唯一来源是 `pyproject.toml`，**无需**在其中重复列包。
  - *验收门禁*：`ontology.owl`/`.ttl` 经 `rdflib` 重载个体与关系计数一致、C1–C3 违例数为 0；Neo4j 容器启动时 Cypher 查询命中、关闭容器时后端单测 100% 优雅降级全绿。
- **Stage 3（2027-02-26 ~ 03-21，春季学期前 4 周）**：
  - 完成 5-Tab 工作台前后端闭环开发与前后端单测（5 天）；跑完 100 题 `G0–G3` 端到端生成评测与 30 题人工双盲 κ 复核（3–4 天）；按时提交《中期报告》。
  - *验收门禁*：浏览器现场从 Tab 1（上传大纲）→ Tab 2（LLM 抽取与人工审核）→ Tab 3（导出 OWL + 同步 Neo4j）→ Tab 4（分层子图）→ Tab 5（G0/G1/G3 同题问答对比）全链路零报错走通；前后端测试与 `vue-tsc` 全绿。
- **Stage 4（2027-03-22 ~ 05-03 后，论文三稿与答辩期）**：
  - 04-11 前完成新框架论文初稿 → 04-18 二稿 → 04-25 正稿及档案袋全套 9 项材料归档 → 05-03 后答辩。
  - *验收门禁*：终稿查重率 ≤ 20%、全文疑似 AIGC 生成率 ≤ 20%，档案袋 9 项材料及每周《教师指导记录表》齐全无缺漏。

---

## 7. 待确认清单与风险降级预案

| # | 事项 | 说明 | 推荐决策 / 降级预案 |
|---|---|---|---|
| 1 | **外文翻译选篇与字数要求**【待确认】 | 任务书进度第 1 条明确要求 12-06 前完成外文翻译 | 本周请示导师：首选译 **[8] IEEE ICSC 2026 全文**；若要求长文则改译 **[10] ISWC 2023** |
| 2 | **学校表头名称一致性**【待确认】 | 返回版任务书抬头为“重庆三峡科技大学”，旧撰写规范为“重庆三峡学院” | 对齐教务系统最新官方模板，确保任务书、开题报告、论文封面三处校名与题目一字不差 |
| 3 | **付费墙文献 [8][10] 原文获取** | [7][9] 为 arXiv 可直下；[8] IEEE、[10] Springer 需数据库权限 | 经校园网机构库或文献传递获取原版 PDF；未核实原文页码前绝不在正文写具体数字 |
| 4 | **教材数字化质量风险** | 整本教材含复杂双栏、公式与跨页图 | 仅精选与 9 章课件对应的核心理论小节清洗入 `v2`，保障 100% 真实页码可回查 |
| 5 | **Neo4j 环境便携性风险** | 评阅或答辩电脑可能不便临时拉起 Docker | 论文固化 Neo4j 原生存储与 Cypher 实测截图 + 导出标准 `.owl/.ttl/.cypher` 产物 + 后端无 Neo4j 自动回退 PG |
| 6 | **LLM 复判与生成评测调用成本** | 构建复判约 400 次 + 生成评测（100 题 × 4 组 + Judge）约 600 次 | 统一采用主配置高性价比模型，本地实现 JSONL 哈希缓存断点续跑，先跑 30 题校准无误再全量执行 |

---

## 8. 出处与核查边界（事实留痕）

- **【实读】官方材料**：
  - `graduation-design/毕业论文所需材料20261012/王玮琦 基于本体与大模型的课程智能问答系统设计与实现 .doc`（核实题目、三大研究内容、六阶段进度计划、10 篇参考文献）；
  - `graduation-design/毕业论文所需材料20261012/毕业设计工作进度安排20261012.doc`（核实各周节点、每周指导记录要求、优秀论文查重 ≤ 20% 与 AIGC ≤ 20% 红线）；
  - `graduation-design/毕业论文所需材料20261012/0.重庆三峡学院本科毕业论文撰写规范.doc` 与 `1档案袋目录.doc`（核实排版要求与档案袋 9 项清单）。
- **【实测】数据库与语料库（2026-11-24 核实）**：
  - `study_copilot` 库：`exp_netqa_documents` = 20、`exp_netqa_units` = 1,767、`exp_netqa_chunks` = 2,820、`exp_netqa_concepts` = 523、`exp_netqa_relations` = 582（225 `active` / 357 `pending`）、`exp_netqa_chunk_concepts` = 11,550；
  - 本地语料目录：`netqa_corpus/01-教材/` 下仅存 `计算机网络导论_Dordal_开放教材.pdf`，中文教材 PDF 与教学大纲尚未入库。
- **【实测】源码与运行环境（2026-11-24 核实）**：
  - Python 环境（`/Users/wweiqi/miniconda3/envs/study-c/bin/python`）：`networkx` 已安装；`rdflib`、`owlrl`、`neo4j`、`py2neo`、`sparqlwrapper`、`jieba` 在该 conda 环境中均未安装（注：`backend/pyproject.toml:37` 已声明 `jieba>=0.42.1`，并配置 `--cov-fail-under=65` 与 `mypy app` 门禁）；
  - `backend/alembic/versions/`：核实当前迁移链唯一 Head 为 `0f1e2d3c4b5a`（`0f1e2d3c4b5a_course_ontology.py`）；`c5d6e7f8a9b0_exp_netqa_ontology.py:54` 初始建表中 `signal` 列宽为 `VARCHAR(32)`；
  - `backend/app/core/task_worker.py:160`：核实主产品已注册 `course_ontology_build`，实验通道须用 `exp_netqa_*` 前缀隔离；
  - `docker-compose.yml:23`：核实容器 `study-copilot-db` 宿主映射端口为 `127.0.0.1:5433:5432`（库 `study_copilot`、用户 `study_user`）；
  - `backend/app/experimental/netqa/retrieval.py`：核实 `:38-41` `get_cached_concept_index()` 为静态文件 `@lru_cache`，且 `:109-172` SQL 仅过滤 `source_type`（未过滤 `corpus_version`，以 `NULL` 表示全部来源）；
  - `backend/scripts/netqa_eval.py:37,64-167`：确认相对路径硬编码 `"../graduation-design/..."`，且 M0–M5 仅评测 `search()` 检索层指标（固定 `source_type="slides"`），未执行 LLM 回答生成；
  - `backend/app/experimental/netqa/models.py`：确认 `corpus_version`（`:48`）、题库 `answer/analysis`（`:72-73`）、关系 `status`（`:148`）字段已存在；
  - `backend/app/experimental/netqa/router.py`：确认现有 6 个端点（`:121/148/163/235/243/348`）及 `ABLATION_MODES`（`:52-59`）；
  - `frontend/src/views/NetQAView.vue:80-84`：确认现有检索源单选框仅含 `slides / exam / 全部`。
- **【实测】新增文献题录外部核验（2026-11-24）**：[7] arXiv:2512.01289、[8] DOI `10.1109/icsc67292.2026.00044`、[9] arXiv:2510.20345、[10] DOI `10.1007/978-3-031-47243-5_14` 均已核真。

### 8.1 开工前准备期执行记录（2026-11-25，v2.1 新增）

以下为 Stage 1 动代码前的准备工作实况，替代 v2.0 末尾已过时的「未执行边界」表述：

- **【已完成】Git 工作区收口与基线打标**：主仓库原有 27 个未提交文件（含 `models.py` 缺 `ExpNetqaConcept`/`ExpNetqaRelation`/`ExpNetqaChunkConcept` 三个 ORM 模型——该缺失令 `test_course_ontology_parity.py` 收集期 ImportError、全量 pytest 中断）。已分两次提交收口，并打只读标签 **`netqa-v1-baseline`**（annotated tag，指向收口后 HEAD）。`.gitignore` 新增排除项：毕业个人材料（任务书/开题/论文初稿，含姓名校名）与二进制截图，仅保留 markdown 文档与架构 SVG 入库。
- **【已完成】v1 基线冷备份**：`exp_netqa_v1_backup.dump`（10.9 MB，6 表 / 45 TOC 条目，`pg_restore -l` 验证可读）+ `v1_artifacts.sha256`（8 个产物，`shasum -c` 全 OK）。实测计数与本文声明完全一致：20 文档 / 1,767 units / 2,820 chunks / 523 概念 / 582 关系（225 active + 357 pending）/ 11,550 标注。
  > **注**：v2.0 给出的备份命令用 `-p 5433 -U study_user`（Docker 容器 `study-copilot-db` 映射端口）。本机实际未起该容器，PostgreSQL 16.14 跑在宿主 **5432**、库 `study_copilot`、角色 `wweiqi`；已按实际端口执行。后续在别的机器上执行时需按该机的 `.env` 调整 `-h/-p/-U`。
- **【已完成】质量门禁基线**：`alembic heads` 单头 `0f1e2d3c4b5a`；`ruff check app/ tests/` 全过；`mypy app` 0 错误（124 文件）；`pytest tests/`（CI 等效 env）979 passed / 6 failed / cov 74.94%；`npx vue-tsc --noEmit` 0 错误。6 个失败均为 SQLite 缺 PG 特性所致，连真实 PG 库时同批 15 passed。
- **【已完成】Stage 2 前置基建**：新增 `docker-compose.neo4j.yml`（独立编排 `neo4j:5-community`，仅绑 `127.0.0.1:7474/7687`，命名卷持久化，不启动即降级）；`pyproject.toml` 新增 `rdflib>=7.0.0` / `owlrl>=6.0.2` / `neo4j>=5.14.0` 并同步 `uv.lock`（251 包）与 mypy 豁免（`owlrl` 无类型桩、`Vision`/`Foundation` 为 pyobjc 平台桥）；`backend/.env.example` 补 `NEO4J_URI` / `NEO4J_USER` / `NEO4J_PASSWORD`（留空即降级）。
- **【已完成】环境实机验证**：Docker Desktop 29.8.1；7474/7687 端口无占用；`docker pull neo4j:5-community`（954 MB）成功，起容器后 `verify_connectivity` / `MERGE` / Cypher `MATCH` 全通过（验证容器已清理，端口已释放）。`rdflib 7.6.0` / `owlrl 7.6.2` / `neo4j 6.4.1` 装入 `study-c` 环境无依赖冲突。
- **【未执行】文献与材料**：[7]–[10] 全文 PDF 未下载，外文翻译与开题报告未启动（Stage 0，待用户与指导教师确认选篇、字数要求与校名抬头）。
- **【待用户确认】主力模型冻结**：数据库最新 LLM 配置为 stepfun `step-3.7-flash`（`base_url=https://api.stepfun.com/step_plan/v1`）。因会话安全策略禁止读取 `.env`，**API 余额、RPM/TPM 与连通性未验证**，需用户在本机自行确认后方可锁定为实验周期唯一底座模型。

### 8.2 Stage 1 已落地部分（2026-11-25）

对应 §3.2 阶段一/阶段二与 §3.1 版本隔离契约，均为**纯代码层**落地（未动库数据、未调用真实 LLM）：

- **【已完成】Alembic 迁移 `b1c2d3e4f5a6`**（挂 `0f1e2d3c4b5a`，单头验证通过）：
  - `exp_netqa_concepts.status VARCHAR(16) DEFAULT 'active'` + 索引 `ix_exp_netqa_concepts_status`；
  - `exp_netqa_relations` 增 `llm_verdict` / `llm_reason` / `evidence_quote` / `reviewed_by` / `reviewed_at`（全部可空，不影响既有 582 条关系）。
  - **未**执行 `signal` 列宽补丁（v2.1 已论证其多余）。
- **【已完成】动态概念索引刷新契约**（`concept_index.py`）：
  - 双来源缓存：`file`（静态 `seed_concepts.json`，v1 基准确定性复现）与 `db`（库内 `status='active'` 概念）；
  - `invalidate_concept_index()` 供审核状态变更后主动失效；DB 读失败或库内无 active 概念时**自动回退 file 索引**，不让概念索引成为检索路径单点故障；
  - `retrieval.py:38-41` 原来的 `@lru_cache` 死读已移除，`search()` 新增 `concept_index_source` 参数。
- **【已完成】语料版本隔离契约**（`retrieval.py` + `router.py`）：
  - `V1_CORPUS_VERSIONS = ("netqa_v3", "netqa_exam_v1")` 常量 + `normalize_corpus_versions()`（接受 CSV / 列表 / None，`""`/`"all"` 一律归一为 None 不限版本）；
  - SQL 统一用 `AND d.corpus_version = ANY(:corpus_versions)`（不用 `IN (...)`，asyncpg 下稳定）；
  - 已覆盖 `search()` 全部 8 处 SQL（dense / hybrid / fallback / 两个邻居扩展 / scaffold / graph / contrast）；
  - `SearchRequest` / `AskRequest` 新增 `corpus_version` 与 `concept_index_source` 字段，默认值保持旧行为（回归安全）。
- **【已完成】`llm_extractor.py`**（T-Box 约束下 LLM 增量抽取）：5 类实体 + 5 类关系的硬白名单；JSON 解析容错（剥 code fence、非 JSON 返回空而非抛错）；概念名长度闸（2–24）；关系端点同样过长度闸；`align_concepts_to_existing()` 做实体对齐（命中存量不重复建，只补别名）；`temperature=0.0` 保证构建阶段可复现。
- **【已完成】`llm_judge.py`**（原文证据句锚定复判 + 幻觉硬护栏）：
  - `quote_is_grounded()` 用**归一化空白后的连续子串**校验（不用余弦相似度——软匹配会把「语义相近但原文没有」的句子判成有据，而那正是最难发现的幻觉形式）；
  - `quote_mismatch` → 强制 `uncertain` + `confidence=0` + 维持 `pending`，**即使模型自己说 confirm 也不放行**；
  - 单条 30s 超时熔断、不可解析响应降级、永不抛异常（复判是质检关不是必经关，失败应保守不放行）；
  - `verdict_to_relation_fields()` 映射到 relations 字段：仅 confirm 且通过锚定校验才推 `active`；reject 也保留痕迹不删除（防误杀）。
- **【已完成】单测**：`tests/test_netqa_stage1.py`（15 例，版本归一化 + 索引契约 + ORM 字段）+ `tests/test_netqa_llm_pipeline.py`（21 例，T-Box 硬约束 + 幻觉护栏），合计 **36 passed**，全部 Mock LLM 零真实调用。
- **【进行中】v2 五源语料入库**：需先取得教学大纲 / 教材核心章 / 在线资源原始素材（见 §5.2 素材采集项），且 `netqa_ingest.py` 当前**只支持 PPTX**（`build_units` 硬编码 `source_type="slides"` 且只 glob `*.pptx`），要入库 DOCX/PDF/TXT 源需先扩展该脚本的多源分支。
- **【未执行】构建期内在评测**（B-Rule / B-LLM / B-Hybrid 三方对比 + Cohen's κ）：依赖 v2 语料与主力模型冻结。

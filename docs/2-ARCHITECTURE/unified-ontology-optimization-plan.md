# 三类本体融合与主链路闭环优化方案

| 属性 | 内容 |
|---|---|
| **状态** | **Approved v1.1（拍板锁定，可执行版）** |
| **进度跟踪** | [unified-ontology-progress-tracker.md](unified-ontology-progress-tracker.md)（活文档：每步回填实测证据与预期对照，供逐阶段审阅） |
| **日期** | 2026-12-08 |
| **执行范围（已拍板）** | **核心必做：Wave 1（Phase 0 → Phase 1 → Phase 2）**；**推荐衔接：Wave 2（Phase 3）**；**远期可选：Wave 3（Phase 4）** |
| **代码基线** | `master @ 6bcc252`（Alembic 唯一 Head：`c2d3e4f5a6b7`） |
| **上游依据** | `三类本体技术架构与项目现状对比.md`（2026-12-08）；[course-knowledge-graph-plan.md](course-knowledge-graph-plan.md)（v1.1 已实施）；[ontology-integration-plan.md](ontology-integration-plan.md)（v2.1）；`graduation-design/16-PROGRESS-TRACKER.md` |
| **范围** | 后端 `backend/app/ontology/`（新公共内核）、`backend/app/pipeline/`、`backend/app/services/`、`backend/app/experimental/netqa/`、`backend/app/api/`；前端 `ChatView.vue` / `CourseKgView.vue` 轻量透传；Alembic 单头增量迁移 |
| **铁律** | **不改动论文冻结评测产物**（`netqa_eval_v1/results.json`、`deterministic_baseline.json`、`exp_netqa_v1_backup.dump`）；**不引入外部 OWL DL 推理器、Apache Calcite 或 Temporal** |

> **证据分级约定**：**【实测】** = 2026-12-08 在当前仓库源码、本地 PostgreSQL 或归档产物中直接验证；**【规划】** = 本方案设计项；**【待采】** = 须在 Phase 0 于目标环境实测补齐的基线数（严禁编造）。

---

## 0. 准入门禁：方案必答五问（对应对比文档 §9.3）

对比文档 §9.3 规定，任何触及检索与图谱主链路的方案必须先答齐五问，否则不入排期。下表为本方案的正式应答：

| 必答问题 | 本方案应答 |
|---|---|
| **Q1. 本轮主目标与不劣化门槛** | **本轮主目标**：**「主产品 RAG 本体闭环 + 统一核心元模型渐进收敛」双阶段递进**（Phase 0–2 优先打通主链路支架检索与增量失效拿可证收益，同步立住最小 `OntologyMetamodel` 协议层避免再造第五套私有解析；Phase 3–4 收敛指标语义层、对象级权限与薄 IR）。<br>**其余两项不劣化门槛**：<br>① *产品可用性门槛*：开启支架检索后 P95 端到端检索额外耗时 **≤ +120ms**（或单次本体取数 ≤ 80ms），问答 5xx 错误率 **+0%**，图谱建图仍满足单事务换图且耗时远低于看门狗 `1800s`；<br>② *实验/答辩复现门槛*：`exp_netqa_*` 既有 959 active 概念 / 1,001 active 关系 / CQ 20/20 / C1–C3 0 违例 **零漂移**，v1/v2 确定性评测指标 diff = **0**。 |
| **Q2. 基线数字与采样口径** | 2026-12-08 本地 PostgreSQL 实测快照与归档评测见 **§1.1 四组现状快照**（含采样 SQL、产物路径与语料版本）。其中**主产品 `POST /api/evaluation/run` 对照基线**当前为【待采】（因真库 `ontology_*` 四表为 `0` 行且未固化标准课评测集），作为 **Phase 0 第 1 步**在动任何检索代码前强制采集落盘。 |
| **Q3. 改动落点与验收指标** | 全部改动精确到文件、数据表、迁移头与 Feature Flag，见 **§4 改动清单总表**。核心验收指标：① 主路径 `qa_logs` 写入率 100%；② `rag_scaffold_hit_rate`（先修支架命中率 > 0）；③ 同问题集开/关本体 A/B 下 `hit@k / Recall@k / MRR` 满足不劣化且先修命中子集 `scaffold_gain_hit@k ≥ 0`；④ 单边变更增量失效耗时 < 500ms 且 C1–C3 = 0；⑤ A1 权限在 3 个入口行为一致。 |
| **Q4. 回滚开关与恢复验证** | 四级独立环境变量开关（全部**默认 `False`**）：`ONTOLOGY_RAG_ENABLED`（主检索接线）、`ONTOLOGY_INFERRED_STORAGE_ENABLED`（推理边物化）、`ONTOLOGY_UNIFIED_READ_ENABLED`（元模型双读切换）、`ONTOLOGY_OBJECT_POLICY_ENABLED`（对象级权限下沉）。**回滚动作**：仅将对应开关改回 `false` 并重启服务，**不回滚数据表、不删已落库日志**。**恢复验证**：检查 `/api/metrics` 开关态 + 跑回归契约测试确认 `sources` / SSE 序列 / 响应延迟回到 Phase 0 基线。 |
| **Q5. 质量门禁与红线清单** | 必跑门禁：`alembic heads`（单头）、`ruff check app tests scripts`（0 告警）、`mypy app`（0 错）、`pytest`（覆盖率 ≥ 65% + 新增 8 组专项用例全绿）、前端 `vitest run` + `vue-tsc --noEmit` + `vite build`。**五条硬红线**见 **§6.3**，任一突破禁止合并。 |

### 已锁定拍板决策（2026-12-08）

对照对比文档 §8 的三种目标函数与当前项目节点（毕设论文候选已出、开题 v3 已修、实验数据已冻结、转向系统闭环与工程化深化），本方案锁定以下三项执行决策：

1. **拍板 1 · 实施节奏锁定为「方案 A」**：**薄元模型协议 + 主检索闭环与增量失效先行（Wave 1：Phase 0–2），指标语义层与权限下沉衔接（Wave 2：Phase 3），薄 IR 与跨引擎防环延后（Wave 3：Phase 4）**。
   - 不选方案 B（前期大动 Schema 双写周期长、短期无可见问答收益）；
   - 不选方案 C（直接在 `chat_service` 硬编码读表会制造第 5 套私有解析，且缺失推理边失效机制将立即触发高危陈旧图谱风险）。
2. **拍板 2 · Phase 0 基线与 A/B 语料锁定为「双组对照（公共课主测 + 标准课验真）」**：
   - **主对照实验组（`Group-Pub`）**：使用现成公共课《计算机网络（第8版）》（`course_space_id=64dbadcb-f45a-41f7-9af5-2308bb1da3f7`，`ontology_engine='netqa_v2_ed8'`，959 active 概念 / 1,001 active 关系），复用 Net-Eval 分层问题集（40 题分层子集或 100 题全量），负责产出高信度 A/B 检索与先修增益数字；
   - **标准课验真组（`Group-Std`）**：新建/选定 1 门 `ontology_engine='standard'` 的标准课程，上传或关联计算机网络课件并执行 `POST /api/courses/{id}/ontology/build` 让产品四表 `ontology_*` 脱离 `0` 行状态，配 20 题对照集验证 `ProductCourseProfileReader`（`ontology_*` + `document_chunks`）建图 → 支架检索 → 增量失效全链路贯通。
3. **分波次执行边界（防范围蔓延）**：
   - **Wave 1（必做，约 6–8 天）**：`Phase 0 + Phase 1 + Phase 2` —— 完成可观测基线、统一元模型内核（含应用本体扩展位）、主链路 70/30 支架与辨析接线、推理边增量失效与双组 A/B 报告；
   - **Wave 2（推荐，约 2–3 天）**：`Phase 3` —— 在 Wave 1 A/B 验收通过后衔接，补齐最小指标语义层、A1 对象级权限试点与 Neo4j Outbox 补偿；
   - **Wave 3（远期可选，约 2–3 天）**：`Phase 4` —— 规则/引擎数继续扩张时再启，实现 8 节点薄 IR、T-Box 影响预检、跨引擎防环与 ReAct 只读本体工具。

| 目标函数选项 | 实施顺序 | 决策状态 | 结论依据 |
|---|---|---|---|
| **方案 A：薄元模型协议 + 检索闭环先行，指标/权限/IR 分波后置** | Wave 1（P0→P1→P2）→ Wave 2（P3）→ Wave 3（P4） | **✅ 已采纳** | 1–2 周拿到主链路真实收益与 A/B 数据；零风险不碰冻结实验表；防第 5 套私有解析 |
| **方案 B：架构可维护绝对优先** | 先表收敛 + 元模型 + IR，最后接检索 | ❌ 暂不采纳 | 前 3 周无可见业务收益，Schema 改动面过大 |
| **方案 C：仅做答辩 A/B 冲刺** | 直接在 `chat_service` 硬编码读 `ontology_relations` | ❌ 明确否决 | 违反对比文档 §5 风险约束（缺失效机制 + 破坏元模型统一性） |

---

## 1. 项目现状核查与 2026-12-08 实测快照

### 1.1 四组现状快照（对应对比文档 §9.1，2026-12-08 实测）

采样时间：**2026-12-08 16:58 (Asia/Shanghai)**；环境：本地 PostgreSQL 16（`study_copilot`，`zh` 分词器实测为 `zhparser`【实测】）；代码：`master @ 6bcc252`。

#### 第一组：图谱规模与质量

| 维度 | 产品侧 `ontology_*`（实测） | 实验侧 `exp_netqa_*`（实测） | 采集入口 / SQL 口径 |
|---|---:|---:|---|
| 构建记录 / 课程数 | `ontology_builds = 0`（标准课 2 门未建图；公共课 1 门绑定 `netqa_v2_ed8`） | `exp_netqa_documents = 28`（v1 20 篇 + v2 8 篇） | `psql` 查 `ontology_builds` / `course_spaces` / `exp_netqa_documents` |
| 概念规模 | `ontology_concepts = 0` | **2,318**（**959 active** / 1,359 非 active） | `psql` 查 `ontology_concepts` / `exp_netqa_concepts` |
| 关系规模 | `ontology_relations = 0` | **2,945**（**1,001 active** / 1,944 pending） | `psql` 查 `ontology_relations` / `exp_netqa_relations` |
| Active 关系细分 | 0 | `PrerequisiteOf` 219（强 148 / 弱 71）；`ContrastsWith` 149（强 126 / 弱 23）；`PartOf` 524（强 482 / 弱 42）；`ImplementedBy` 68；`SolvesProblem` 41 | `GROUP BY relation_type, strength, status` |
| 切片与标注 | `document_chunks(leaf_ready) = 1,317`；`ontology_chunk_concepts = 0` | `exp_netqa_chunks = 10,372`；`exp_netqa_chunk_concepts = 42,207` | `psql` 计数 |
| 约束与能力问题 | 无（未构建） | **C1–C3 违例 = 0**；**CQ = 20/20 PASS** | `export_report.json`（2026-12-05 实测归档） |
| 治理扩展与审计 | 无 | `exp_netqa_tbox_extensions = 1`（`Encapsulates`, approved）；`exp_netqa_action_logs = 8`（6 通过 / 2 拦截） | `psql` 查两表 |

#### 第二组：检索与生成基线

| 基线来源 | 语料版本 & 口径 | 关键指标（实测） | 产物路径 / 入口 |
|---|---|---|---|
| **实验侧 v1 确定性基线**（Net-Eval 100 题，exact） | `netqa_v3, netqa_exam_v1`（slides） | `M1 hybrid`：R@5 **0.5353** / R@10 **0.7843** / nDCG@10 **0.5560** / PCR 0.7111 / DP 0.4800（88.65ms）<br>`M3 contrast`：R@10 **0.7863** / DP **0.7200**<br>`M5 full`：R@5 0.4693 / R@10 0.7738 / nDCG@10 0.4772 / DP **0.7200**（108.42ms） | `graduation-design/netqa_corpus/_derived/phase_c/deterministic_baseline.md` |
| **实验侧 v2 五源基线**（Net-Eval 100 题，exact） | `netqa_v2_ed8`（7,552 片） | `M1 hybrid`：R@5 **0.2542** / R@10 **0.3748** / nDCG@10 **0.3427** / PCR 0.3028 / DP 0.1200（280.54ms）<br>`M5 full`：R@10 **0.3840** / PCR **0.3639** / DP **0.5600**（304.45ms） | `graduation-design/netqa_corpus/_derived/phase_c/v2_results.md` |
| **实验侧生成层 G3+**（100 题，step-5 low） | `netqa_v2_ed8` + grounded-judge | `G3+`：SC **0.975**（vs G0′ 0.810，+0.165）、HR **0.06**（vs G0′ 0.035）；原 Judge v2：KR 0.730 / SC 0.955 / CA 0.955 | `graduation-design/34-VERIFIED-STATUS-20261205.md` |
| **主产品检索基线**（`POST /api/evaluation/run`） | **【待采】**（Phase 0 补齐） | `hit@1 / hit@5 / recall@5 / mrr@5 / avg_latency_ms` + `embedding_model` + `fts_config=zh` | `POST /api/evaluation/run`（`backend/app/services/eval_service.py`） |

#### 第三组：在线表现（`exp_netqa_qa_logs`）

| 入口通道 | 日志总数 | `mode` | 平均耗时 | `matched_concept_ids` 非空 | `scaffold_concept_ids` 非空 | `has_contrast=true` | 说明 |
|---|---:|---|---:|---:|---:|---:|---|
| `/api/netqa/ask` | **105** | `full` | 1,705.8 ms | 105 (100%) | **0 (0%)** | **0 (0%)** | 全部为 2026-12-04 Phase 3 模拟种子数据（`phase3_sim.py`） |
| 主产品 `/api/chat/ask` | **0** | — | — | **未埋点** | **未埋点** | **未埋点** | **当前最大观测盲区** |

#### 第四组：运行健康与门禁

| 项 | 2026-12-08 实测状态 | 证据来源 |
|---|---|---|
| 后台任务（`async_tasks`） | `completed = 39`，`failed = 28`，`pending = 0`，`running = 0` | `psql` 查 `async_tasks` |
| 本地端口状态 | PostgreSQL `5432` OPEN、前端 `3000` OPEN；后端 `8000` / Neo4j `7474,7687` 未启动 | `nc -z 127.0.0.1` |
| FTS 分词器 | `pg_ts_config`：`zh -> zhparser`（已就绪，非早期 `simple` 降级态） | `psql` 查 `pg_ts_config JOIN pg_ts_parser` |
| 质量门禁基线（2026-12-06 归档） | 后端 `1218 passed / 1 skipped`（SQLite 4 例 PG 特性跳过）、`ruff 0`、`mypy 0`；前端 `519 passed`、`vue-tsc 0`、`vite build 0` | `graduation-design/16-PROGRESS-TRACKER.md`（45 号门禁报告） |

---

### 1.2 源码核查的 5 处关键实测校准（相对对比文档的精确落点修正）

在动手设计前逐文件核对源码，发现 5 处对比文档中较为概括或已发生漂移的细节，必须在本方案中精准校准：

1. **校准一（主产品检索真实接线点不在 `experimental/netqa/retrieval.py`）**：
   - 对比文档 §4/§6.2 写作“把 `OntologyRelation` 接进 `retrieval.py` 的 scaffold 档，缺的是一行取数接线”。
   - **源码实测**：`backend/app/experimental/netqa/retrieval.py` 是实验隔离通道，8 处 SQL 全部硬编码查 `exp_netqa_chunks/documents/relations/chunk_concepts`，且受 [course-knowledge-graph-plan.md](course-knowledge-graph-plan.md) §2.2「三条铁律」约束（实验链路绝不读产品表、不污染冻结评测产物）。
   - 而**主产品问答**现在默认开启洋葱管线 V2（`backend/app/config.py:79` `pipeline_v2_enabled: bool = True`），路径为：`api/chat.py` → `services/chat_service.py` → `pipeline/`（`LoadHistory` → `MemoryRecall` → `QueryUnderstand` → `AdaptiveRetrieve` → `CorrectiveGrade` → `BuildContext` → `Generate` → `AnswerReflect`）→ `core/rag_engine.py` → `core/pgvector_store.py`。
   - **设计结论**：不应把产品表硬塞进 `experimental/netqa/retrieval.py`，而应**抽离存储无关的纯逻辑支架引擎，并以 `OntologyEnrichPlugin` 形态接入 `backend/app/pipeline/`**（同步挂钩 `rag_engine` 与 `eval_service` 以支持 A/B 评测）。

2. **校准二（双 Profile 共存且公共课走 `netqa_v2_ed8` 桥接）**：
   - **真库实测**：产品四表 `ontology_*` 当前为 0 行；而公共课程《计算机网络（第8版）》(`course_spaces.ontology_engine = 'netqa_v2_ed8'`) 关联了 8 条 `exp_netqa://` 镜像文档（`documents.vectorstore_path LIKE 'exp_netqa:%'`），其真实切片与本体在 `exp_netqa_*` 中（959 active 概念 / 1,001 active 关系）。
   - **设计结论**：统一元模型读适配器必须同时提供 `ProductCourseProfileReader`（读 `ontology_*` + `document_chunks`）与 `NetqaReadOnlyProfileReader`（针对 `ontology_engine='netqa_v2_ed8'` 只读 `exp_netqa_*`，严禁写回），使公共课与用户自建标准课共用同一套主链路支架能力。

3. **校准三（C1–C3 存在双份重复实现，且 `CorrectiveGradePlugin` 绕过了关闭开关）**：
   - **源码实测**：C1–C3 在 `backend/app/experimental/netqa/reasoning.py:54-233` 与 `backend/app/experimental/netqa/actions.py:97-158` 各自写了一遍（甚至 C3 历史曾出现一次逻辑不一致并在 12-05 修复）；同时 `backend/app/config.py:26` 已明确将 `corrective_retrieval_enabled = False`（因 `pgvector_store.py:381` 批内归一化使 top-1 恒为 `1.0 >= 0.5`，`RetrievalGrader` 触发率 0%），但 `backend/app/pipeline/plugins/corrective_grade.py:35` 未检查该开关。
   - **设计结论**：Phase 0 顺手给 `CorrectiveGradePlugin` 补齐 `settings.corrective_retrieval_enabled` 门控；Phase 1 将 C1–C3 合并进 `backend/app/ontology/constraints.py` 单一声明源。

4. **校准四（前端主问答页未透传 `course_space_id`）**：
   - **源码实测**：`frontend/src/views/ChatView.vue` 有 `qa / ontology / discuss` 三模式，其中 `qa` 模式在用户选择课程芯片时仅将课程展开为 `document_ids`（`ChatView.vue:415`），`AskRequest`（`backend/app/api/chat.py:28`）甚至没有 `course_space_id` 字段。
   - **设计结论**：给 `AskRequest`、`PipelineState` 和 `ChatView.vue` 增加可选 `course_space_id`（并在未显式传入时支持根据 `valid_doc_ids` 反查唯一所属且已建图的 `course_space_id` 兜底）。

5. **校准五（两套“薄弱点”指标粒度冲突且存在 JSON 扇出风险）**：
   - **源码实测**：`backend/app/services/analysis_service.py:14` 按 `Quiz.document_id` 聚合错题；`backend/app/services/dual_role_service.py:282` 按 `Quiz.concept_ids`（JSON 列表展开，1 题挂 3 个概念会被重复计 3 次答题）与 `ExpNetqaQaLog` 硬编码 `0.6 * norm_err + 0.4 * norm_ask` 加权预警。两者互不感知，无 `grain` 声明。
   - **设计结论**：Phase 3 指标语义层明确区分 `document_grain` 与 `concept_grain`，并对 `concept_ids` 多值展开强制声明去重/分摊口径。

---

## 2. 目标架构：统一核心元模型 + 四类语义扩展

严格遵循对比文档收束的**六条融合原则**（统一元模型、统一对象身份、统一关系定义、统一规则管理、统一编译框架、统一服务接口；**不**统一物理存储、推理引擎或全部逻辑语义），设计目标架构如下：

```mermaid
flowchart TB
    subgraph Core["统一核心元模型内核 (backend/app/ontology/)"]
        MM["OntologyMetamodel\n(Type / Attribute / Relation / ImplementationSpec / Namespace)"]
        ID["IdentityResolver\n(EntityURN + Cross-Asset EntityLink)"]
        RULE["Rule & Constraint Catalog\n(C1-C3 / R1-R3 / 语义边界声明)"]
        IR["Thin IR Layer (Phase 4)\n(Predicate AST + DependencyGraph + EngineCycleGuard)"]
        POL["PolicyEngine\n(对象/动作级权限求值)"]
    end

    subgraph Profiles["四类本体 Profile 扩展"]
        P_K["知识本体 Profile\nOWL/SKOS + R1-R3 推理 + 增量失效"]
        P_D["数据本体 Profile\nMetricRegistry (口径/粒度/时效/SLA)"]
        P_B["业务本体 Profile\nAction A1-A6 + 审计 + Outbox 补偿"]
        P_A["应用本体 Profile (预留扩展位 §9.4)\nDomain=application + RelationImplementationSpec"]
    end

    subgraph Engines["专业化运行时引擎（各司其职，不强行合一）"]
        E_RAG["主产品洋葱管线 (pipeline/)\nOntologyEnrichPlugin (70/30 支架 + 辨析)"]
        E_NETQA["NetQA 实验通道 (只读兼容)\n冻结论文评测零漂移"]
        E_METRIC["指标执行器\nanalysis_service / dual_role_service"]
        E_ACT["动能层 Actions\nactions.py + tbox_service.py"]
        E_EXPORT["导出与图库\nowl_exporter.py + neo4j_store.py (Outbox)"]
    end

    subgraph Storage["异构持久化层（不统一存储）"]
        PG_P[("PostgreSQL\nontology_* / document_chunks / entity_links")]
        PG_E[("PostgreSQL\nexp_netqa_* (v1/v2 隔离)")]
        NEO[("Neo4j\n图谱推理与可视化")]
        OWL[("OWL/TTL 文件\nProtégé 归档")]
    end

    Core --> Profiles
    P_K --> E_RAG & E_NETQA & E_EXPORT
    P_D --> E_METRIC
    P_B --> E_ACT
    E_RAG --> PG_P & PG_E
    E_NETQA --> PG_E
    E_METRIC --> PG_P & PG_E
    E_ACT --> PG_P & PG_E
    E_EXPORT --> NEO & OWL
```

### 2.1 显式语义边界声明（解决对比文档 §2.2 & §5 第 1 项）

为消除“开放世界/概率式校验”与“封闭世界/确定性校验”并存不互通的问题，在 `backend/app/ontology/metamodel.py` 中对所有产生结论的组件强制标注 `SemanticRegime`：

| 语义域 (`SemanticRegime`) | 世界假设 | 代表模块 | 允许产出状态 | 进入计算主路径的闸门（硬约束） |
|---|---|---|---|---|
| `PROBABILISTIC_OPEN` | 开放世界 / 概率推断 | `llm_extractor`、`llm_judge`、`memory_service` 推断、`answer_reflector`、`retrieval_grader` | `pending` / `uncertain` / 建议分 | **严禁直接进入检索与 Prompt**：必须经 `evidence_quote` 连续子串硬校验 + 人工/教师审批（或用户确认）晋升为 `active`（复用本项目已验证的 **Pending Isolation 哲学**） |
| `DETERMINISTIC_OPEN` | 开放世界 / 逻辑蕴含 | `reasoning.py` R1–R3（`inferred` 边） | `inferred`（带 `derived_from_keys` 血缘） | 仅允许显式白名单规则（如 R1 确定性对称边）或人审确认后的推导边参与检索；源事实变更时按依赖图**自动撤销失效** |
| `DETERMINISTIC_CLOSED` | 封闭世界 / 公理与业务约束 | `constraints.py` C1–C3、Kahn 无环、`actions.py` 前置条件、`PolicyEngine` | `pass` / `reject`（拦截即抛 `ActionError` 并落审计） | 任何写回事实库（A1–A6）前必须 100% 通过；**反向约束生成侧**：在 `AnswerReflectPlugin` 中注入确定性本体事实摘要（例如已命中的 `ContrastsWith` 与 `PrerequisiteOf`），检测回答是否违背已确认先修顺序或混淆辨析对 |

---

## 3. 分期实施路线与详细工程设计（Phase 0 ~ Phase 4）

### Phase 0：基线固化与主链路观测先行（预计 0.5–1 天，零检索行为变更）

> **核心目标**：先把尺子立住、把盲区点亮，再动一行业务逻辑。

1. **固化主产品检索基线快照**：
   - 新增 CLI 脚本 `backend/scripts/snapshot_ontology_baseline.py`（纯只读 + 调用 `eval_service.run_retrieval_eval`）：
     - 自动采集对比文档 §9.1 的四组字段并输出 JSON + Markdown 快照到 `backend/evaluation/results/ontology-baseline-<YYYYMMDD>.json`；
     - 支持针对指定标准课程（先为 1 门含计算机网络课件的标准课程执行 `POST /api/courses/{id}/ontology/build` 验证建图产出）运行固定问题集（20–50 题，含先修型与辨析型问题）的 `POST /api/evaluation/run`，记录 `hit@1 / hit@5 / recall@5 / mrr@5 / avg_latency_ms`、语料哈希、`fts_config`、`embedding_model`。
2. **主产品问答路径观测埋点（解决对比文档 §9.2 核心缺口）**：
   - 复用 `exp_netqa_qa_logs`（经单头迁移新增可空列 `entry_channel VARCHAR(32) DEFAULT 'netqa_ask'`、`ontology_profile VARCHAR(32)`、`hit_chunk_count INTEGER DEFAULT 0`，保持 100% 向后兼容；避免新建重复日志表导致学情看板割裂）。
   - 在 `backend/app/services/chat_service.py`（`ask_question` 与 `ask_question_stream` 收尾处）异步非阻塞写入一行结构化日志（`entry_channel='product_chat'`），记录：`course_space_id`、`matched_concept_ids`、`scaffold_concept_ids`、`has_contrast`、`latency_ms`、`mode`。即使 `ONTOLOGY_RAG_ENABLED=False`，也会写入 `matched_concept_ids=[] / scaffold_concept_ids=[]` 与 `latency_ms`，形成开/关对照基线。
   - 在 `backend/app/core/metrics_counters.py` 增加运行期计数器（`ontology_enrich_calls`、`ontology_entity_link_hits`、`ontology_scaffold_hits`、`ontology_contrast_hits`、`ontology_enrich_errors`、`ontology_invalidation_runs`），自动通过 `GET /api/metrics` 的 `rag` 字段暴露。
3. **顺手止血 `CorrectiveGradePlugin` 配置漂移**：
   - 在 `backend/app/pipeline/plugins/corrective_grade.py` 开头检查 `settings.corrective_retrieval_enabled`：为 `False` 时跳过 `retrieval_grader.grade` 与纠错重试，直接发出 `window_close_event(WINDOW_RETRIEVE, ...)`，消除不必要的评分调用并对齐 `config.py:26` 的声明意图。

---

### Phase 1：最小统一核心元模型 + 第四类应用本体扩展位（预计 2–3 天）

> **核心目标**：建立 `backend/app/ontology/` 作为全仓库唯一的本体内核包，把元模型、身份、约束、Profile 读接口标准化，**暂不做破坏性表合并**。

#### 1.1 目录结构设计

```text
backend/app/ontology/
├── __init__.py
├── metamodel.py         # 核心元模型：EntityType / RelationSpec / ConstraintSpec / PolicySpec / Provenance / VersionStamp / Namespace
├── identity.py          # EntityURN 编解码 + IdentityResolver + Cross-Asset EntityLink 协议
├── constraints.py       # C1–C3 唯一声明源 + 纯函数校验器（reasoning.py 与 actions.py 统一改调这里）
├── profiles.py          # OntologyProfileReader 协议 + ProductCourseProfileReader + NetqaReadOnlyProfileReader
├── scaffold_engine.py   # Phase 2：存储无关的 70/30 先修支架与辨析矩阵编排器
├── invalidation.py      # Phase 2：R1–R3 依赖图与增量失效引擎
├── metrics_registry.py  # Phase 3：最小数据本体（指标语义注册表）
├── policy.py            # Phase 3：对象/动作级权限引擎
└── ir/                  # Phase 4：薄 IR（Predicate AST + Evaluator + DependencyGraph + EngineCycleGuard）
```

#### 1.2 核心元模型数据结构与第四类本体预留位（对应 §2.4 & §9.4）

在 `backend/app/ontology/metamodel.py` 中用不可变 dataclass / Pydantic 模型显式补齐对比文档 §2.4 指出的三项缺失（**映射、约束、策略**）与 §9.4 指出的两处**第四类“应用本体”扩展位**：

```python
class DomainKind(str, Enum):
    """§9.4 扩展位 ②：多域命名空间划分（课程域之外原生预留应用域）"""
    COURSE = "course"            # 产品课程本体 (ontology_*)
    NETQA_EXP = "netqa_exp"      # 实验通道计算机网络本体 (exp_netqa_*)
    APPLICATION = "application"  # 第四类：应用本体（课件生成 / 软件领域行为模型 / AI Coding）
    WORKSPACE = "workspace"      # 跨课程个人知识空间（笔记 / 会话 / 长期记忆）

@dataclass(frozen=True, slots=True)
class RelationImplementationSpec:
    """§9.4 扩展位 ①：关系的逻辑定义与物理实现方式解耦"""
    storage_kind: Literal["pg_table", "pg_json", "neo4j_rel", "owl_prop", "virtual_fn"]
    target_ref: str              # 例: "ontology_relations" / "quizzes.concept_ids" / "netqa:prerequisiteOf"
    owl_property: str | None = None
    cypher_rel_type: str | None = None
    read_only: bool = False

@dataclass(frozen=True, slots=True)
class Namespace:
    domain: DomainKind
    scope_id: str                # course_space_id / "netqa_v2_ed8" / app_module_id
    uri_base: str = "http://study-copilot.org/ontologies/"

@dataclass(frozen=True, slots=True)
class EntityURN:
    """统一对象身份：urn:study-copilot:<domain>:<scope>:<entity_type>:<local_id>"""
    domain: DomainKind
    scope_id: str
    entity_type: str             # Concept / Algorithm / Hardware / DataStructure / State / Chunk / Quiz / Note / Action
    local_id: str                # 如 NET_CON_TCP / NET_V2_a1b2c3d4e5 / chunk UUID

@dataclass(frozen=True, slots=True)
class Provenance:
    source_kind: Literal["seed", "rule_0llm", "llm_extracted", "inferred_r1", "inferred_r2", "inferred_r3", "human"]
    evidence_chunk_ids: tuple[str, ...] = ()
    evidence_quote: str | None = None
    derived_from_keys: tuple[str, ...] = ()   # 推导边依赖的上游边键，供增量失效使用
    reviewed_by: str | None = None
    reviewed_at: str | None = None

@dataclass(frozen=True, slots=True)
class ConstraintSpec:
    """显式化约束元模型（解决 C1–C3 此前仅散落代码的缺口）"""
    code: str                    # "C1" | "C2" | "C3" | 自定义 T-Box 约束
    version: str                 # 规则版本号，落入审计日志
    regime: Literal["deterministic_closed"] = "deterministic_closed"
    target_relation_types: tuple[str, ...] = ()
    description: str = ""
```

#### 1.3 统一约束收敛（消除 `reasoning.py` 与 `actions.py` 双份实现）

- 将 `C1（SolvesProblem range == STATE）`、`C2（强 PrerequisiteOf 反对称 + Kahn 无环）`、`C3（strong PrerequisiteOf 与 ContrastsWith 互斥）` 抽成 `backend/app/ontology/constraints.py` 的唯一纯函数实现 + 增量单边校验入口（`validate_edge_addition(existing_relations, candidate_edge, concept_types)`）。
- `experimental/netqa/reasoning.py` 与 `experimental/netqa/actions.py` 改为委托调用 `ontology.constraints`，并附带 `rule_version` 写入 `ExpNetqaActionLog.payload["constraint_versions"]`——从此审计日志不仅记“通没通过”，还记“按哪版约束校的”。

---

### Phase 2：主产品 RAG 检索闭环 + 推理边依赖图与增量失效（预计 3–4 天，最高 ROI）

> **核心约束（对比文档 §5）**：**检索接线与推理结果失效机制必须同批交付**，严禁先接检索再补失效。

#### 2.1 主产品 RAG 接入先修支架与辨析矩阵

1. **Profile 自动解析 (`OntologyProfileReader.resolve_for_chat`)**：
   - 给定 `(db, user, course_space_id, valid_doc_ids)`：
     - 若显式传入 `course_space_id`，校验归属或公共课只读权限（`user_id == course.user_id OR course.is_public_course`）；
     - 若未传 `course_space_id`，检查 `valid_doc_ids` 是否全部归属同一个已建图（或 `ontology_engine='netqa_v2_ed8'`）的 `CourseSpace`，是则自动绑定，否则返回 `None`（零侵入降级为原生检索）；
     - 根据 `course.ontology_engine` 路由：
       - `'standard'` → `ProductCourseProfileReader`（读 `ontology_concepts`、`ontology_relations(status='active')`、`ontology_chunk_concepts`、`document_chunks`）；
       - `'netqa_v2_ed8'` → `NetqaReadOnlyProfileReader`（只读 `exp_netqa_concepts(status='active')`、`exp_netqa_relations(status='active')`、`exp_netqa_chunk_concepts`、`exp_netqa_chunks`，严格禁止任何写操作）。
2. **存储无关的支架编排器 (`backend/app/ontology/scaffold_engine.py`)**：
   - 输入：`query`、主检索返回的 `target_chunks`（已按 RRF 排序）、`profile_reader`、`mode`（`scaffold | contrast | full`）、`max_context_tokens`、`scaffold_budget_ratio=0.3`、`max_hops=2`。
   - 步骤：
     1. **0-LLM 实体链接**：从 `profile_reader.get_concept_index()` 匹配 `query_concept_ids`；若为空，则从 top-2 `target_chunks` 反查 `chunk_concepts` 兜底；
     2. **先修 DAG 回溯（`scaffold | full`）**：沿 `status='active'` 的 `PrerequisiteOf` 逆向追溯 ≤2 跳（强先修优先，强边不足时按 `include_weak_scaffold` 开关兜底弱先修），同时可按配置读入已验证的 R2/R1 推导边；
     3. **辨析对检索（`contrast | full`）**：查询命中概念的 `status='active'` `ContrastsWith` 边（最多 3 对），拉取配对概念最高权重切片（最多 4 片）；
     4. **70/30 预算分配与去重**：剔除已在 `target_chunks` 出现的 `chunk_id`，按 70% 核心命中 + 30% 先修支架切片配额截断，组装结构化分段标签（`【前置支架知识】` / `【核心机制详解】` / `【概念辨析对比矩阵】`），**同时保留每个切片的 `<source index="N">` 引用格式，不破坏前端引用浮窗与来源卡契约**。
3. **接入洋葱管线 (`backend/app/pipeline/`)**：
   - `EventType` 新增 `ONTOLOGY_ENRICH = "ontology_enrich"`；`PipelineState` 新增 `course_space_id: str | None = None`、`ontology_mode: str = "off"`、`ontology_meta: dict[str, Any] = field(default_factory=dict)`。
   - 新增 `backend/app/pipeline/plugins/ontology_enrich.py`（插入在 `ADAPTIVE_RETRIEVE` / `CORRECTIVE_GRADE` 之后、`BUILD_CONTEXT` 之前）：
     - 受 `settings.ontology_rag_enabled`（默认 `False`）门控；关闭或未绑定已建图课程时直接 `await next_fn()`，耗时 < 0.1ms；
     - 开启且命中图谱时，发出 `thinking` 事件（`step="ontology_scaffold"`，展示命中概念、先修链路与辨析对），将支架切片合并进 `state.retrieved_chunks`（带 `chunk_role="scaffold" | "contrast"` 标记）并写入 `state.ontology_meta`；
     - `BuildContextPlugin` 读取 `chunk_role` 按 70/30 预算拼装 `state.context_text`，并继续通过 `build_sources_list(state.retrieved_chunks)` 下发 `sources` SSE 事件（事件名、顺序、字段 100% 向后兼容）；
     - `AnswerReflectPlugin` 若发现 `state.ontology_meta` 含 `contrast_pairs` 或 `scaffold_concepts`，将其以确定性检查清单形式附入反思上下文（打通对比文档 §2.2 提到的“封闭边界约束反哺生成校验”）。
4. **评测台 A/B 接线 (`eval_service.py` & `api/evaluation.py`)**：
   - `EvalRunRequest` 新增可选字段 `course_space_id: str | None = None`、`ontology_mode: Literal["off", "scaffold", "contrast", "full"] = "off"`；
   - `eval_service.run_retrieval_eval` 在 `ontology_mode != "off"` 时复用同一 `scaffold_engine`，返回体增加 `scaffold_hit_rate`、`matched_concept_coverage`、每题 `scaffold_concepts` 及 `avg_latency_ms`——保证离线 A/B 与线上问答走**同一行取数与预算代码**。

#### 2.2 推理边物化、依赖图与增量失效（同批设计，解除高危风险）

为彻底解决对比文档 §5 指出的「推理结果失效（高危）」与「`doc_set_hash` 只能整图过期」问题：

1. **新增持久化推理边表 `ontology_inferred_relations`（单头 Alembic 迁移）**：
   - 核心列：`id`、`domain`、`scope_id`（`course_space_id` 或 `netqa_v2_ed8`）、`source_id`、`target_id`、`relation_type`（`ContrastsWith` / `ancestralPrerequisiteOf` / `mitigatesState`）、`rule_code`（`R1 | R2 | R3`）、`rule_version`、`status`（`inferred | active | stale`）、`confidence`、`depends_on_edge_keys`（JSONB 数组，存上游断言边键列表 `["PrerequisiteOf:A->B", "PrerequisiteOf:B->C"]`，配 GIN 索引）、`source_build_id`、`computed_at`、`invalidated_at`。
   - **关键不变量**：推理产物与原始断言边物理分表，绝不污染 `ontology_relations` / `exp_netqa_relations` 的原始抽取统计与论文金标口径。
2. **双级失效机制 (`backend/app/ontology/invalidation.py`)**：
   - **级别 1：事实变更 → 增量撤销与局部重算（毫秒级）**
     - 触发点：`A1 ReviewRelationAction`（关系状态变为 `active/rejected/pending`）、`A2 CurateConceptAction`（概念类型/状态变更）、`A3 T-Box 审批`。
     - 算法：
       1. 构造变更边键 `edge_key = f"{relation_type}:{source_id}->{target_id}"`（若为概念变更，则收集该概念全部关联边键）；
       2. 用 JSONB `@>` 索引一次性定位所有 `depends_on_edge_keys @> [edge_key]` 的下游推导边，标记 `stale` 或原子删除；
       3. 若变更为新激活 `active` 边，仅提取其 2-hop 邻域子图重跑 R1–R3（局部 BFS，不扫全图），写入新推导边及其新 `depends_on_edge_keys`；
       4. 刷新对应作用域的 `ConceptIndex` 缓存，并在 `ExpNetqaActionLog.payload` 记录 `{"invalidated_inferred": N, "recomputed_inferred": M, "elapsed_ms": T}`。
     - **性能护栏**：在 1,001 active 边规模下，2-hop 局部子图通常 < 50 条边，单次增量重算实测目标 **< 50ms**，单事务内完成，不触发 `task_worker` 整图重建，完全不威胁 `1800s` 看门狗阈值。
   - **级别 2：语料变更 → 整图单事务换图**
     - 文档增删或切片重嵌导致 `doc_set_hash` 改变时，页面提示 `stale`，用户触发重建走现有 `course_ontology_service._swap_graph` 单事务换图，换图末尾同事务重建 `ontology_inferred_relations`。

#### 2.3 双 Schema 渐进收敛与跨资产实体映射

1. **产品表状态机对齐（单头迁移，全部可空/带安全默认值）**：
   - `ontology_concepts` 补列：`status VARCHAR(16) NOT NULL DEFAULT 'active'`、`section_path VARCHAR(128)`；
   - `ontology_relations` 补列：`llm_verdict VARCHAR(16)`、`llm_reason TEXT`、`evidence_quote TEXT`、`reviewed_by VARCHAR(36)`、`reviewed_at TIMESTAMP`。
   - 补齐后，产品侧与实验侧表结构在逻辑上成为同一 `OntologyMetamodel` 的两个同构 Profile，双读兼容期通过 `ONTOLOGY_UNIFIED_READ_ENABLED`（默认 `False`）控制切换，回滚只关开关不动数据。
2. **跨资产实体级映射表 `ontology_entity_links`（解决对比文档 §2.4 映射缺失）**：
   - 列：`id`、`domain`、`scope_id`、`asset_type`（`quiz | note | message | wiki_page`）、`asset_id`、`concept_id`、`confidence`、`source_kind`（`0llm_match | teacher_tag | llm_inferred`）、`status`（`active | pending`）、`created_at`；唯一约束 `(scope_id, asset_type, asset_id, concept_id)`。
   - 优先落两个高价值联动：
     - **测验 (`quiz`)**：新建/分配测验时双写 `quizzes.concept_ids` 与 `ontology_entity_links(asset_type='quiz')`，为 Phase 3 指标层提供规范化关联键，告别 JSON 展开扫描；
     - **笔记 (`note`)**：保存笔记时可选跑 0-LLM `ConceptIndex.match` 自动打概念链接（`status='active'`，零 LLM 成本），支持从课程知识图谱节点直接反查关联笔记与错题。

---

### Phase 3：最小数据本体（指标语义层）+ 权限下沉试点 + Neo4j Outbox（预计 2–3 天）

> **核心目标**：补齐数据本体定义层与业务本体权限/写回一致性，**坚决不引入重型外部引擎**。

#### 3.1 最小指标语义层 (`backend/app/ontology/metrics_registry.py`)

参照对比文档 §6.3（“立最小指标语义层，先服务 `analysis_service` 与看板，不引入 Calcite”）：

- 定义强类型 `MetricSpec`：`code`、`display_name`、`version`、`grain`（显式声明聚合主键元组）、`entity_refs`（依赖的本体概念/资产类型）、`formula_desc`、`filters`（显式声明排除项，如 `is_parent IS NOT TRUE`、`deleted_at IS NULL`）、`fanout_policy`（针对多对多 Join 的防重复计算策略：`dedup_by_asset | proportional_weight | raw_occurrence`）、`freshness_sla_sec`、`policy_id`。
- 第一批统一注册 6 个核心指标并暴露元数据接口 `GET /api/metrics/catalog`：

| 指标 Code | 聚合粒度 (`grain`) | 防扇出策略 (`fanout_policy`) | 消费方 | 解决的现状痛点 |
|---|---|---|---|---|
| `student_doc_weakness` | `(user_id, document_id)` | `dedup_by_asset` | `analysis_service.analyze_wrong_questions` | 保留兼容口径，文档化阈值 `acc < 0.7` |
| `class_concept_weak_alert` | `(class_name, concept_id, window_days)` | `proportional_weight`（1 题挂 $k$ 概念按 $1/k$ 分摊或显式声明按概念覆盖计数，返回 `quiz_distinct_count`） | `dual_role_service.weak_alerts` | 消除 JSON 展开隐式重复计数，外部化 `0.6/0.4` 权重为版本化配置 |
| `course_ontology_coverage` | `(course_space_id, build_id)` | `dedup_by_asset`（`chunk_id`） | `course_ontology_service.graph_overview` | 与检索 `is_parent=False & ready` 口径同源声明 |
| `ontology_cq_pass_rate` | `(scope_id, build_id)` | `dedup_by_asset` | `course_ontology_service` / `netqa/service` | 产品侧与实验侧 CQ 口径统一 |
| `rag_scaffold_hit_rate` | `(entry_channel, course_space_id, window_days)` | `dedup_by_asset`（`qa_log.id`） | `GET /api/metrics` / 教师看板 | 对比文档 §9.2 必测核心观测指标 ① |
| `rag_scaffold_gain_hit_at_k` | `(eval_run_id, top_k)` | `dedup_by_asset`（`question_id`） | `eval_service.run_retrieval_eval` | 对比文档 §9.2 必测核心观测指标 ②（命中 vs 未命中 `hit@k` 差值） |

- 每个指标执行返回统一的 `MetricResult(code, version, grain, value, computed_at, data_as_of, freshness_ok, security_tags)`——业务 Action 若消费指标，可检查 `freshness_ok` 防止基于过期指标做决策（响应对比文档 §5“数据时效性”）。

#### 3.2 对象/动作级权限下沉（单点试点 → 逐步推广）

遵循对比文档 §8 建议（“先在一个端点试点，例如关系审核，验证同一对象在不同入口权限一致后再推广”）：

1. 新增 `backend/app/ontology/policy.py`：
   - 定义 `PolicyDecision(allowed: bool, policy_id: str, reason: str)` 与 `PolicyEngine.require(actor, action_type, resource)`。
   - **资源级规则**：
     - `ReviewRelationAction`（A1）：当目标属于 `netqa_exp` 域或 `is_public_course=True` 课程时，要求 `actor.role == "teacher"`；当目标属于用户私有标准课程（`is_public_course=False`）时，要求 `actor.id == course.user_id` 或 `actor.role == "teacher"`。
2. **试点接入**：
   - 将权限校验直接内嵌于 `review_relation_action()` 入口（受 `ONTOLOGY_OBJECT_POLICY_ENABLED` 开关控制，默认 `False`，开启后 API 层 `require_teacher` 作为外层防线、对象层作为权威防线；拒绝时同样落 `ExpNetqaActionLog(validation_passed=False, payload={"policy_id": ...})`）。
   - 新增产品侧课程关系审核端点 `PATCH /api/courses/{course_id}/ontology/relations/review`，与实验侧 `PATCH /api/netqa/relations/{id}/review` 共用同一 `review_relation_action` + `PolicyEngine`，通过集成测试验证：**同一对象经不同入口调用，权限判定 100% 一致**。
3. **结果携带权限标签**：
   - `MetricResult` 与检索返回的 `OntologyMeta` 携带 `visibility_scope`（`private_user:<uid> | class:<name> | public_course:<cid>`），防止后续缓存复用或跨用户 Agent 调用泄露隐私（呼应对比文档 §5“权限传递”）。

#### 3.3 Neo4j 跨系统写回 Outbox 补偿（解决对比文档 §5“跨系统写回”）

- 现状：`publish_ontology_action` 调用 `neo4j_store.sync_ontology` 失败仅返回 `ok=False, degraded=True`，PG 与 Neo4j 静默滞后。
- 优化：复用 `async_tasks` 新增任务类型 `ontology_neo4j_sync`（或轻量 `ontology_sync_state` 游标记录 `last_pg_revision` / `last_neo4j_synced_revision`）：
  - 当 `A1 / A2 / A4` 成功提交 PG 后，递增 `ontology_revision`；若 Neo4j 配置存在但即时同步返回 `ok=False`，自动入队幂等补偿任务（指数退避重试，上限 5 次）；
  - 未配置 `NEO4J_URI` 时保持零报错优雅降级（不破坏 CI 单测与无 Docker 演示环境）；
  - `/api/metrics` 新增 `ontology_neo4j_lag` 指标（`pg_revision - neo4j_synced_revision`）。

---

### Phase 4：薄 IR（表达式 AST + 依赖图）与跨引擎防环（预计 2–3 天）

> **核心目标**：以极低复杂度获得“一次声明、多引擎可读、变更可分析、执行不成环”的平台上限。**只做 AST + 依赖图 + 2 个薄解释器，不写重型多语言编译器**。

1. **表达式 AST (`backend/app/ontology/ir/ast.py`)**：
   - 仅支持 8 个最小不可变节点：`Eq`、`In`、`Gt/Lt`、`And`、`Or`、`Not`、`HasRelation`、`StatusIs`。
   - 落点一：**Action 前置条件**（如 A1 `And(StatusIs("pending"), Not(HasRelation("ContrastsWith", symmetric=True)))`），用纯 Python 解释器求值并输出可读失败路径；
   - 落点二：**检索过滤谓词**（如 `And(StatusIs("active"), Eq("is_parent", False), Eq("index_status", "ready"))`），用 SQLAlchemy 表达式翻译器编译为 SQL `WHERE` 子句，统一 `pgvector_store`、`course_ontology_service` 与 `scaffold_engine` 的过滤口径。
2. **统一依赖图与变更影响分析 (`backend/app/ontology/ir/impact.py`)**：
   - 显式建模节点类型：`TBoxClass`、`TBoxProperty`、`ConstraintRule`、`InferenceRule`、`MetricSpec`、`ActionType`、`RetrievalMode`。
   - 新增只读端点 `POST /api/teacher/tbox-extensions/impact-preview`：教师提议或修改 T-Box 扩展/属性前，返回受影响的 `active` 边数量、受影响的推理规则（R1–R3）、受影响的指标与 Action 清单——**改规则前即可见影响面，不再靠肉眼翻代码**。
3. **跨引擎循环依赖防环 (`EngineCycleGuard`)**：
   - **静态检查**：在注册 `Rule / Metric / Action / Trigger` 依赖边时复用 Kahn 拓扑检测，禁止形成 `Action -> OntologyMutation -> AutoRebuild -> Metric -> AutoAction` 闭环；
   - **运行时熔断**：所有由 Action 派生的异步任务（增量失效、Neo4j 补偿、缓存刷新）必须透传 `causation_id` 与 `cascade_depth`（硬上限 `MAX_CASCADE_DEPTH = 2`），超深直接阻断并写告警审计日志，彻底告别靠 `task_worker` 看门狗超时兜底。
4. **（可选增强）ReAct Agent 接入只读本体工具**：
   - 在 `backend/app/agent/tools/definitions.py` 新增第 7 个只读工具 `OntologyLookupTool`，通过 `OntologyProfileReader` 查询概念先修链与易混辨析对，保持全部 Agent 工具严格只读。

---

## 4. 改动清单总表（文件 / 表 / 开关 / 验收 / 回滚）

| 阶段 | 新增 / 修改文件 | 数据库表 / 迁移 | Feature Flag（默认关） | 核心验收指标 | 回滚方式与恢复验证 |
|---|---|---|---|---|---|
| **P0** | 新：`backend/scripts/snapshot_ontology_baseline.py`<br>改：`backend/app/services/chat_service.py`、`backend/app/experimental/netqa/qa_log.py`、`backend/app/core/metrics_counters.py`、`backend/app/pipeline/plugins/corrective_grade.py` | 迁移 M1（挂 `c2d3e4f5a6b7`）：`exp_netqa_qa_logs` 增可空列 `entry_channel`、`ontology_profile`、`hit_chunk_count` | 无破坏性改动；`CORRECTIVE_RETRIEVAL_ENABLED`（已有，默认 `False`） | ① 基线 JSON/MD 落盘；② 主路径问答 100% 落 `qa_logs`；③ `/api/metrics` 返回新计数器 | 迁移 `downgrade` 或保留可空列零影响；回归 `test_chat_service.py` + `test_metrics.py` |
| **P1** | 新：`backend/app/ontology/{__init__,metamodel,identity,constraints,profiles}.py`<br>改：`backend/app/experimental/netqa/{reasoning,actions}.py` | 无新表（纯代码内核与协议层） | 无（纯委托，行为逐位一致） | ① `reasoning.py` / `actions.py` C1–C3 零重复；② 元模型含 `RelationImplementationSpec` 与 `DomainKind.APPLICATION`；③ 既有单测 100% 通过 | 撤销委托回归原函数；跑 `test_netqa_owl_reasoning.py` + `test_dual_role_backend.py` |
| **P2** | 新：`backend/app/ontology/{scaffold_engine,invalidation}.py`、`backend/app/pipeline/plugins/ontology_enrich.py`<br>改：`backend/app/pipeline/{base,__init__,plugins/build_context,plugins/answer_reflect}.py`、`backend/app/api/{chat,evaluation}.py`、`backend/app/services/{chat_service,eval_service,course_ontology_service}.py`、`backend/app/experimental/netqa/actions.py`、`frontend/src/views/ChatView.vue` | 迁移 M2（单头）：<br>① 新表 `ontology_inferred_relations`（含 GIN 索引 `depends_on_edge_keys`）<br>② 新表 `ontology_entity_links`<br>③ `ontology_concepts/relations` 补齐状态机与审核可空列 | `ONTOLOGY_RAG_ENABLED=false`<br>`ONTOLOGY_INFERRED_STORAGE_ENABLED=false`<br>`ONTOLOGY_UNIFIED_READ_ENABLED=false` | ① `rag_scaffold_hit_rate > 0`；② A/B 下 `hit@k/MRR` 不劣化且先修子集 `scaffold_gain ≥ 0`；③ 单边变更增量失效 < 500ms 且无陈旧推导边；④ SSE/sources 契约零破坏 | 将 3 个开关设 `false` 重启，不回滚数据；验证 `/api/chat/ask` 跳过 `OntologyEnrichPlugin` 且延迟/输出与 P0 基线一致 |
| **P3** | 新：`backend/app/ontology/{metrics_registry,policy}.py`<br>改：`backend/app/services/{analysis_service,dual_role_service,course_ontology_service}.py`、`backend/app/api/{metrics,course_ontology,teacher}.py`、`backend/app/experimental/netqa/actions.py`、`backend/app/core/task_worker.py` | 迁移 M3（单头）：`ontology_sync_state` 游标表（PG vs Neo4j 版本差） | `ONTOLOGY_OBJECT_POLICY_ENABLED=false`<br>`ONTOLOGY_NEO4J_OUTBOX_ENABLED=false` | ① `GET /api/metrics/catalog` 输出 6 个规范指标；② A1 在产品/实验/教师三入口权限判定 100% 一致；③ Neo4j 断开时自动入队补偿、恢复后 `lag == 0` | 关开关恢复 API 层单点鉴权与即时同步；跑 `test_teacher_routes.py` + `test_netqa_neo4j_store.py` |
| **P4** | 新：`backend/app/ontology/ir/{__init__,ast,evaluator,impact}.py`<br>改：`backend/app/experimental/netqa/{actions,tbox_service}.py`、`backend/app/api/teacher.py`、`backend/app/core/task_worker.py`、（可选）`backend/app/agent/tools/definitions.py` | 无新表（规则 AST 复用 `exp_netqa_tbox_extensions.axioms` JSON 列） | `ONTOLOGY_IR_GUARD_ENABLED=false` | ① T-Box 变更前返回准确影响面清单；② 构造跨引擎环被 `EngineCycleGuard` 100% 拦截；③ `cascade_depth > 2` 自动熔断并落审计 | 关开关退回手写前置校验；跑全量回归门禁 |

> **Alembic 迁移纪律（吸取 `16-PROGRESS-TRACKER.md` 技术债 T4 与 `AGENTS.md` 教训）**：每次迁移严格接在前一 head 后，提交前必跑 `alembic heads` 断言仅返回 1 个 head；测试只断言“单 head 不变量”，不钉死具体 revision 字符串。

---

## 5. A/B 对照评测与观测闭环方案（对应 §8 & §9.2 & §9.5）

### 5.1 严格控制变量的 A/B 协议

所有 A/B 对比必须锁定以下条件，禁止把模型温度或分词器波动误算为检索收益：

- **同一语料快照（已锁定双组对照）**：
  - `Group-Pub`（主对照）：公共课《计算机网络（第8版）》（`64dbadcb-f45a-41f7-9af5-2308bb1da3f7`，`ontology_engine='netqa_v2_ed8'`，959 active 概念 / 1,001 active 关系）；
  - `Group-Std`（标准课验真）：1 门 `ontology_engine='standard'` 课程（导入计算机网络课件并执行 `POST /api/courses/{id}/ontology/build` 锁定 `doc_set_hash`）；
- **同一问题集**：`Group-Pub` 复用 Net-Eval 分层 40–100 题（A 概念事实 / B 先修机制机理 / C 易混概念辨析 / D 综合排障），`Group-Std` 配 20 题覆盖上述四类，每题附明确期望 `document_id` / `chunk_id` 与参考先修概念；
- **同一检索与生成配置**：同 `embedding_model`（`shibing624/text2vec-base-chinese`）、同 `fts_config=zh (zhparser)`、同 `top_k=5`、同 `rrf_k=60`、同 LLM 模型与 `temperature=0.0`；
- **重复可复现**：离线检索评测连跑 2 次确认差异为 0（或在 PG 上启用 `exact_search` 消除 HNSW 近似抖动）。

### 5.2 四组对照实验与核心指标公式

| 实验组 | 配置 | 目的 |
|---|---|---|
| `P-Base` | `ONTOLOGY_RAG_ENABLED=false`（`ontology_mode="off"`） | 主产品现有 Hybrid RRF 基线 |
| `P-Scaffold` | `ontology_mode="scaffold"`（70/30 预算，≤2 跳 active 先修） | 验证先修支架对机理题的增量 |
| `P-Contrast` | `ontology_mode="contrast"`（active `ContrastsWith` 辨析对） | 验证易混概念辨析准确度增量 |
| `P-Full` | `ontology_mode="full"`（Scaffold + Contrast + 反思约束） | 完整本体闭环收益与延迟代价 |

**两条核心证明指标（对比文档 §9.2）**：

1. **先修支架命中率**：
   $$\text{scaffold\_hit\_rate} = \frac{|\{q \in Q_{\text{prod}} \mid \text{len}(q.\text{scaffold\_concept\_ids}) > 0\}|}{|Q_{\text{prod}}|}$$
2. **先修增益（分层差值）**：
   $$\text{scaffold\_gain\_hit@}k = \text{Hit@}k(Q_{\text{scaffold\_hit}}) - \text{Hit@}k(Q_{\text{scaffold\_miss}})$$
   同时输出配对提升（同一题开启 `P-Full` 相对 `P-Base` 的 $\Delta \text{Hit@}k$、$\Delta \text{Recall@}k$、$\Delta \text{MRR@}k$ 与 P95 延迟增量 $\Delta \text{latency\_ms}$）。

### 5.3 验收门槛（先保不劣化，再看增益）

| 指标 | 门槛要求 | 说明 |
|---|---|---|
| 总体 `hit@5` / `MRR@5` | 不劣化（$\Delta \ge -0.01$） | 防止支架切片挤占核心命中槽位导致简单事实题掉分（吸取 NetQA M4/M5 的教训！） |
| 先修机理子集（B/D 类）`Recall@5` & 先修覆盖 | **正向提升**（$\Delta > 0$）且 `scaffold_hit_rate ≥ 30%` | 证明本体先修边在目标场景真正产生闭环收益 |
| 易混辨析子集（C 类）辨析命中 | 配对概念同框率显著提升 | 复用 M3 已被实证的高确定性杠杆（DP 0.48→0.72 / 0.12→0.56） |
| 检索附加延迟（P95） | **≤ +120 ms** | 保证主产品交互体验无感知劣化 |

> **关键防坑设计（吸取 v1/v2 消融 M4 的教训）**：在 `deterministic_baseline.md` 中，M4（scaffold）的 `Recall@5`（0.4693）略低于 M1（0.5353），根因是 30% 预算挤掉了原本排在 Top-5 的直接命中切片。因此在主产品 `OntologyEnrichPlugin` 中，**必须保证主检索的 Top-K 核心命中排序位次不变，先修支架切片以“附加支架段”拼接到 Context 预算余量（30%）中，而不顶掉 Top-3 最高相关核心切片**——既拿先修上下文收益，又守住 `hit@5 / MRR` 不劣化！

---

## 6. 质量门禁、新增测试用例与红线清单

### 6.1 必跑自动化门禁命令

```bash
# 1. Alembic 单头与可逆校验
cd backend && alembic heads

# 2. 静态检查与类型门禁（全仓 0 告警 / 0 错）
ruff check app tests scripts
mypy app

# 3. 后端单元测试与覆盖率门禁（≥ 65%）
pytest tests/ --cov=app --cov-report=term-missing

# 4. 前端测试、类型检查与生产构建
cd ../frontend && npx vitest run && npx vue-tsc --noEmit && npm run build
```

### 6.2 新增专项测试用例清单（8 组）

| 测试文件 | 覆盖阶段 | 必测场景与断言 |
|---|---|---|
| `backend/tests/test_ontology_metamodel.py` | P1 | `EntityURN` 编解码、多域 `Namespace`（含 `APPLICATION` 域）、`RelationImplementationSpec` 序列化、C1–C3 单一内核与旧 `reasoning/actions` 行为 100% 对拍 |
| `backend/tests/test_ontology_scaffold_engine.py` | P2 | ① 先修边 1 跳 / 2 跳命中与去重；② 空集 / 未建图课程 / 非网络课程安全透传；③ 70/30 Token 预算不顶掉 Top-3 核心切片；④ `pending/rejected` 概念与关系绝不进入支架（Pending Isolation） |
| `backend/tests/test_pipeline_ontology_contract.py` | P2 | **SSE 与来源契约测试**：开启与关闭 `ONTOLOGY_RAG_ENABLED` 时，事件序列（`session → thinking → sources → token/answer → done`）、来源 `<source index>` 编号、`filtered_sources` 与 `qa_logs` 写入字段全部合规 |
| `backend/tests/test_ontology_invalidation.py` | P2 | R1–R3 推导边落库与血缘 `depends_on_edge_keys` 正确性；审核驳回源边后下游推导边自动失效；新激活边仅局部重算 2-hop 邻域且耗时 < 500ms；不影响既有 `exp_netqa_relations` 行数 |
| `backend/tests/test_ontology_dual_read_parity.py` | P2 | `ProductCourseProfileReader` 与 `NetqaReadOnlyProfileReader` 输出同构结构；`ONTOLOGY_UNIFIED_READ_ENABLED` 开/关对拍一致；双写兼容期数据一致性 |
| `backend/tests/test_metrics_registry.py` | P3 | 6 个指标的 `grain`、`filters`、`fanout_policy`（1 题多概念不虚高重复计数）、`freshness_ok` 过期判定、`GET /api/metrics/catalog` 契约 |
| `backend/tests/test_ontology_policy_pilot.py` | P3 | A1 `ReviewRelationAction` 经实验路由、教师路由、产品课程路由三个入口调用时，学生越权均被对象层 `PolicyEngine` 拦截并落 `validation_passed=False` 审计；私有课所有者与教师放行一致 |
| `backend/tests/test_ontology_ir_and_cycles.py` | P4 | AST 表达式在 Python 与 SQLAlchemy 双后端求值等价；T-Box 变更影响分析准确计数；跨引擎执行环被 `EngineCycleGuard` 拦截；`cascade_depth > 2` 熔断生效 |

### 6.3 五条不可逾越的合并红线（任一破即禁合）

1. **红线 1（来源引用不丢）**：开启本体增强后，所有检索问答答案仍须带完整来源引用（`sources` 非空且 `<source index>` 编号连续无错位）。
2. **红线 2（SSE 协议与收尾不变）**：`/api/chat/ask` 流式接口事件类型集合、顺序与 `done` 终态收尾不可破坏，前端零兼容报错。
3. **红线 3（单事务换图不清空）**：`course_ontology_service._swap_graph` 仍须在单一事务内完成删旧+写新+更新推理边，构建失败或超时绝不清空既有图谱。
4. **红线 4（论文冻结数据零漂移）**：主产品任何读写操作绝不修改 `exp_netqa_documents/chunks/concepts/relations/chunk_concepts` 的既有冻结行与 `graduation-design/netqa_corpus/_derived/` 归档评测产物（以 SHA256 与 exact 评测零 diff 为证）。
5. **红线 5（Pending 严隔离）**：`pending` / `rejected` / 未经放行的 `inferred` 概念、关系与长期记忆条目，绝不可静默渗入在线检索路径或 LLM 提示词。

---

## 7. 十项架构风险闭环映射与交付物核对表

### 7.1 对照对比文档 §5 十个技术问题的处置映射

| # | 对比文档 §5 技术问题 | 原风险 | 本方案处置阶段与机制 | 落地后残余风险 |
|---|---|---|---|---|
| 1 | 开放世界与封闭世界 | 中 | P1/P2：`SemanticRegime` 显式分层声明 + Pending Isolation 晋升闸门 + 确定性本体事实反哺 `AnswerReflectPlugin` | 低（边界由代码类型强制） |
| 2 | 实体身份统一 | 中 | P1/P2：`EntityURN` 统一身份 + `ontology_entity_links` 覆盖 `chunk / quiz / note / message` | 低（单域外跨租户仍按 `scope_id` 隔离） |
| 3 | 数据分析粒度 | 中 | P3：`MetricRegistry` 强制声明 `grain` 与 `fanout_policy`（治好 `Quiz.concept_ids` 扇出风险） | 低 |
| 4 | **推理结果失效** | **高** | **P2 同批交付**：`ontology_inferred_relations` 血缘依赖图 + A1/A2/A3 毫秒级增量撤销与 2-hop 局部重算 | 低（已与检索接线同批闭环） |
| 5 | 数据时效性 | 低 | P3：`MetricResult` 携带 `data_as_of` 与 `freshness_ok`，供 Action 前置校验读取 | 极低 |
| 6 | 事务并发 | 低 | 保持单事务换图 + PG 部分唯一索引闸门；增量失效走单行/局部短事务 | 低 |
| 7 | 跨系统写回（PG ↔ Neo4j） | 中 | P3：`ontology_sync_state` 游标 + `ontology_neo4j_sync` Outbox 幂等补偿 + `/api/metrics` 暴露 lag | 低（保留无 Neo4j 优雅降级） |
| 8 | 权限传递 | 中 | P3：`PolicyEngine` 下沉至对象/Action 层（A1 试点→A2–A6）+ 结果携带 `visibility_scope` | 低 |
| 9 | 本体模型变更 | 中 | P4：`DependencyGraph` + `/api/teacher/tbox-extensions/impact-preview` 变更影响面预检 | 低 |
| 10 | 跨引擎循环依赖 | 中 | P4：`EngineCycleGuard` 静态防环 + `causation_id / cascade_depth <= 2` 运行时熔断 | 低 |

### 7.2 交付物验收清单（对应对比文档 §9.5 五件套）

- [x] **交付物 1（现状快照表）**：本文 **§1.1** 已完成 2026-12-08 四组字段实测采集（主产品 `POST /api/evaluation/run` 基线将在 Phase 0 脚本实测回填）。
- [x] **交付物 2（改动清单）**：本文 **§4** 已落到文件、表、迁移、Feature Flag、验收指标与回滚方式。
- [x] **交付物 3（观测埋点设计）**：本文 **§3 Phase 0 & §5.2** 已明确主产品检索路径写 `exp_netqa_qa_logs` 与 `metrics_counters` 字段口径。
- [x] **交付物 4（回归红线与新增用例）**：本文 **§6.2 & §6.3** 已明确 8 组新增专项单测/契约测试与 5 条合并红线。
- [x] **交付物 5（接通前后 A/B 结果）**：已以同问题集、同温度、同 `top_k` 在本地 PostgreSQL 实测生成 `backend/evaluation/results/ontology-ab-20261208.md`，并回链至实际进度台账与验收报告。

---

## 8. 执行手册（按波次顺序施工清单）

> 截至 2026-12-08：Wave 1 与 Wave 2 已全部完成并通过 Gate 2 / Gate 3；Wave 3 为远期可选，经评估延后。

本节供直接落地执行使用。**每完成一个 Phase 必须先过门禁再进入下一 Phase**，且每个开关默认 `False`，确保随时可安全停下或回滚。

### 施工前准备（5 分钟检查）

```bash
# 1. 切出独立开发分支，不直接在 master 裸改
git checkout -b feat/unified-ontology-wave1

# 2. 确认 PostgreSQL 5432 在线且 Alembic 单头
nc -z 127.0.0.1 5432 && echo "PG OK"
cd backend && conda run -n study-c alembic heads   # 期望仅输出 c2d3e4f5a6b7 (head)

# 3. 启动后端服务（供 Phase 0 采集接口基线）
# 另开终端运行：./start.sh 或 cd backend && conda run -n study-c python run.py
```

### Wave 1（核心必做：Phase 0 → Phase 1 → Phase 2）

- [x] **Step 0.1（迁移 M1）**：为 `exp_netqa_qa_logs` 增可空列 `entry_channel` / `ontology_profile` / `hit_chunk_count`，跑 `alembic upgrade head` 并验单头。
- [x] **Step 0.2（主路径埋点 + 止血）**：
  - `chat_service.py`（`ask_question` & `ask_question_stream`）非阻塞写 `qa_logs`（`entry_channel='product_chat'`）；
  - `metrics_counters.py` 增加本体计数器，验证 `GET /api/metrics` 返回；
  - `corrective_grade.py` 补 `if not settings.corrective_retrieval_enabled:` 门控。
- [x] **Step 0.3（双组基线快照落盘）**：
  - 选定/新建 1 门 `standard` 课程上传计网课件并触发 `POST /api/courses/{id}/ontology/build`，确认 `ontology_builds` 为 `succeeded`；
  - 编写并运行 `backend/scripts/snapshot_ontology_baseline.py`，对 `Group-Pub` 与 `Group-Std` 采集 `P-Base`（`ONTOLOGY_RAG_ENABLED=false`）基线，落盘 `backend/evaluation/results/ontology-baseline-<YYYYMMDD>.json`；
  - **Gate 0**：`ruff` 0 / `mypy` 0 / 既有 `pytest` 回归全绿，提交 `feat(ontology): phase 0 baseline snapshot and product qa telemetry`。
- [x] **Step 1.1（最小元模型内核）**：新建 `backend/app/ontology/{__init__,metamodel,identity,constraints,profiles}.py`，显式包含 `SemanticRegime`、`EntityURN`、`RelationImplementationSpec`、`DomainKind.APPLICATION` 与双 Profile 读接口（`ProductCourseProfileReader` + 只读 `NetqaReadOnlyProfileReader`）。
- [x] **Step 1.2（C1–C3 唯一真源收敛）**：将 `reasoning.py` 与 `actions.py` 中的 C1–C3 委托至 `app.ontology.constraints`，并在审计 payload 记录 `constraint_versions`。
- [x] **Step 1.3（Gate 1）**：补齐 `test_ontology_metamodel.py`，确认 `test_netqa_owl_reasoning.py` 与 `test_dual_role_backend.py` 零行为变化，提交 `feat(ontology): phase 1 unified metamodel core and constraint consolidation`。
- [x] **Step 2.1（迁移 M2）**：新增 `ontology_inferred_relations`（含 `depends_on_edge_keys` GIN 索引）、`ontology_entity_links`，并为 `ontology_concepts/relations` 补状态机与审核可空列；验单头。
- [x] **Step 2.2（支架引擎 + 增量失效同批实现）**：
  - 实现 `backend/app/ontology/scaffold_engine.py`（70/30 预算且**不顶掉 Top-3 核心命中**）与 `invalidation.py`（A1/A2/A3 事实级毫秒级增量撤销与 2-hop 局部重算）；
  - 在 `course_ontology_service._swap_graph` 同事务内刷新 `ontology_inferred_relations`；在 `actions.py`（A1/A2）提交后调用增量失效并写耗时到审计日志。
- [x] **Step 2.3（洋葱管线 + 评测台 + 前端透传）**：
  - 新增 `OntologyEnrichPlugin`（受 `ONTOLOGY_RAG_ENABLED` 默认 `False` 门控），接入 `pipeline/`、`BuildContextPlugin`、`AnswerReflectPlugin`、`api/chat.py`（`course_space_id` / `ontology_mode`）、`eval_service.py`（同套支架逻辑支持 A/B）与 `ChatView.vue`；
  - 同步在测验/笔记写路径接入 `ontology_entity_links`。
- [x] **Step 2.4（Gate 2 + 双组 A/B 闭环）**：
  - 补齐 4 组专项测试（`test_ontology_scaffold_engine.py`、`test_pipeline_ontology_contract.py`、`test_ontology_invalidation.py`、`test_ontology_dual_read_parity.py`）；
  - 运行 `Group-Pub` 与 `Group-Std` 四组 A/B（`P-Base / P-Scaffold / P-Contrast / P-Full`），生成 `backend/evaluation/results/ontology-ab-<YYYYMMDD>.md`，核验 **§5.3 验收门槛** 与 **§6.3 五条红线**；
  - 跑全量门禁（后端 `ruff/mypy/pytest ≥65%` + 前端 `vitest/vue-tsc/build`），验证关开关 `ONTOLOGY_RAG_ENABLED=false` 回滚恢复。

### Wave 2（推荐衔接：Phase 3，在 Wave 1 A/B 通过后执行）

- [x] **Step 3.1（最小指标语义层）**：实现 `backend/app/ontology/metrics_registry.py`（6 个核心指标 + `grain/fanout_policy/freshness_sla`），接入 `analysis_service.py` / `dual_role_service.py` / `course_ontology_service.py`，新增 `GET /api/metrics/catalog`。
- [x] **Step 3.2（A1 对象级权限试点）**：实现 `backend/app/ontology/policy.py`（`ONTOLOGY_OBJECT_POLICY_ENABLED` 默认 `False`），接入 `review_relation_action` 并开放 `PATCH /api/courses/{course_id}/ontology/relations/review`，验证三入口权限一致。
- [x] **Step 3.3（Neo4j Outbox 补偿）**：迁移 M3 建 `ontology_sync_state`，`task_worker.py` 增 `ontology_neo4j_sync` 补偿任务并在 `/api/metrics` 暴露 `ontology_neo4j_lag`。
- [x] **Step 3.4（Gate 3）**：补 `test_metrics_registry.py` + `test_ontology_policy_pilot.py`，跑全量门禁后提交。

### Wave 3（远期可选：Phase 4，按需启动）

- [ ] **Step 4.1**：实现 `backend/app/ontology/ir/{ast,evaluator,impact}.py` + `POST /api/teacher/tbox-extensions/impact-preview` + `EngineCycleGuard`（`cascade_depth <= 2`）。
- [ ] **Step 4.2（可选）**：给 ReAct Agent 增加第 7 只读工具 `OntologyLookupTool`。
- [ ] **Step 4.3（Gate 4）**：补 `test_ontology_ir_and_cycles.py`，跑全量门禁。

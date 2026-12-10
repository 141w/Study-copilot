# Study Copilot 项目验收报告

> 验收日期：2026-12-10  
> 验收版本：`master @ f31f05b`  
> 验收方式：核心源码通读 + 最新 CI 复核 + 既有实测/审查证据交叉核对  
> 验收结论：**核心功能通过验收，可作为毕业设计系统实现与论文实验基线；部分增强能力默认关闭，正式答辩演示或上线前需优先完成第 7.1 节 P1 整改。**

---

## 1. 验收范围与方法

### 1.1 验收范围

本次验收覆盖 Study Copilot 的核心业务闭环与工程底座，包括：

1. 文档上传、解析、自适应分块、切片治理与异步任务。
2. Agentic RAG：查询路由、自适应检索、混合召回、纠错评分、答案反思、来源引用与流式输出。
3. ReAct 深度研究 Agent 与 7 个只读工具。
4. 课程空间、笔记、测验、错题分析、学情看板、多角色研讨、AI 互动课堂与长期记忆。
5. 教师/学生双端权限、学生管理、班级学情分析与本体治理。
6. 统一本体：确定性规则建图、LLM 增量抽取、证据复判、T-Box/A-Box、C1–C3/R1–R3、先修支架与辨析检索。
7. 双 Profile、薄 IR、T-Box 影响预检、跨引擎防环、Neo4j Outbox 补偿。
8. 安全、可观测性、指标、用量、通知、Wiki、收藏等平台能力。

### 1.2 验收方法

- **源码核对**：通读 `backend/app/` 与 `frontend/src/` 核心链路，确认功能并非仅有文档描述。
- **CI 复核**：当前提交 `f31f05b` 的 [CI Run 48564108016](https://github.com/141w/Study-copilot/actions/runs/48564108016) 全绿。
- **实测证据**：引用[本体 Wave 1–3 验收报告](unified-ontology-acceptance-report-20261208.md)、[最终代码审查报告](unified-ontology-final-code-review-20261209.md)与 A/B 产物。
- **边界核对**：明确默认开关、尚未接线能力与单机限制，避免过度声明。

---

## 2. 系统概述

Study Copilot 是一个**本地优先、可自托管、中文优化**的 AI 学习助手，面向学生备考、教师备课与课程知识管理，形成“资料入库 → 结构化理解 → 检索问答 → 练习测评 → 学情反馈 → 本体演进”的闭环。

### 2.1 总体架构

```mermaid
flowchart TB
    FE[Vue 3 + TypeScript + Pinia] -->|REST + SSE| API[FastAPI API 层]
    API --> AUTH[JWT / 角色 / 对象权限]
    API --> PIPE[洋葱聊天管线 V2]
    API --> AGENT[ReAct 深度研究 Agent]
    API --> BIZ[课程 / 笔记 / 测验 / 分析 / 课堂]
    PIPE --> RAG[Agentic RAG]
    PIPE --> ONT[统一本体增强]
    AGENT --> TOOLS[7 个只读工具]
    RAG --> PG[(PostgreSQL + pgvector + FTS)]
    ONT --> PG
    TOOLS --> PG
    BIZ --> PG
    ONT -. revision + Outbox .-> NEO[(Neo4j 可选)]
    API --> TASK[持久化异步任务 Worker]
    TASK --> PG
```

### 2.2 技术栈

| 层次 | 技术 |
|---|---|
| 前端 | Vue 3、TypeScript、Vite、Pinia、Vue Router、Element Plus、TailwindCSS、GSAP |
| 后端 | Python 3.11+、FastAPI、SQLAlchemy 2.0 Async、Pydantic v2 |
| 数据 | PostgreSQL 16+、pgvector、中文全文检索、Alembic |
| 图与语义 | Neo4j 5 Community、OWL RDF/XML、Turtle、Cypher |
| AI | 多 Provider OpenAI 兼容 LLM、本地 sentence-transformers、可选 CrossEncoder |
| 工程 | pytest、Vitest、Ruff、mypy、vue-tsc、GitHub Actions、Docker Compose |
| 可观测 | X-Trace-ID、结构化日志、可选 Langfuse、指标与用量看板 |

---

## 3. 核心功能验收

### 3.1 文档摄取与切片治理

**已实现并验收：**

- PDF、DOCX、PPTX、TXT、Markdown 多格式解析；PDF 根据页数、扫描情况在 Docling 与 PyMuPDF 间选择。
- URL 导入、聊天附件上传、用户目录隔离与 UUID 路径防穿越。
- 文档画像驱动的自适应分块链：固定、语义、层级分块与五项校验降级。
- 标题链/章节名作为 `context_header` 参与 embedding，提升检索语义完整性。
- 切片编辑、回退、修订历史、解析区间、标签与批量自动标签。
- 文档软删除与恢复；重处理时清理旧切片，避免脏数据叠加。
- 文档解析、测验生成、课程建图等任务持久化 `pending`，worker 轮询认领、看门狗超时与重启恢复。

证据：[document_service.py:225–274](<../../backend/app/services/document_service.py#L225-L274>)、[chunking_pipeline.py:42–147](<../../backend/app/core/chunking_pipeline.py#L42-L147>)、[document.py:63–497](<../../backend/app/api/document.py#L63-L497>)、[main.py:86–126](<../../backend/app/main.py#L86-L126>)。

### 3.2 Agentic RAG 与混合检索

**已实现并验收：**

- 五类查询意图：RAG 问答、直接回答、总结、笔记生成、超出范围；支持规则快路径与 LLM 改写。
- 四策略自适应检索：简单题 top-1、标准题 top-5、多跳拆解、对比题分实体召回。
- 生产检索使用单条 SQL 完成 pgvector 向量召回、PostgreSQL 中文全文召回与 RRF 融合。
- 检索评分采用规则阈值快路径与 LLM 复核；配置开启后可进行一次纠错重试。
- 答案反思从事实依据、覆盖度、准确性等维度评估，并叠加引用覆盖率规则。
- 正文 `[来源N]` 与来源卡片联动，支持切片回查、过滤来源与引用高亮。
- 流式输出 `sources / thinking / reasoning / token / answer / answer_refined / done` 事件。
- 断线保存部分回答与续流元数据，支持缓冲重放或 LLM 续写。

证据：[query_router.py:123–233](<../../backend/app/core/query_router.py#L123-L233>)、[adaptive_retriever.py:24–241](<../../backend/app/core/adaptive_retriever.py#L24-L241>)、[pgvector_store.py:264–414](<../../backend/app/core/pgvector_store.py#L264-L414>)、[answer_reflector.py:34–202](<../../backend/app/core/answer_reflector.py#L34-L202>)、[chat_service.py:325–694](<../../backend/app/services/chat_service.py#L325-L694>)。

### 3.3 洋葱聊天管线 V2

**已实现并验收：**

- `EventManager + Plugin + PipelineState + PipelineBuilder` 将历史、记忆、理解、检索、评分、本体、上下文、生成、反思解耦。
- 插件支持洋葱 middleware、条件阶段、短路与流式事件队列。
- 当前生产配置 `PIPELINE_V2_ENABLED=true`，快速问答默认走 V2；关闭后回退旧 RAG 路径。
- V2 对齐旧路径事件协议，支持灰度迁移与回滚。

证据：[pipeline/manager.py:16–77](<../../backend/app/pipeline/manager.py#L16-L77>)、[pipeline/builder.py:8–27](<../../backend/app/pipeline/builder.py#L8-L27>)、[pipeline/__init__.py:48–205](<../../backend/app/pipeline/__init__.py#L48-L205>)、[config.py:78–87](<../../backend/app/config.py#L78-L87>)。

### 3.4 ReAct 深度研究 Agent

**已实现并验收：**

- 最多 15 轮 Think–Act–Observe 循环，支持结构化/XML 工具调用解析。
- 7 个只读工具：知识检索、子串 grep、文档切片浏览、文档信息、历史会话、长期记忆、本体查询。
- 可信参数绑定：模型不能覆盖 `user_id / doc_ids / course_space_id` 等身份与范围参数。
- 多轮熔断：迭代上限、Token 预算、重复轮次、重复工具调用、低新颖度 observation、空输出 nudge。
- 多轮工具结果统一去重与全局来源编号，保证引用一致；证据不足时显式标注“有限信息”。

证据：[agent/engine.py:249–858](<../../backend/app/agent/engine.py#L249-L858>)、[agent/tools/definitions.py:56–564](<../../backend/app/agent/tools/definitions.py#L56-L564>)、[agent/context.py:59–131](<../../backend/app/agent/context.py#L59-L131>)。

### 3.5 学习业务闭环

**已实现并验收：**

- 课程空间、课程文档关联、课程大纲与测验自动生成。
- 笔记 CRUD、标签、语义搜索、草稿自动保存、AI 笔记与聊天转笔记。
- 测验生成、提交、结果历史、错题本与错题分析。
- 学习进度、知识掌握、活动统计与学情看板。
- 多角色研讨：角色预设与自定义、2–3 轮互辩、逐 Token 流式、主持人总结、历史持久化与重放。
- AI 互动课堂：对接 OpenMAIC 引擎，支持生成、轮询、Webhook 与双通道自愈。
- 长期记忆五分类：画像、偏好、事实、任务、兴趣；pending 确认隔离与 CJK 词法召回。

证据：[courses.py:84–211](<../../backend/app/api/courses.py#L84-L211>)、[notes.py:110–227](<../../backend/app/api/notes.py#L110-L227>)、[quiz.py:88–128](<../../backend/app/api/quiz.py#L88-L128>)、[analysis.py:32–57](<../../backend/app/api/analysis.py#L32-L57>)、[classroom_api.py:69–447](<../../backend/app/api/classroom_api.py#L69-L447>)、[memory.py:49–178](<../../backend/app/api/memory.py#L49-L178>)。

### 3.6 教师/学生双端

**已实现并验收：**

- 前端路由守卫与后端 `require_teacher / require_student` 双重角色控制。
- 教师端：学生名单、启禁用、分班、单生画像、班级提问知识点、高频错题、薄弱点预警。
- 教师端：关系审核、概念治理、T-Box 扩展审批、影响预检、统一审计、本体发布、班级测验发布与统计。
- 学生端：课程资料、私有上传、作业测验、学习档案与提问知识点记录。
- 对象级 A1 权限在关系审核、概念治理、T-Box 审批等入口保持一致判定。

证据：[teacher.py:78–173](<../../backend/app/api/teacher.py#L78-L173>)、[student.py](<../../backend/app/api/student.py>)、[router/index.ts:118–163](<../../frontend/src/router/index.ts#L118-L163>)、[TeacherStudentsView.vue:17–358](<../../frontend/src/views/TeacherStudentsView.vue#L17-L358>)。

### 3.7 统一本体与课程知识图谱

**已实现并验收：**

- 存储无关内核：统一 URN、语义 regime、来源溯源、约束版本与关系物理实现。
- 确定性规则建图：5 类实体、5 类关系、0-LLM 切片标注、多信号关系挖掘、破环与传递约简。
- LLM 增量构建：固定 T-Box Schema、temperature=0、实体对齐、pending 候选池。
- 证据复判：`evidence_quote` 必须是原文连续子串，否则强制 uncertain/confidence=0。
- 产品课程建图：只收敛课程切片命中的概念与关系，单事务换图，失败保留上一版。
- C1–C3 约束与 R1–R3 推理；推导边保留规则版本与依赖键，支持增量失效和局部重算。
- T-Box 受控扩展：合法命名、父类/domain/range、公理白名单、冲突校验、审批与审计。
- 统一增强：有向先修支架、易混辨析矩阵、core/scaffold/contrast 角色与 70/30 预算。
- 双 Profile：产品 `ontology_*` 与 NetQA 只读实验语料统一读取，跨 worker 缓存 epoch 失效。
- OWL RDF/XML 与 Turtle 导出；Neo4j 幂等同步、scope 替换、显式删边与 lag 指标。

证据：[metamodel.py:16–213](<../../backend/app/ontology/metamodel.py#L16-L213>)、[ontology.py:507–1128](<../../backend/app/experimental/netqa/ontology.py#L507-L1128>)、[llm_judge.py:78–238](<../../backend/app/experimental/netqa/llm_judge.py#L78-L238>)、[course_ontology_service.py:134–512](<../../backend/app/services/course_ontology_service.py#L134-L512>)、[constraints.py:104–309](<../../backend/app/ontology/constraints.py#L104-L309>)、[profiles.py:243–987](<../../backend/app/ontology/profiles.py#L243-L987>)、[scaffold_engine.py:288–477](<../../backend/app/ontology/scaffold_engine.py#L288-L477>)、[owl_exporter.py:145–409](<../../backend/app/experimental/netqa/owl_exporter.py#L145-L409>)、[neo4j_store.py:73–404](<../../backend/app/experimental/netqa/neo4j_store.py#L73-L404>)。

### 3.8 薄 IR、影响预检与跨引擎防环

**已实现并验收：**

- 8 类不可变谓词 AST：`Eq / In / Compare / And / Or / Not / HasRelation / StatusIs`。
- Python 与 SQLAlchemy 双解释器，模拟 SQL 三值逻辑；共享 active/ready/chunk 过滤口径。
- T-Box 变更前预览受影响规则、指标、Action、检索模式与 active 边数量。
- Kahn 拓扑检测跨引擎依赖环；运行时 `cascade_depth <= 2` 熔断。
- PostgreSQL revision + Outbox 幂等补偿，最多 5 次退避重试，cursor 单调推进，断连恢复自动追平。

证据：[ir/ast.py:10–111](<../../backend/app/ontology/ir/ast.py#L10-L111>)、[ir/evaluator.py:29–119](<../../backend/app/ontology/ir/evaluator.py#L29-L119>)、[ir/impact.py:41–293](<../../backend/app/ontology/ir/impact.py#L41-L293>)、[outbox.py:44–431](<../../backend/app/ontology/outbox.py#L44-L431>)。

### 3.9 平台、安全与可观测性

**已实现并验收：**

- JWT access/refresh、密码安全存储、API Key Fernet 加密、生产弱密钥 fail-fast。
- IP 限流、CORS 白名单、安全响应头、生产关闭 Swagger/OpenAPI。
- 结构化日志、X-Trace-ID、X-Process-Time-Ms、可选 Langfuse NoOp 降级。
- 6 个版本化指标、指标 catalog、usage 用量看板、任务通知。
- Wiki 页面、修订历史、回滚、死链检查；文档收藏。
- Docker Compose 与多阶段镜像；当前一键部署仍有已知 COPY 上下文问题，见第 7 节。

证据：[main.py:39–192](<../../backend/app/main.py#L39-L192>)、[metrics_registry.py:84–177](<../../backend/app/ontology/metrics_registry.py#L84-L177>)、[wiki.py:36–184](<../../backend/app/api/wiki.py#L36-L184>)、[usage.py:18–50](<../../backend/app/api/usage.py#L18-L50>)、[favorites.py:31–51](<../../backend/app/api/favorites.py#L31-L51>)。

---

## 4. 创新点

### 4.1 面向教学认知结构的有向 GraphRAG

系统没有采用泛化的“无向两跳图扩展”，而是将课程先修关系组织为有向 DAG：

- 沿 `PrerequisiteOf` 入边回溯先修支架，避免高阶协议先于前置机理呈现。
- 对易混概念构建对比矩阵，支持同位辨析。
- 核心切片始终优先，支架/辨析只进入完整生成上下文，不挤占严格 Top-5。
- 通过 2 跳上限与 70/30 预算控制 Token 和延迟。

这是本项目最核心的教学场景创新。

### 4.2 确定性基线与受控 LLM 增量双轨构建

系统先以 0-LLM 规则管线形成可复现基线，再让 LLM 处理新增文档候选：

- 规则基线支撑 M0–M5 可复现实验，避免模型波动破坏对照。
- LLM 抽取受固定 T-Box Schema 约束，新概念默认 pending。
- 复判采用原文连续子串硬校验，证据不成立直接判幻觉。
- 人工审核、C1–C3、Action 审计与发布门禁形成治理闭环。

### 4.3 薄 IR 与跨引擎一致性工程

系统将分散在 Python、SQLAlchemy、PostgreSQL、Neo4j 中的规则统一为薄谓词 IR：

- 同一 AST 在 Python 与 SQL 双后端求值，减少口径漂移。
- T-Box 修改前可预览影响面，而不是上线后靠日志排查。
- 依赖图静态防环与运行时级联熔断同时生效。
- PostgreSQL 作为检索真源，Neo4j 通过 Outbox 最终一致补偿，兼顾在线性能与图查询演示。

### 4.4 过程透明与可控自主的 Agent

- 将 Agentic 决策 `thinking` 与模型原生 `reasoning` 分离，前端分层折叠展示。
- 7 个只读工具覆盖文档、历史、记忆与本体，工具范围由服务端可信绑定。
- 迭代、Token、重复调用、新颖度、空输出等多重熔断，避免 Agent 失控。
- 多轮工具证据统一编号，保证正文引用与来源卡片一致。

### 4.5 插件化管线与双轨迁移

洋葱管线把 RAG 从单体编排改为可插拔阶段，并保持旧路径事件协议兼容。当前 V2 默认开启，必要时可一键回退，降低架构升级风险。

### 4.6 学习数据反哺本体与教学治理

提问知识点、错题、班级薄弱点与本体概念关联，教师可从学情看板反推课程本体与教学内容；学生私有资料与教师班级聚合权限分离，形成“学习—诊断—治理”闭环。

---

## 5. 特色点

| 特色 | 说明 |
|---|---|
| 本地优先、可自托管 | 本地 embedding、PostgreSQL 主存储、文件本地保存，支持内网/私有化部署 |
| 中文优化 | 中文全文检索、CJK 词法记忆召回、本地中文向量模型、中文提示词与界面 |
| BYOK 多 Provider | 用户可配置 OpenAI 兼容端点、OpenRouter、Anthropic、Gemini 等，Key 加密存储 |
| 证据可解释 | 来源卡片、切片回查、原文证据句、规则版本、审计日志与 CQ 报告 |
| 教学针对性 | 先修 DAG、易混对比、认知支架、知识点学情与班级薄弱点 |
| 渐进式开关 | 6 个本体开关默认关闭，可按课程灰度，不回滚数据即可回退 |
| 优雅降级 | FTS、reranker、记忆、本体、Neo4j、LLM 反思等异常均有降级路径 |
| 双端权限 | 学生私有数据与教师班级聚合隔离，对象级权限与审计一致 |
| 可复现实验 | 冻结语料、固定模型/超参、严格 Top-5 与 context 双口径、A/B 产物可追溯 |
| 第三方归属清晰 | OpenMAIC 为 vendored 上游；Agent/管线/记忆/分块参考 WeKnora 设计并 Python 重写 |

---

## 6. 验证证据

### 6.1 最新 CI

当前 `master @ f31f05b` 的 [CI Run 48564108016](https://github.com/141w/Study-copilot/actions/runs/48564108016)：

| Job | 结果 |
|---|---|
| Backend Tests | success |
| Frontend Tests | success |
| All Tests Passed | success |

仅有 Node.js 20 弃用提示，不影响本次验收。

### 6.2 代码验收基线

详细测试与实测数据来自代码验收基线 `fef848e`，当前 `f31f05b` 仅追加毕业设计文档并复跑 CI：

| 项目 | 结果 |
|---|---|
| 后端测试 | `1379 passed / 1 skipped`，覆盖率 `79.23%` |
| 前端测试 | `523 passed`，vue-tsc / build 通过 |
| 静态门禁 | Ruff 0 / mypy 0 |
| Alembic | 单头 `a6b7c8d9e0f1` |
| 最终代码审查 | 0 Critical / 0 High / 0 Medium |
| 冻结实验数据 | active concepts `959` / active relations `1001`，零漂移 |

### 6.3 本体 A/B 核心结果

| 指标 | Group-Pub | Group-Std |
|---|---:|---:|
| 严格 Top-5 | 四模式完全一致 | 四模式完全一致 |
| Full Context Hit@5 | 0.850 | 0.550 |
| Full Context Recall@5 | 0.4733 | 0.2050 |
| Full Context MRR@5 | 0.2827 | 0.2850 |
| ontology P95（2026-12-09 产物） | 68.96 ms | 9.31 ms |
| 先修支架命中率 | 50% | 40% |

公共课 Full 相对 Off：Context Hit@5 `+0.475`、Recall@5 `+0.3612`、MRR@5 `+0.0573`；C 辨析配对同框率 `0% → 70%`。

### 6.4 真实 Neo4j 演练

- 写入 `959` 个概念节点、`995` 条关系；6 条 active 边因源概念缺失被跳过并明确报告。
- 断连演练产生 5 次重试，lag 达到 1；恢复后追平至 revision `5/5`、lag `0`。
- 临时容器、演练任务与同步游标均已清理。

---

## 7. 验收边界与后续建议

以下事项不影响核心功能验收，但应在论文或部署说明中如实界定：

1. **本体增强默认关闭**：6 个 ontology 开关默认 `false`，需按课程显式开启。
2. **T-Box 动态注入尚未完整接线**：审批存储、合法性校验与影响预检已完成，但 `get_approved_extensions()` 尚未接入 OWL exporter / LLM extractor 的动态读取链路。
3. **Neo4j 为可选第二轨**：PostgreSQL/pgvector 仍是在线检索真源；Neo4j 先修 Cypher 当前固定 1–2 跳。
4. **SSE 续流为单机能力**：默认内存缓冲、TTL 120 秒、最多 2000 事件；多 worker/HA 需共享后端或保证会话粘性。
5. **纠错与 reranker 默认关闭**：旧 RAG 路径仍可能执行一次 grader，和 V2 的开关语义存在轻微差异。
6. **答案反思是启发式质检**：引用覆盖率为字符 shingle 规则，不等同于完整 Faithfulness 证明。
7. **Docker 一键部署仍有已知问题**：前端构建阶段 COPY 上下文不正确，当前推荐本地开发方式。
8. **真实学生小样本验证建议补充**：系统已具备学情采集与看板，但真实教学应用效果仍需后续小样本跟踪。

### 7.1 验收后整改清单

| 优先级 | 问题 | 影响 | 建议 |
|---|---|---|---|
| P1 | 课堂 iframe `postMessage` 使用 `*`，接收端未校验 `origin/source` | 跨源消息伪造风险 | 发送端限定目标 origin，接收端校验来源与 window |
| P1 | 首页 `/settings`、课堂播放器 `/config` 为失效路由 | 用户点击后回首页 | 统一改为 `/model-config` |
| P1 | 标准课程 KG 构建按钮对所有登录用户展示，后端为 owner-only | 学生看到按钮但请求 404 | 按课程所有权/教师角色隐藏或禁用 |
| P2 | 研讨与 NetQA 直接 fetch SSE 未接入 401 刷新 | Token 过期后体验不一致 | 复用共享 refresh 或统一 SSE 客户端 |
| P2 | 主 CI 使用 SQLite + fake embedder，无浏览器 E2E | 不能完全证明生产基础设施与真实交互 | 增加 PG/Neo4j 集成流程与 Playwright 冒烟 |
| P2 | 文档中的测试数量存在漂移 | 验收口径不一致 | 以 CI artifact 与源码 collection 为准定期同步 |
| P2 | A/B 样本为公共课 40 题、标准课本 20 题 | 泛化能力有限 | 扩大课程与题集，补充真实学生小样本 |

以上 P1 项建议在正式答辩演示或上线前修复；P2 项纳入后续迭代。

---

## 8. 验收结论

**Study Copilot 已形成完整、可运行、可复现的智能学习系统：**

- 核心业务闭环完整：文档、RAG、Agent、课程、笔记、测验、分析、课堂、记忆与双端治理均已落地。
- 本体主链路闭环完成：构建、治理、检索增强、推理失效、指标权限、图库补偿与薄 IR 防环均有代码与实测证据。
- 创新点清晰：有向教学 GraphRAG、确定性基线 + 受控 LLM 增量、薄 IR 跨引擎一致性、透明可控 Agent、插件化管线与学情反哺。
- 质量门禁通过：CI 全绿，测试覆盖率满足要求，最终审查无 Critical/High/Medium。
- 边界透明：默认关闭能力、尚未接线项与单机限制均已明确，不构成虚假验收。

**建议通过核心功能验收，并以当前 `master @ f31f05b` 作为毕业设计系统实现与论文实验基线；正式答辩演示或上线前，优先完成第 7.1 节 P1 整改。**

---

## 9. 核心代码索引

| 模块 | 入口 |
|---|---|
| 应用启动与路由 | [backend/app/main.py](<../../backend/app/main.py>) |
| 聊天服务 | [backend/app/services/chat_service.py](<../../backend/app/services/chat_service.py>) |
| RAG 主编排 | [backend/app/core/rag_engine.py](<../../backend/app/core/rag_engine.py>) |
| 洋葱管线 | [backend/app/pipeline/](<../../backend/app/pipeline/>) |
| ReAct Agent | [backend/app/agent/engine.py](<../../backend/app/agent/engine.py>) |
| pgvector 混合检索 | [backend/app/core/pgvector_store.py](<../../backend/app/core/pgvector_store.py>) |
| 统一本体 | [backend/app/ontology/](<../../backend/app/ontology/>) |
| NetQA 实验通道 | [backend/app/experimental/netqa/](<../../backend/app/experimental/netqa/>) |
| 教师端 | [backend/app/api/teacher.py](<../../backend/app/api/teacher.py>) |
| 学生端 | [backend/app/api/student.py](<../../backend/app/api/student.py>) |
| 前端路由 | [frontend/src/router/index.ts](<../../frontend/src/router/index.ts>) |
| 聊天界面 | [frontend/src/views/ChatView.vue](<../../frontend/src/views/ChatView.vue>) |
| 课程图谱 | [frontend/src/views/CourseKgView.vue](<../../frontend/src/views/CourseKgView.vue>) |
| 教师学情 | [frontend/src/views/TeacherStudentsView.vue](<../../frontend/src/views/TeacherStudentsView.vue>) |

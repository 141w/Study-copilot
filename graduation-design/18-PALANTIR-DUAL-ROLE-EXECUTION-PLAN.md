# Palantir 语义架构借鉴、双端功能设计与后续推进计划（第 8 版基准）

| 属性 | 内容 |
|---|---|
| **文档定位** | 2026-11-27 导师沟通后的深度设计与施工总方案：确定以**谢希仁《计算机网络（第 8 版）》**为课程基准，重点完成 **Palantir Ontology 轻量教学三层架构设计**、**教师端（T1–T5）/ 学生端（S1–S4）双端工程规格**与 **Wave 0–Wave 5 推进计划** |
| **上游文档** | [15-NEW-TASKBOOK-IMPLEMENTATION-PLAN.md](15-NEW-TASKBOOK-IMPLEMENTATION-PLAN.md)（任务书总方案）、[16-PROGRESS-TRACKER.md](16-PROGRESS-TRACKER.md)（已完成 73% 实测基线）、[17-DYNAMIC-ONTOLOGY-AND-DUAL-ROLE-DESIGN.md](17-DYNAMIC-ONTOLOGY-AND-DUAL-ROLE-DESIGN.md)（导师沟通备忘） |
| **当前代码基线** | `alembic head = b1c2d3e4f5a6`（单头）；`pytest 1107 passed / cov 75.24%`；`mypy 0`；`ruff 0`；OWL 2 DL + C1–C3 零违例 + R1–R3 77 推理边 + Neo4j 523 节点/220 关系实测连通 |
| **撰写日期** | 2026-11-27 |
| **质量红线** | 论文终稿文字复制比 ≤ 20%、疑似 AIGC 生成率 ≤ 20%；开题报告严格 ≤ 3 页 A4；`v1` 历史消融基线零漂移 |

> **对 17 号沟通备忘的 4 处代码事实订正**（施工时以本文件为准）：
> 1. `get_current_user` 实际位于 `backend/app/api/auth.py:70`（而非 `app/utils/auth.py`），`require_teacher` / `require_student` 应紧邻其定义；
> 2. 学生端 S4「收藏」功能后端已有 `backend/app/api/favorites.py`（`prefix="/favorites"`）与 `UserFavorite` 表（`database.py:505`），直接复用；
> 3. `POST /api/experimental/netqa/ask` 当前为无状态接口不写库，必须新增 `exp_netqa_qa_logs` 问答日志表作为 T3「提问知识点分析」与 S4「提问档案」的唯一结构化数据源；
> 4. `config.py:16` 的 `experimental_netqa_enabled` 默认为 `False`，且 `netqa/ask` 采用 BYOK 读取当前用户密钥；升级双端正式功能时须启用路由并增加学生端 LLM 配置回退链（自有配置 → 教师/系统默认配置）。

---

## 一、以谢希仁《计算机网络（第 8 版）》为准的语料与本体基准策略

### 1.1 第 8 版实测语料结构（已核实 PDF 书签与页码）

| 本地文件（`netqa_corpus/01-教材/`） | 页数 | 书签数 | 内容与入库策略 |
|---|---:|---:|---|
| `谢希仁 - 计算机网络（第8版） (2021, 电子工业出版社) - libgen.li.pdf` | 485 | 252 | **主权威基准**：覆盖第 1–9 章（`p.12–455`），含每章末尾「本章的重要概念」高密度总结页及第 8 版新增重点（如 `4.10 软件定义网络 SDN 简介 p.205`、`第 9 章 无线与移动网络 p.416`）。**强制跳过 `p.456–471` 附录 A（部分习题解答）防答案泄漏**；利用 `p.472–482` 附录 B 英文缩写词校准本体别名映射表 |
| `计算机网络（第8版）-谢希仁释疑与习题解答（文字第8版 ).pdf` | 298 | 0 | **课程习题与重难点释疑源**：按正则拆分「问题/释疑」与「习题题干/解答」——释疑理论段入 `textbook/qa_guide`；习题严格执行**题干入 `content` 索引、答案解析隔离入 `exp_netqa_units.answer/analysis`** |
| `计算机网络导论_Dordal_开放教材.pdf` | 967 | 363 | 仅作英文术语与 `canonical_name` 辅助对照，不进中文主检索库 |

### 1.2 第 8 版主轴与 v1 基线的双轨共存设计

- **教学主轴定版为第 8 版（`corpus_version = "netqa_v2_ed8"`）**：
  - 教学本体（`ontology_v2`）的章节路径 `section_path`、先修拓扑主干、新增知识点（如 `SDN / 控制平面与数据平面分离 / OpenFlow 流表 / HTTP/3 / 5G 架构`）**统一以谢希仁第 8 版 9 章体系为准**；
  - 对 `01-教材/` 第 8 版 PDF 采用**「全章核心小节 + 每章重要概念」精准分层入库**（优先全量覆盖第 1–7、9 章核心原理与「本章的重要概念」，抽样校验页码 100% 可回查、无跨页残表，避免把大量历史背景/课后题答案裸灌稀释向量库），在 `exp_netqa_documents.metadata` 中显式写入 `{"edition": "8th"}`；
  - 原 `02-课件/` 第 7 版 9 份 PPTX 标注 `{"edition": "7th"}`，与 `408 真题` 共同保留在冻结版本 **`V1_CORPUS_VERSIONS`（`netqa_v3`, `netqa_exam_v1`）** 中，用于复现 `13` 号报告的 M0–M5 消融基线零漂移；
  - **学术增值点**：第 7 版（523 概念）→ 第 8 版（新增 SDN/流表/现代协议等概念与先修边）的教材换版增量，天然构成**「课程本体 A-Box 动态演化 + T-Box 受控扩展」的真实教学演化实证场景**。
- **待补两类空缺源**：`00-教学大纲/`（本校对应第 8 版教学大纲 DOCX/PDF）与 `04-在线资源/`（3–5 篇 RFC 核心协议导读/Wireshark 实验文档快照），到位后同归 `netqa_v2_ed8` 凑齐五源。

---

## 二、重点设计一：借鉴 Palantir Foundry Ontology 的轻量教学三层语义架构

### 2.1 架构定位与总体分层

Palantir Foundry Ontology 的核心价值并非某种特定数据库，而是把静态数据表升维为**「语义层（Semantic）+ 动能层（Kinetic）+ 动态安全与 AI 锚定层（Dynamic Security & AI Grounding）」**的闭环操作语义层。本系统面向单课程智能教学场景，提炼其核心设计范式，并结合 **OWL 2 DL 形式化公理推理** 与 **教学认知支架** 打造轻量教学版三层架构：

```mermaid
flowchart TB
    subgraph L3["Layer 3 · 动态权限与双向 AI 锚定层 (Dynamic Security & Dual-AI Grounding)"]
        SEC["角色与实例权限策略\nTeacher(治理+班级聚合) / Student(只读本体+私有空间)"]
        AI1["构建期 AI 锚定 (LLM -> Ontology)\nT-Box约束抽取 + 原文子串强校验复判"]
        AI2["问答期 AI 锚定 (Ontology -> LLM)\n有向先修支架(<=2跳) + 对比矩阵 + 证据坐标"]
    end

    subgraph L2["Layer 2 · 动能层: 受控动作与计算函数 (Kinetic Layer)"]
        ACT["6 个一等公民 Action Type\n入参校验 -> 权限检查 -> C1-C3/Kahn护栏 -> 状态写回 -> 审计日志"]
        FN["3 个核心计算函数 (Ontology Functions)\n先修支架计算 / 班级薄弱点预警 / 本体健康审计"]
        AUD["统一审计表 exp_netqa_action_logs\n(actor / action / diff / validation_passed)"]
        ACT --> AUD
    end

    subgraph L1["Layer 1 · 语义层: 对象、链接与动态对象集 (Semantic Layer)"]
        TBOX["T-Box: 5核心只读 Object/Link Type\n+ exp_netqa_tbox_extensions 受控动态扩展"]
        ABOX["A-Box: 稳定主键 PK (NET_CON_*)\n523+ 知识点个体 + 关系边 + 证据切片坐标"]
        OSET["动态对象集 (Object Sets)\n班级高频错题概念集 / 提问热点概念集 / 先修子图集"]
        TBOX --- ABOX --- OSET
    end

    subgraph L0["双轨持久化底座 (Storage Plane)"]
        PG["PostgreSQL + pgvector + zhparser\n(切片索引 / 业务数据 / 审计与问答日志)"]
        OWL["OWL 2 DL (.owl / .ttl) + owlrl\n(C1-C3公理校验 / R1-R3推理)"]
        NEO["Neo4j 5 Community\n(图谱持久化 / Cypher路径查询)"]
    end

    L3 --> L2 --> L1 --> L0
```

### 2.2 Layer 1 · 语义层（Semantic Layer）映射与 T-Box 受控扩展

| Palantir 原型抽象 | 本系统教学本体映射 | 工程落点与稳定性约束 |
|---|---|---|
| **Object Type** | 5 个不可删改核心类（`Concept / Algorithm / Hardware / DataStructure / State`）+ 教师受控扩展子类（如第 8 版可扩 `ProtocolHeader` 或 `NetworkArchitecture`） | 核心类 `is_core=True` 禁止删除/重命名；扩展类存 `exp_netqa_tbox_extensions`，必须校验合法 OWL NCName（`^[A-Za-z][A-Za-z0-9_]{1,40}$`）并挂于 `TeachingEntity` 下 |
| **Primary Key (PK)** | 概念规范 ID（`NET_CON_TCP`、`NET_ALG_SlowStart` 等）与切片坐标哈希 | 跨 PostgreSQL、OWL URI（`netqa:NET_CON_TCP`）、Neo4j 节点 `MERGE` 键、前端子图与问答日志的唯一稳定主键 |
| **Link Type** | 5 个核心教学属性（`PrerequisiteOf` / `ContrastsWith` / `PartOf` / `ImplementedBy` / `SolvesProblem`）+ 受控扩展对象属性 | 扩展属性须显式声明 `domain`、`range` 及 OWL 公理特征（`Symmetric` / `Asymmetric` / `Transitive` / 无），通过 C1–C3 兼容性检验后动态注入 `owl_exporter` 与 `llm_extractor` |
| **Object Set** | 面向教学分析的动态概念集合（如“23计科1班本周高频提问概念集”、“TCP 拥塞控制 2 跳先修集”） | 由 `exp_netqa_qa_logs`、`quiz_results` 与本体图拓扑联合计算生成，直接喂给教师学情看板与学生支架检索 |

### 2.3 Layer 2 · 动能层（Kinetic Layer）：6 个 Action Type 与 3 个 Function

将所有对本体与教学状态的写操作统一抽象为**受控动作（Action Type）**——每个动作必须经过 **鉴权 → 参数与业务前置校验 → 本体公理护栏 → 原子写回 → 缓存失效 → 审计落库** 六步流水线：

| # | Action Type 名称 | 触发角色 | 前置校验与护栏 | 状态写回与副作用 |
|---|---|---|---|---|
| **A1** | `ReviewRelationAction` | `teacher` | 若 `approve` 且为强先修，校验 Kahn 无环 + C1 值域 + C3 不与对比互斥 | 更新 `exp_netqa_relations.status` + `reviewed_by/at`；调用 `invalidate_concept_index()`；写审计日志 |
| **A2** | `CurateConceptAction` | `teacher` | 校验目标类型在有效 T-Box 集合内；若改类型须复检关联边的 C1 约束 | 更新 `exp_netqa_concepts`（改类型/合别名/改 `status`）；刷新概念索引缓存；写审计日志 |
| **A3** | `ProposeAndApproveTBoxAction` | `teacher` | 校验合法 NCName、不与核心 5+5 重名、父类存在、属性公理不与 C1–C3 冲突 | 写 `exp_netqa_tbox_extensions`；审批通过后动态生效于 `owl_exporter` 与 `llm_extractor`；写审计日志 |
| **A4** | `PublishOntologyAction` | `teacher` | 跑全套 20 CQ + C1–C3 零违例校验；校验不过阻止发布 | 导出带版本号的 `ontology.owl/.ttl` + 幂等 `MERGE` 同步 Neo4j；写审计日志 |
| **A5** | `AskAndLogQAAction` | `student` / `teacher` | 登录鉴权 + 模型配置回退链解析 + 实体链接 | 执行本体引导 GraphRAG（或纯 LLM 对比）生成回答；落库 `exp_netqa_qa_logs` 供 T3/S4 聚合 |
| **A6** | `SubmitQuizAndTrackAction` | `student` | 校验题目归属与作答格式 | 写 `quiz_results` + 自动通过题干概念链接更新学生/班级薄弱知识点统计 |

**3 个可复用计算函数（Ontology Functions）**：
1. `fn_compute_scaffolding_subgraph(concept_ids, max_hops=2)`：沿 `strongPrerequisiteOf` 有向回溯与 `contrastsWith` 检索构建教学支架与对比子图；
2. `fn_compute_class_weak_points(class_name, days=30)`：融合班级 `exp_netqa_qa_logs` 提问频次与 `quiz_results` 错误率，输出按本体概念聚类的双维薄弱点预警分；
3. `fn_audit_ontology_health()`：一次性执行 20 项 CQ、C1–C3 约束校验与 R1–R3 推理统计（77+ 隐含边）返回健康度报告。

### 2.4 Layer 3 · 动态权限与双向 AI 锚定（以及论文对比红线）

- **超越单向 AIP Grounding 的「双驱动锚定」**：
  - Palantir AIP 的核心是查询期“Ontology → LLM”（把大模型工具调用锚定在授权对象与 Action 上）；
  - 本系统在课程教学场景实现了**双向闭环锚定**：构建期用 T-Box Schema + 原文连续子串 `evidence_quote` 锚定大模型抽取（抑制建图幻觉）；问答期用有向先修 DAG + 对比矩阵锚定大模型生成（消除认知断层与概念倒置），再用学生提问日志反哺教师端学情洞察与本体演进。
- **论文对比与裁剪红线**：
  - **论文第 2 章**以“方法论对比表（核心抽象 / 动态性 / 动作治理 / 推理能力 / AI 锚定方向）”呈现，不提商业价格/企业版号，不贬低也不硬攀比；
  - **明确不做**：企业级跨库血缘引擎（Lineage）、沙盒推演（Scenario Simulation）、多租户企业数据湖同步。

---

## 三、重点设计二：原生融入主应用的双端架构（教师端 / 学生端）

> **核心架构决策（告别孤立实验页，原生融入 Study-Copilot）**：
> 取消 `AppSidebar.vue` 底部孤立的「教学实验 (NetQA)」入口，亦不另建 9 个割裂的平行页面；改为**「前端原生融入（升级 5 个既有成熟页 + 仅新建 1 个学生管理页）+ 动态角色侧栏 + 后端课程绑定桥接」**。这样既呈现浑然一体的真实产品观感、将前端工期压缩约 50%，又保持 `v1` 论文实验数据 100% 物理隔离零污染。

```mermaid
flowchart LR
    LOGIN["统一登录 /login\n(JWT 携带 role: teacher / student)"] --> SIDE["AppSidebar 动态侧栏\n(取消独立“教学实验”入口)"]

    SIDE --> CHAT["/chat (ChatView 升级)\n融入: 课程本体 GraphRAG 模式\n+ 先修支架/对比矩阵/右侧子图\n+ 一键纯 LLM 对比 + 问答落库"]
    SIDE --> COURSE["/courses/:id (CourseDetail + CourseKg 升级)\n教师: 五源资源管理 + 本体治理4-Tab\n(审核/T-Box扩展/OWL+Neo4j/审计流)\n学生: 只读课程资料 + 只读知识地图"]
    SIDE --> ANA["/analysis (AnalysisView 升级)\n教师: 班级错题 + 提问知识点热力图\n+ 双维薄弱点预警看板\n学生: 个人进度 + 按知识点归类的提问档案"]
    SIDE --> QUIZ["/quiz (QuizView 升级)\n教师: 按薄弱知识点出题 + 班级发布统计\n学生: 班级待办测验 + 刷题错题解析"]
    SIDE --> DOC["/documents & /notes (既有页)\n学生私有资料与笔记 (严格 user_id 隔离)"]
    SIDE --> STU["/teacher/students (唯一新建页)\n仅教师可见: 班级/学生管理与单生画像"]
```

### 3.1 账号角色、课程绑定桥接与隐私边界

#### （1）数据模型演进（统一挂当前唯一 Head `b1c2d3e4f5a6`）

| 表名 | 变更类型 | 核心字段设计 | 用途 |
|---|---|---|---|
| `users` | 扩列 | `+ role VARCHAR(16) NOT NULL DEFAULT 'student'`、`+ student_no VARCHAR(32)`、`+ class_name VARCHAR(64)` | 账号角色分流与班级维度聚合（默认注册 `student`，教师账号由命令行/脚本提权） |
| `course_spaces` | 轻量扩列 | `+ ontology_engine VARCHAR(32) NOT NULL DEFAULT 'standard'`、`+ is_public_course BOOLEAN DEFAULT FALSE` | **课程绑定桥接**：为内置《计算机网络（第 8 版）》课程标记 `ontology_engine='netqa_v2_ed8'` 与 `is_public_course=TRUE`（全班师生可见），自动路由至已通过 1107 单测的 `netqa` 完整双驱动底座；其它自建课程仍走标准轻量图谱，互不干扰 |
| `exp_netqa_qa_logs` | **新建** | `id, user_id, course_space_id, class_name, query, mode, llm_only, corpus_version, matched_concept_ids JSONB, scaffold_concept_ids JSONB, has_contrast, latency_ms, created_at` | `/chat` 课程本体问答全量结构化落库，直接驱动教师端 `/analysis` 提问热点分析与学生端提问档案 |
| `exp_netqa_tbox_extensions` | **新建** | `id, kind (class\|relation), code_name, display_name, parent_class, domain_class, range_class, axioms JSONB, reason, status (pending\|approved\|rejected), proposed_by, reviewed_by, reviewed_at, created_at` | 承载方案 B 的 T-Box 受控动态扩展 |
| `exp_netqa_action_logs` | **新建** | `id, actor_id, actor_role, action_type, target_type, target_id, payload JSONB, validation_passed, error_msg, created_at` | Palantir Action Type 统一操作审计表 |
| `quizzes` | 轻量扩列 | `+ created_by VARCHAR(36) NULL`、`+ assigned_class VARCHAR(64) NULL`、`+ concept_ids JSONB DEFAULT '[]'` | 支撑教师在 `/quiz` 按班级发布测验与按本体知识点聚合错题率 |

#### （2）权限与隐私硬边界矩阵（杜绝越权与隐私争议）

| 数据资源 | 教师（`role='teacher'`） | 学生（`role='student'`） | 鉴权实现 |
|---|---|---|---|
| 本体审核、T-Box 扩展、OWL 导出、Neo4j 同步、五源入库 | **读写**（走 Action + 审计） | **禁止写（403）**；只读子图与知识地图 | `Depends(require_teacher)`（定义于 `app/api/auth.py`） |
| 课程公共文档（`exp_netqa_documents`） | 上传/删除（v1 基线拒删）/入库 | **只读浏览与切片溯源** | `require_teacher` 写 / `get_current_user` 读 |
| 学生个人上传资料（`documents`） | 仅见本人及学生主动分享项 | **仅本人私有读写**（不互串） | 强制 `WHERE user_id = current_user.id` |
| 学生个人笔记（`notes`） | **默认不可见（严守隐私）** | 仅本人读写 | 同上，界面明示隐私边界 |
| 学生提问日志（`exp_netqa_qa_logs`）与测验错题（`quiz_results`） | **班级/单学生学情聚合可见** | 仅本人档案可见 | 教师端 `/api/teacher/analytics/*` 按 `class_name` 聚合 |
| 大模型配置（BYOK） | 教师配置后可设为**课程默认共享配置** | 有自有配置优先用自有，**无配置自动回退教师/系统默认配置** | `resolve_netqa_llm_config(db, current_user)` |

### 3.2 原生页面升级规格（5 个现有页按角色自适应 + 1 个新建页）

| 页面与路由 | 承载的任务书/导师模块 | 教师视角（`role='teacher'`） | 学生视角（`role='student'`） | 后端衔接 |
|---|---|---|---|---|
| **`/chat`**<br>`ChatView.vue`（升级） | **知识问答模块（S1）**<br>本体引导 GraphRAG + 纯 LLM 对比 | 在「快速/深度研究/研讨」旁新增 **「课程本体增强」** 模式；支持调试先修回溯、切换 `v1/v2_ed8` 语料与同题对比纯大模型 | 默认开启绑定课程的**本体引导问答**：回答内嵌先修认知支架、易混对比矩阵与第 8 版页码溯源，右侧可展开 `OntologySubgraphCard` 认知子图；顶栏支持**一键对比「纯大模型 (G0)」**，无需自配 API Key | 绑定 `netqa_v2_ed8` 课程时走升级后的 `/netqa/ask`（自动写 `exp_netqa_qa_logs` + BYOK 回退） |
| **`/courses/:id/kg`**<br>`CourseKgView.vue`（升级） | **知识抽取 + 本体生成 + 本体可视化（T1）** | 升级为 **4-Tab 本体治理台**：① 图谱总览与分层可视化（5 类实体/关系着色）；② `pending` 候选关系审核队列（原文 `evidence_quote` 高亮 + 一键通过/驳回/暂缓）；③ T-Box 受控扩展 + 20 CQ/C1–C3 看板 + OWL/TTL 导出 + Neo4j 同步；④ `Action Log` 审计时间线。顶栏附「消融评测报告」入口展示原 `AblationChart.vue` | 自动切换为 **「只读课程知识地图」**：交互探索 523+ 概念先修路径与易混关系，点击任意概念可一键跳转 `/chat` 发起带概念锚定的提问；全部审核/扩展/导出写操作隐藏 | 当课程 `ontology_engine='netqa_v2_ed8'` 时桥接 `netqa/service.py`（15 既有路由）+ 新增 `/api/teacher/tbox-extensions`、`/concepts/{id}`、`/actions` |
| **`/courses/:id`** & **`/documents`**<br>`CourseDetailView.vue` / `DocumentView.vue`（升级） | **文档管理模块（T4 / S2）** | 课程空间内展示五源统计卡片（第 8 版教材/大纲/课件/习题/在线）、`edition` 与 `corpus_version` 标签；支持上传课程文档并触发异步入库（`exp_netqa_ingest`）与 LLM 增量抽取 | 课程空间内**只读浏览**教师发布的课程权威资源；在 `/documents` 与 `/upload` 维护**本人私有学习资料**与 URL 导入 | 课程公共库桥接 `GET/DELETE /netqa/documents` + `POST /api/teacher/documents/upload` & `/ingest`；个人资料走现有 `api/document.py` |
| **`/analysis`**<br>`AnalysisView.vue`（升级） | **学情分析看板（T3）** & **提问档案（S4）** | 自动呈现 **「班级学情诊断看板」**：按班级筛选 → 班级高频错题榜 + **核心创新：全班提问知识点热力图（章节/概念聚类）** + 错误率×提问频次双维 **薄弱点预警清单**（点击薄弱概念直跳 `/courses/:id/kg`） | 保留个人学习进度、错题趋势与知识点掌握度，新增 **「我的提问知识点档案」**（按本体章节/概念自动归类个人历史提问），并联动既有的 `/notes` 与收藏 | 教师走 `/api/teacher/analytics/{question-concepts,wrong-questions,weak-alerts}`；学生走既有 `api/analysis.py` + 新增 `GET /api/student/qa-archive` |
| **`/quiz`**<br>`QuizView.vue`（升级） | **测验管理（T5 / S3）** | 支持按第 8 版章节/薄弱知识点生成测验 → 选择 `assigned_class` 一键发布给班级 → 查看班级提交率与得分分布 | 顶部新增 **「班级待办测验」** 卡片，下方保留原有在线刷题、提交与错题解析体验 | 复用 `api/quiz.py`，新增 `POST /api/teacher/quizzes/assign`、`GET /api/teacher/quizzes/stats` 与 `GET /api/student/assignments` |
| **`/teacher/students`**<br>`TeacherStudentsView.vue`（**唯一新建页**） | **学生管理（T2）** | 管理学生名单、按班级筛选、账号启禁用、查看单学生学习进度/错题/近期提问知识点抽屉（**严守隐私：不展示学生个人笔记**） | 无权限（侧栏不显示，路由守卫与后端双重返回 403/回跳） | 新增 `GET/PATCH /api/teacher/students` 与 `GET /api/teacher/students/{id}/profile` |

> **侧边栏（`AppSidebar.vue`）动态收口与原 `NetQAView.vue` 处置**：
> - 移除侧栏底部的「教学实验 (NetQA)」孤立入口，改为按 `authStore.user.role` 动态呈现精简导航（教师端突出「课程与本体治理 / 班级学情 / 学生管理 / 测验管理 / AI 问答调试」，学生端突出「首页 / 课程空间 / AI 问答 / 我的资料 / 做题作业 / 学习分析 / 笔记」）；
> - 原 `NetQAView.vue` 与 `AblationChart.vue` 保留作为教师端 `/courses/:id/kg` 顶栏可一键打开的 **「消融评测报告」** 科研视图，供论文截图与答辩专家查验 M0–M5 / G0–G3 实测数据。

### 3.3 答辩现场 6 步黄金演示闭环剧本（全流程在真实产品界面内完成）

1. **教师登录 → `/courses/:id`（课程资源管理）**：在《计算机网络（第 8 版）》课程空间上传一段第 8 版新增小节（如 `4.10 软件定义网络 SDN`），触发增量入库与 LLM 抽取；
2. **进入 `/courses/:id/kg`（本体治理台）**：在候选审核 Tab 查看 LLM 抽取的新概念/关系及原文高亮证据句 → 一键批准（`ReviewRelationAction`）；在「T-Box 受控扩展」Tab 提议一个受控扩展，演示 C1–C3 自动检验与 `Action Log` 审计记录；
3. **标准存储发布（`/courses/:id/kg`）**：点击导出 `.owl/.ttl` 并一键同步 Neo4j，切出 Neo4j Browser 展示实时写入的图节点；
4. **切换学生账号登录 → `/chat`（智能问答）**：无需配置个人 API Key（自动走回退链），选择《计算机网络》本体增强模式提问核心易混/先修问题，现场开启 **「对比纯大模型」** 直观对比先修支架、对比矩阵、第 8 版页码溯源与右侧认知分层子图；
5. **学生练习与档案（`/quiz` → `/analysis`）**：学生在 `/quiz` 完成班级待办测验并看错题解析，在 `/analysis` 查看按本体知识点自动归类的个人提问档案；
6. **切回教师账号 → `/analysis`（班级学情看板）**：刷新页面，实时看到学生提问触发的**全班提问知识点热力飙升 + 双维薄弱点课堂预警清单**，点击薄弱概念直达 `/courses/:id/kg` 查看其先修拓扑，完成「构建 → 存储 → 问答 → 学情反馈」的完整双驱动产品闭环！

---

## 四、下一步推进计划（Wave 0 ~ Wave 5 精确施工路线图）

> **核心排期原则**：① 12 月 6 日前死守开题定稿与阻塞清零；② 寒假先锁死**第 8 版语料 + LLM 建本体 + G0–G3 端到端评测**这三块论文最硬的实证资产；③ 前端走**「原生融入 5 现有页 + 仅新建 1 页」**路线，大幅降本增效，严防教务 CRUD 挤压论文实验。

```mermaid
flowchart TD
    W0["Wave 0 (11.28-12.02 P0): 开题报告定稿(严守3页A4) + 补齐大纲/在线资源 + 冻结主力模型"]
    W1["Wave 1 (12.03-12.14): 角色鉴权 + 课程桥接字段 + exp_netqa_qa_logs + BYOK回退 + 动态侧栏"]
    W2["Wave 2 (01.11-01.25): 第8版主轴语料(netqa_v2_ed8)入库 + ontology_v2跑批与内在评测 + G0-G3生成对比"]
    W3["Wave 3 (01.26-02.15): Kinetic Layer(6 Action+审计) + 5个现有页面原生升级 + 唯一新建学生管理页"]
    W4["Wave 4 (02.16-03.21): 应用层提问知识点实证 + 6步原生产品剧本联调 + 中期报告提交"]
    W5["Wave 5 (03.22-05.03+): 论文三稿(查重<=20% & AIGC<=20%) + 档案袋归档 + 答辩"]
    W0 --> W1 --> W2 --> W3 --> W4 --> W5
```

### Wave 0 · 开题定稿与外部阻塞清零（2026-11-28 ~ 12-02，P0）
- **W0-1**：✅ 更新正式开题报告 `.docx`（已融入第 8 版基准、Palantir 对比、受控动态本体、双端架构与应用层验证，渲染核验严格 3 页 A4），交黄老师签字定稿；
- **W0-2**：补齐空缺的两类素材——本校对应第 8 版教学大纲存入 `netqa_corpus/00-教学大纲/`、3–5 篇 RFC/Wireshark 快照存入 `04-在线资源/`；
- **W0-3**：本机确认主力评测模型（如 `step-3.7-flash`）API 余额与并发限流并正式冻结 Model ID；补充 1–2 篇本体演化经典学术文献（如 Noy & Klein 2004）用于论文第 2 章。
- *验收门禁*：开题报告 3 页零溢出获导师签字；五源素材目录全部非空；主力模型连通性验证留档。

### Wave 1 · 双端鉴权、课程桥接与问答落库底座（2026-12-03 ~ 12-14，约 2–3 天）
- **W1-1**：新增 Alembic 迁移（**挂 `b1c2d3e4f5a6`**），为 `users` 加 `role / student_no / class_name`、为 `course_spaces` 加 `ontology_engine / is_public_course`、为 `quizzes` 加 `created_by / assigned_class / concept_ids`，新建 `exp_netqa_qa_logs`、`exp_netqa_tbox_extensions`、`exp_netqa_action_logs`；
- **W1-2**：在 `backend/app/api/auth.py` 新增 `require_teacher` / `require_student`；登录返回 `role`；提供 CLI 脚本提权教师账号并初始化公共《计算机网络（第 8 版）》课程空间（绑定 `ontology_engine='netqa_v2_ed8'`）；
- **W1-3**：在 `netqa/router.py` 实现 `/ask` 问答日志落库与 **BYOK 配置回退链**；写操作接口加 `require_teacher`；升级 `AppSidebar.vue` 按角色动态渲染导航、隐藏孤立实验入口，并完善 `router/index.ts` 角色守卫。
- *验收门禁*：`alembic heads` 单头；越权访问返回 `403`、无 Key 学生账号问答成功且 `exp_netqa_qa_logs` 留痕；`pytest / mypy / ruff / vue-tsc` 全绿。

### Wave 2 · 第 8 版语料入库与核心论文实证实验（2027-01-11 ~ 01-25，约 8–10 天）
- **W2-1**：对谢希仁第 8 版教材做 3 页小样抽检，精准抽取第 1–9 章核心原理与「本章的重要概念」（**跳过 `p.456–471` 附录 A 答案页**）以及《释疑与习题解答（第 8 版）》（严格题干/解答物理隔离），连同大纲与在线资源一起写入 `corpus_version='netqa_v2_ed8'`；
- **W2-2**：运行 `llm_extractor.py`（针对第 8 版新增知识点如 SDN/HTTP3 等执行增量抽取）与 `llm_judge.py`（复判 pending 边，带本地 JSONL 断点缓存），产出 `ontology_v2`，完成代表性章节 **B-Rule vs B-LLM vs B-Hybrid** 构建内在评测 + 双人盲审 Cohen's κ；重导 `ontology_v2.owl/.ttl` 并同步 Neo4j；
- **W2-3**：编写并运行 `backend/scripts/netqa_gen_eval.py`（CWD 无关），先跑 30 题校准 Judge Prompt 再全量 100 题跑完 **G0(纯LLM) / G1(Hybrid RAG) / G2(无向GraphRAG) / G3(本文本体引导)** 四维生成指标（KR/SC/CA/HR）+ 30 题人工双盲 κ。
- *验收门禁*：`v1` 复跑 M0–M5 与 13 号报告分毫不差；`v2_ed8` 五源全可查；C1–C3 零违例、强先修 0 环、20 CQ 全 PASS；锁定论文第 3、5、6 章全部核心数据表。

### Wave 3 · Palantir 动能层落地与主应用原生融入开发（2027-01-26 ~ 02-15，约 8–10 天）
- **W3-1（Kinetic Layer）**：实现 `netqa/tbox_service.py` 与 `netqa/actions.py`（封装 6 个 Action Type + 统一审计日志写库 + 核心 5+5 只读保护），升级 `owl_exporter.py` 与 `llm_extractor.py` 动态读取已批准的 `tbox_extensions`；
- **W3-2（后端双端聚合路由）**：实现 `backend/app/api/teacher.py`（学生管理、班级提问知识点热力图、错题/薄弱点预警、T-Box 扩展、动作审计、课程上传入库、测验班级发布）与 `backend/app/api/student.py`（班级待办测验、个人提问知识点档案）；
- **W3-3（前端原生融入）**：升级 `ChatView.vue`（融入课程本体 GraphRAG 模式 + 纯 LLM 对比 + 子图联动）、`CourseKgView.vue`（教师 4-Tab 治理台 / 学生只读知识地图 + 消融报告入口）、`CourseDetailView.vue`（五源资源管理）、`AnalysisView.vue`（教师班级学情看板 / 学生提问档案）、`QuizView.vue`（教师发布统计 / 学生待办），并新建唯一的 `TeacherStudentsView.vue`（`/teacher/students`）。
- *验收门禁*：前后端单测覆盖率 ≥ 65%、`mypy 0`、`vue-tsc 0`；6 步原生产品闭环剧本零报错全通。

### Wave 4 · 应用层验证与中期检查（2027-02-16 ~ 03-21）
- 组织 15–30 组真实/分层模拟学生使用数据，在教师端 `/analysis` 产出**「提问知识点分布 + 错题交叉薄弱点预警」**应用层实证图表；
- 完成《中期报告》与《中期检查记录表》（03-15 ~ 03-21 窗口提交）。

### Wave 5 · 论文三稿与答辩（2027-03-22 ~ 05-03+）
- 按七章新骨架撰写：第 1 章 绪论 → 第 2 章 相关工作（含 **Palantir Ontology 三层抽象方法论对照** + [7]–[10] 外文）→ 第 3 章 协同本体构建与受控动态演化（第 8 版基准 + A-Box/T-Box 受控扩展 + Action Type 审计 + OWL/Neo4j）→ 第 4 章 本体引导 GraphRAG 问答机制 → 第 5 章 教师/学生双端系统设计与实现（含原生融入架构与课程绑定桥接）→ 第 6 章 多维消融实验与应用验证 → 第 7 章 总结与展望；
- 04-11 初稿 → 04-18 二稿 → 04-25 正稿归档（**严控复制比 ≤ 20% 且疑似 AIGC 率 ≤ 20%**）→ 05-03 后答辩。

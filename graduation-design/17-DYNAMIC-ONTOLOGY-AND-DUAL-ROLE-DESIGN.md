# 导师沟通后续事项 · 动态本体能力、Palantir 对比与双端功能设计

| 属性 | 内容 |
|---|---|
| **文档定位** | 2026-11-27 与黄猛老师沟通后的行动清单：三个议题的结论、待决问题、双端功能设计、开题报告修改点 |
| **触发** | 导师沟通反馈：① 本体是否支持动态 ② 与 Palantir Ontology 对比 ③ 开题报告需改 ④ 增加教师端/学生端双端功能 |
| **关联** | [15-NEW-TASKBOOK-IMPLEMENTATION-PLAN.md](../15-NEW-TASKBOOK-IMPLEMENTATION-PLAN.md)（方案）、[16-PROGRESS-TRACKER.md](../16-PROGRESS-TRACKER.md)（进度） |
| **状态** | 待用户确认后纳入计划并排期 |

---

## 〇、材料补充情况（已核实）

导师沟通后补充到位一批语料，`01-教材/` 现有三份：

| 文件 | 大小 | 页数 | 文字层 | 说明 |
|---|---|---|---|---|
| 谢希仁《计算机网络（第 8 版）》 | 84 MB | 485 | ✅ 可提取（抽样页 1,100–1,200 字） | 主教材 |
| 谢希仁《释疑与习题解答（第 8 版）》 | 162 MB | 298 | ✅ 可提取（抽样页 568–2,978 字） | 含题目与解析，是习题源 |
| Dordal 开放教材（英文） | 7.5 MB | — | ✅ | 原有，可作双语对照 |

**三个需要注意的问题**：

1. **版本错配**：课件（`02-课件/`）是谢希仁**第 7 版**配套，新教材是**第 8 版**。
   章节结构大体一致但个别小节有增删。若混入同一本体，先修拓扑可能出现
   「第 8 版有、第 7 版课件没有」的概念——建议标注 `textbook_edition` 字段区分，
   或与老师确认是否以第 8 版为准重新对齐课件。
2. **仍未到位**：`00-教学大纲/`、`04-在线资源/` 两个目录还是空的。
3. **体量**：教材 485 页远超「核心小节」范围。按计划应先做小样抽检再决定取哪些章，
   不建议整本入库（会稀释向量索引，且 8 版与 7 版课件混杂）。

---

## 一、议题一：当前本体是否支持「动态」

### 1.1 先分清两种「动态」

学术上「动态本体」至少指两件不同的事，混谈会答非所问：

| 层次 | 含义 | 本系统术语 |
|---|---|---|
| **A-Box 动态**（实例层） | 新知识点、新关系可以增量进入本体，不需重建 | 概念/关系的增删改 |
| **T-Box 动态**（模式层） | 新的**概念类别**、新的**关系类型**可以在运行时定义 | 类的增删改 |

> 类比数据库：A-Box 动态 = 能插新行；T-Box 动态 = 能加新列/新表。
> 后者难得多，也危险得多（加错一个类比错一整批数据更糟）。

### 1.2 当前实现的真实能力（读码核实）

| 能力 | 现状 | 层次 |
|---|---|---|
| 新增概念/关系进候选池 | ✅ `llm_extractor.py` 增量抽取，落 `pending` | A-Box |
| 候选经审核转正 | ✅ `PATCH /relations/{id}/review` 三态终审 | A-Box |
| 审核后检索即时生效 | ✅ `invalidate_concept_index()` 主动失效缓存 | A-Box |
| 本体文件随时重导出 | ✅ `GET /ontology/export`，反映当前库状态 | A-Box |
| 图库随时重同步 | ✅ `POST /ontology/sync-neo4j`，MERGE 幂等 | A-Box |
| **新增概念类别** | ❌ 5 类硬编码于 `owl_exporter.CONCEPT_TYPES` / `llm_extractor.TYPE_TO_CLASS` | T-Box |
| **新增关系类型** | ❌ 5 种硬编码于 `RELATION_TO_PROPERTY` | T-Box |
| **本体 schema 版本管理** | ❌ 无。Alembic 管的是数据库表，不是本体 schema | T-Box |
| 概念变更审计 | 🔶 relations 有 `reviewed_by/at`，concepts 无 | 治理 |

**结论（可这样回答老师）**：

> 当前本体是「**A-Box 动态 + T-Box 静态**」的**受约束动态本体**。
> 知识点和关系可以持续增量进来并经人工审核生效，但概念类别与关系类型
> （T-Box）是构建期固定的 5+5，运行时不可扩。
> 
> 这是**有意的设计选择而非疏漏**：任务书新增参考文献 [7] OntoMetric、
> [9] Bian 综述、[10] Text2KGBench 恰好都把「Schema 约束下的构建」
> 作为核心方法——约束保证了抽取质量与可推理性，代价是牺牲 T-Box 灵活性。

### 1.3 若要支持 T-Box 动态，三个可选方案

| 方案 | 做法 | 代价 | 风险 |
|---|---|---|---|
| **A. 完全静态**（维持现状） | 写清设计取舍，作为方法论特点 | 低 | 老师可能认为「不够动态」 |
| **B. 受控扩展**（推荐） | 教师可「提议」新类别/新关系类型，走与实例同构的审核流；审核通过后写入 `tbox_extensions` 表，导出器与抽取器动态读取 | 中（约 3–5 天） | 扩展需过 C1–C3 一致性校验，否则破坏推理 |
| **C. 完全动态** | 任意定义类型与关系，无审核 | 中 | **不可取**——失去约束即失去论文核心论点，且 Palantir 也不是无治理的动态 |

> **建议选 B**：既正面回应「动态」诉求，又把「受控」变成第二个方法学卖点
> （类比 Palantir 的 Action Type 需配权限与校验）。方案 B 已在第五节双端设计中
> 落地为教师端「T-Box 扩展提议」功能。

---

## 二、议题二：与 Palantir Ontology 对比

### 2.1 Palantir Ontology 是什么

Palantir Foundry 的 Ontology（前称 Dynamic Ontology）是其平台的**语义中间层**：
把底层数据表映射成业务对象，在对象之上叠加关系、动作与权限，让应用与 AI
都「围绕对象采取受控行动」。核心抽象（官方术语）：

| 概念 | 含义 |
|---|---|
| **Object Type** | 业务对象类型（资产、订单、人员、事件） |
| **Object Instance** | 对象类型的具体实例 |
| **Property** | 对象属性/状态，可由数据源、计算逻辑或动作更新 |
| **Primary Key** | 稳定识别实例的唯一键，是同步与链接的基础 |
| **Link Type** | 对象间的语义关系（订单属于客户、设备位于工厂） |
| **Object Set** | 满足条件的一组对象，是分析与 AI 操作的输入 |
| **Action Type** | 允许用户或系统对对象执行业务动作（含校验、权限、写回） |
| **Function** | 可复用计算逻辑，可读写本体、聚合、校验或调用 AI |
| **Object Permission / Dynamic Policy** | 对象级与实例级可见性/可操作性控制 |
| **OSDK** | 类型化 API，开发者通过它访问对象、链接与动作 |
| **AIP Grounding** | 把大模型的回答与行动锚定到可授权的业务对象与工具上 |

### 2.2 逐项对比（诚实版，不回避差距）

| 维度 | Palantir Foundry Ontology | 本系统当前 | 评估 |
|---|---|---|---|
| 核心抽象 | Object Type + Instance | `owl:Class` + `owl:NamedIndividual` | **同构**。都是 T-Box/A-Box 分离，这是本体工程的标准做法 |
| 关系建模 | Link Type（方向、基数、跨域连接） | `owl:ObjectProperty` + 对称/反对称/传递/值域公理 | **各有侧重**。Palantir 偏业务语义，本系统有 OWL 形式化公理（可被推理器处理） |
| **动作建模** | **Action Type**（写回、校验、权限、审计一体） | **无**。本体当前只读 | **最大差距** |
| 动态性 | 全动态：类型/关系/动作均可运行时定义 | A-Box 动态，T-Box 静态 | **第二大差距**（见 1.3 方案 B） |
| 权限治理 | Object Permission + Dynamic Policy + 血缘 + 审计 + 版本 | 无角色体系；relations 有 `reviewed_by/at` | **需补**（正好双端改造要做） |
| LLM 接入 | AIP Grounding：查询期把回答锚定到对象与工具 | `llm_extractor` / `llm_judge`：**构建期**抽取与复判 | **方向不同，非差距**。Palantir 是「用本体管 LLM」，本系统是「用 LLM 建本体」 |
| 推理能力 | 未强调 OWL 推理 | C1–C3 约束校验 + R1–R3 推理规则（77 条隐含边） | **本系统更强**。Palantir 面向业务行动，不做形式推理 |
| 定位 | 企业级决策操作系统 | 单课程教学问答 | **场景不同，不应全面对标** |

### 3.3 可借鉴与不可借鉴

**值得借鉴三点**（按性价比排序）：

1. **Action Type 抽象**——把「教师审核关系」「教师提议新类别」「学生提交作业」
   都建模为「对本体/领域对象的受控动作」，配校验与审计。这让双端功能有统一的
   设计语言，也是回应「动态」的载体。
2. **Primary Key 稳定性**——Palantir 强调 PK 是同步与链接的基础。本系统概念 id
   （`NET_CON_*`）已是稳定 PK，可显式写进论文作为设计决策。
3. **权限分层**——Object Permission（类型级）+ 实例级。双端改造正好需要。

**明确不借鉴**：

- 企业级治理全家桶（血缘、模拟、多租户隔离）——超出毕设范围，做了反而分散主线
- 「完全动态无审核」——失去约束即失去论文核心论点
- 把系统做成通用平台——本系统是《计算机网络》单课程实证，通用化没有数据支撑

### 2.4 论文里怎么写（避免写成产品介绍）

> 建议放在**第 2 章相关工作**，一段带过 + 一张对比表，落点是：
> 「Palantir Ontology 验证了 Object Type / Link Type / Action Type 三层抽象
> 在企业场景的有效性，但其定位是通用决策操作系统，未涉及 OWL 形式推理与
> 课程认知结构。本系统借鉴其分层抽象与受控动作思想，在课程教学场景做轻量实现，
> 并以 OWL 2 DL 公理约束保证教学质量——这是与通用企业本体平台的本质差异。」
>
> **红线**：对比表只讲**方法论**，不堆功能清单；不提具体产品版本与商务信息；
> 不把 Palantir 当竞品做优劣评判（场景不同，无优劣可言）。

---

## 三、双端功能设计（教师端 / 学生端）

### 3.1 设计原则

1. **不推翻重做**——现有系统已有 quiz / analysis / document / chat 四大能力，
   双端改造主要做「角色分流 + 聚合视图 + 少量新增」，不是新建一套。
2. **登录账号区分角色**——`User` 增加 `role` 字段（`teacher` / `student`），
   JWT 携带角色，前端路由守卫 + 后端接口双重鉴权。
3. **教师的一切动作都走「受控动作」**——呼应第二节的 Action Type 思想，
   也呼应「加上人工审核」的任务书要求。
4. **学生数据边界要显式**——教师能看到什么、学生之间是否可见，必须定规则，
   不能默认全开（见 3.6 待决问题）。

### 3.2 账号与角色体系（改造入口）

| 改造点 | 现状 | 目标 |
|---|---|---|
| `users` 表 | `id / username / email / password_hash / is_active` | + `role VARCHAR(16) DEFAULT 'student'` + `student_no VARCHAR(32) NULL` + `class_name VARCHAR(64) NULL` |
| 登录响应 | 返回 access/refresh token | + `role` 字段，前端据此路由 |
| 前端路由 | 单一工作台 | `/teacher/*` 与 `/student/*` 两套，守卫按 role 拦截 |
| 后端鉴权 | `get_current_user` | + `require_teacher` / `require_student` 依赖 |
| 迁移 | — | 一个 Alembic 迁移加三列；存量用户默认 `student`，由用户手动提一为教师 |

> **注册策略建议**：默认注册为 `student`；教师账号由用户在数据库或命令行
> 手动指定（毕设阶段不做开放注册，避免答辩现场被乱注册）。

### 3.3 教师端功能（5 模块）

#### 模块 T1 · 本体构建与治理台

> 把现有 NetQA 实验通道的 Tab 2 / Tab 3 提升为教师专属，并补上 T-Box 受控扩展。

| 功能 | 后端现状 | 需新增 |
|---|---|---|
| 候选关系审核队列 | ✅ `GET /relations/pending`（含 LLM 判定 + 原文证据切片） | 前端审核界面 |
| 一键终审（通过/驳回/暂缓） | ✅ `PATCH /relations/{id}/review` | 批量终审、按 signal 筛选 |
| 本体健康看板 | ✅ `GET /ontology/report`（CQ 20 项 + C1–C3 + R1–R3） | 可视化 |
| 导出 OWL / TTL | ✅ `GET /ontology/export` | 下载按钮 |
| 同步 Neo4j 图库 | ✅ `POST /ontology/sync-neo4j` | 同步状态提示 |
| **T-Box 扩展提议** | ❌ | **新表 `tbox_extensions`**：教师提议新概念类别/关系类型 → 填名称、父类、公理、理由 → 审核（可自审或双人）→ 通过后 `owl_exporter` 与 `llm_extractor` 动态读取 |
| **概念管理** | 🔶 concepts 无审核字段 | 概念别名合并、类型改判、废弃（软删） |
| 本体快照与回滚 | ❌ | 每次导出打版本号，可回滚到任一快照（回应 Palantir 的「版本」治理） |

> T-Box 扩展必须过 C1–C3 一致性校验才允许生效——这是「受控动态」的关键，
> 也是论文的方法学卖点。

#### 模块 T2 · 学生管理

| 功能 | 后端现状 | 需新增 |
|---|---|---|
| 学生列表 / 搜索 / 禁用 | ❌（有 `is_active` 但无管理界面） | `GET /api/teacher/students`、`PATCH /api/teacher/students/{id}` |
| 班级维度 | ❌ | `class_name` 字段 + 按班级筛选 |
| 学习进度总览 | 🔶 `GET /api/analysis/progress` 仅本人 | 教师视角的班级聚合 |
| 单学生画像 | 🔶 同上 | 某学生的答题/提问/资料全览 |

#### 模块 T3 · 学情分析看板

| 功能 | 后端现状 | 需新增 |
|---|---|---|
| 班级错题看板 | 🔶 `GET /api/quiz/wrong-questions` 仅本人 | 跨学生聚合：哪些题错得多、错在哪个选项 |
| 知识点掌握度 | 🔶 `GET /api/analysis/knowledge` 仅本人 | 班级维度的知识点正确率矩阵 |
| **提问知识点分析** | ❌ | **新**：从学生提问记录抽取本体概念，统计「学生在问什么」，按章节/概念聚类，识别共性问题 |
| 薄弱点预警 | ❌ | 新：错误率 + 提问频次双维度，输出「建议课堂强调」清单 |

> **提问知识点分析**是导师特别点名的，也是本系统独有的——学生的自然语言提问
> 经本体实体链接后变成结构化数据，这是纯 RAG 系统做不到的。建议作为论文
> 的一个应用创新点。

#### 模块 T4 · 课程资源管理

| 功能 | 后端现状 | 需新增 |
|---|---|---|
| 文档上传 / 删除 | ✅ `POST /api/documents/upload`、`DELETE /{id}` | 教师入口 + 五类资源归类 |
| 五类资源统计 | ✅ `GET /experimental/netqa/documents` 的 `by_source` | 前端卡片 |
| **触发入库 / 重建索引** | 🔶 仅 CLI（`scripts/netqa_ingest.py`） | **API 化**：`POST /api/teacher/ingest`，异步任务 + 进度推送 |
| 语料版本管理 | ✅ `corpus_version` 强隔离 | 前端可见「当前检索哪个版本」 |

#### 模块 T5 · 测验管理

| 功能 | 后端现状 | 需新增 |
|---|---|---|
| 生成测验 | ✅ `POST /api/quiz/generate` | 教师入口 + 按章节/知识点选题 |
| 布置作业 | 🔶 生成后可分享 | 显式「布置给某班级」+ 截止时间 |
| 提交统计 | 🔶 `GET /api/quiz/result-history` 仅本人 | 班级提交率、得分分布 |
| 错题讲解 | 🔶 错题有解析 | 一键把高频错题变成课堂讲解材料 |

### 3.4 学生端功能（4 模块）

#### 模块 S1 · 知识问答（核心）

| 功能 | 后端现状 | 需新增 |
|---|---|---|
| 课程知识问答 | ✅ `POST /api/chat/ask`（流式 SSE） | 学生入口 |
| **本体引导问答** | ✅ `POST /experimental/netqa/ask`（先修支架 + 对比矩阵） | 对学生开放（当前是实验通道） |
| **纯大模型对比** | ✅ `llm_only` 参数（G0 基线） | 学生可切换，自行体会有无本体的差异（教学价值） |
| 快速 / 深度研究切换 | ✅ 已有 | — |
| 问答历史与继续 | ✅ 会话持久化 | — |
| 语音朗读 | ✅ TTS | — |

#### 模块 S2 · 课程资料

| 功能 | 后端现状 | 需新增 |
|---|---|---|
| 浏览课程文档 | ✅ `GET /api/documents` | 学生只读视图 |
| **上传自己的资料** | ✅ `POST /api/documents/upload` | 需定私有/共享（见 3.6） |
| URL 导入 | ✅ 已有 | — |
| 课件切片坐标溯源 | ✅ `_serialize_sources` 带 `section_path`/`locator` | — |

#### 模块 S3 · 作业与测验

| 功能 | 后端现状 | 需新增 |
|---|---|---|
| 完成作业 / 测验 | ✅ `POST /api/quiz/submit` | 学生入口 + 「我的待办」 |
| 查看错题与解析 | ✅ `GET /api/quiz/wrong-questions` | — |
| 我的进度 | ✅ `GET /api/analysis/progress` | — |
| 错题重练 | ❌ | 新：从错题本生成针对练习 |

#### 模块 S4 · 学习档案

| 功能 | 后端现状 | 需新增 |
|---|---|---|
| 笔记 | ✅ 完整 CRUD + 语义搜索 | — |
| 我的提问记录 | 🔶 会话历史 | 按知识点归类的提问档案 |
| 收藏 / 错题本 | ❌ | 新 |
| 知识点掌握自评 | 🔶 `analysis/knowledge` | 可视化 |

### 3.5 双端功能总览（一屏版）

```
                         ┌─────────────────────────────┐
                         │   登录（JWT 携带 role）      │
                         └──────────┬──────────────────┘
                    ┌────────────────┴────────────────┐
                    ▼                                 ▼
        ┌───────────────────────┐         ┌───────────────────────┐
        │      教师端            │         │       学生端          │
        ├───────────────────────┤         ├───────────────────────┤
        │ T1 本体构建与治理      │         │ S1 知识问答           │
        │   · 候选审核队列       │         │   · 本体引导问答      │
        │   · T-Box 受控扩展 ★   │         │   · 纯 LLM 对比 ★     │
        │   · CQ/C1-C3/R1-R3 看板│         │   · 快速/深度研究     │
        │   · OWL 导出 + Neo4j   │         │   · 历史与语音        │
        │   · 快照与回滚 ★       │         │ S2 课程资料           │
        │ T2 学生管理            │         │   · 浏览 / 上传 ★     │
        │   · 列表 / 班级 / 禁用 │         │   · URL 导入          │
        │   · 班级进度总览       │         │ S3 作业与测验         │
        │ T3 学情分析看板        │         │   · 完成作业          │
        │   · 班级错题看板 ★     │         │   · 错题与解析        │
        │   · 提问知识点分析 ★★  │         │   · 错题重练 ★        │
        │   · 薄弱点预警 ★       │         │ S4 学习档案           │
        │ T4 课程资源管理        │         │   · 笔记 / 提问档案   │
        │   · 五类资源 + 入库 ★  │         │   · 收藏 / 错题本 ★   │
        │ T5 测验管理            │         │                       │
        │   · 生成 / 布置 / 统计 │         │                       │
        └───────────────────────┘         └───────────────────────┘

  ★ = 导师本次点名要有的      ★★ = 本系统独有创新点
```

### 3.6 需要用户/老师拍板的 4 个问题

| # | 问题 | 影响 | 我的建议 |
|---|---|---|---|
| 1 | 学生上传的资料是**私有**还是**全班共享**？ | 决定文档表的归属模型与检索过滤 | 默认私有（进学生自己的文档空间），教师可「推荐到班级库」。避免学生互相看到 |
| 2 | 教师能看到学生的哪些数据？ | 隐私边界 | 错题、进度、提问记录可见；**笔记内容默认不可见**（学生可自愿分享）。需在界面上明示 |
| 3 | T-Box 扩展由**谁审**？ | 「受控动态」的可信度 | 教师提议 + 教师自审（毕设阶段），但**必须过 C1–C3 自动校验**。若能找到第二位老师，做双人审更有说服力 |
| 4 | 教材版本以**第 8 版**还是**第 7 版**为准？ | 与课件（第 7 版）的错配 | 建议以第 8 版为准（更新且导师刚提供），课件标注 edition 字段，先修拓扑按第 8 版建 |

---

## 四、开题报告需要改什么

> 现版开题报告 v1 已发送导师。按本次沟通，需做**结构性修改**而非文字润色。

| # | 位置 | 现版写法 | 改为 | 优先级 |
|---|---|---|---|---|
| 1 | 主要研究内容（3） | 五模块：文档管理/知识抽取/本体生成/本体可视化/知识问答 | 五模块不变，但**补充「双端角色体系」**：说明系统分教师端与学生端，五模块按角色重组为 T1–T5 与 S1–S4 | **P0** |
| 2 | 新增小节 | 无 | **「本体动态性设计」**：明确 A-Box 动态 + T-Box 受控扩展的取舍，及为何选受控而非完全动态 | **P0** |
| 3 | 相关工作 | 无 Palantir | **补一段 Palantir Ontology 对比**（按 2.4 的写法，一段 + 一张表，只讲方法论） | **P0** |
| 4 | 系统设计 | 单用户实验通道 | 补**角色与权限设计**：`users.role`、双端路由、`require_teacher` 鉴权 | P1 |
| 5 | 实验设计 | 检索层 M0–M5 + 生成层 G0–G3 | 不变（这两层仍是核心），但**补一个应用层验证**：用「提问知识点分析」证明本体把自然语言提问变成了可分析的结构化数据 | P1 |
| 6 | 进度计划 | 六阶段 | 微调：Stage 3 从「5-Tab 工作台」扩为「双端工作台」，工作量 +3~5 天；可在中期后段完成 | P1 |
| 7 | 参考文献 | 10 篇 | 若 2.4 的 Palantir 对比要写实，需补 1–2 篇工业本体平台/动态本体的**学术**文献（不要引厂商白皮书）。可选：Noy & Klein 的本体演化论述、EvoPat 模式化演化 | P2 |

**修改后的论文骨架变化**：

```
第 2 章 相关工作        + Palantir Ontology 对比（方法论层面）
第 3 章 本体构建方法    + T-Box 受控动态扩展机制（新增小节）
第 4 章 检索与生成      不变
第 5 章 实验与评估      + 应用层验证（提问知识点分析）
第 6 章 系统实现        + 双端角色体系（原「五模块工作台」扩写）
```

---

## 五、推进计划（建议）

| 阶段 | 内容 | 依赖 | 预估 |
|---|---|---|---|
| **立即** | 按第四节改开题报告 v2（P0 三项：双端角色、动态性设计、Palantir 对比） | 无 | 1–2 天 |
| **第一批** | 角色体系改造：`users.role` 迁移 + 登录分流 + `require_teacher` + 双端路由骨架 | 无 | 1 天 |
| **第二批** | v2 语料入库（教材第 8 版核心章 + 释疑习题解答）；补教学大纲与在线资源 | 用户确认版本口径（3.6 问题 4） | 2–3 天 |
| **第三批** | 教师端 T1（本体构建台前端）+ T2（学生管理）+ T3（学情看板，含提问知识点分析） | 第一批 + 语料 | 4–5 天 |
| **第四批** | 学生端 S1–S4 前端（后端大多已就绪，主要是界面与权限） | 第一批 | 3–4 天 |
| **第五批** | T-Box 受控扩展（方案 B）：`tbox_extensions` 表 + 提议/审核 + C1–C3 校验 + 导出器动态读取 | 第一批 | 3–5 天 |
| **第六批** | 应用层验证实验（提问知识点分析跑出数据，供论文第 5 章） | 第二、三批 + 学生真实使用 | 持续 |

> **关键路径**：角色体系 → 教师端 T1/T3 → 学生端。T-Box 扩展可并行，但建议
> 放在教师端 T1 之后（共享审核交互）。
>
> **风险提示**：双端改造会把系统从「单用户实验通道」推向「多用户产品」，
> 数据隔离（学生文档私有、班级聚合）的工作量容易低估。建议先把权限模型定死
> （3.6 问题 1/2），再动前端。

---

## 附：本次沟通结论速记

| 导师意见 | 我的理解 | 落地位置 |
|---|---|---|
| 本体类型是否支持动态 | 要一个明确答案 + 差距分析 | 第一节 |
| 与 Palantir Ontology 对比如何 | 要对比，但应是方法论对比不是功能攀比 | 第二节 |
| 开题报告要做修改 | 结构性修改，不是润色 | 第四节 |
| 写出教师端、学生端功能 | 按登录账号区分；教师构建本体/管学生/看错题与提问知识点；学生做作业/传资料/知识问答 | 第三节 |


---

## 附录 A · 出处索引（含代码行号，按 commit 106cbdf 钉定）

> 行号随代码演进而漂移。若对不上，用符号名重新定位：grep -n '<符号名>' <路径>。

### A.1 需改动的既有位置

| 改造点 | 文件 | 行号 | 符号 / 现状 |
|---|---|---|---|
| User 模型加 role | backend/app/db/database.py | **121** | class User(Base)，现有 id/username/email/password_hash/created_at/is_active，无 role |
| 教师鉴权依赖 | backend/app/utils/auth.py | — | 同文件已有 get_current_user；需新增 require_teacher / require_student |
| netqa 实验开关 | backend/app/config.py | **16** | experimental_netqa_enabled: bool = False |
| 实验模型注册 | backend/app/db/bootstrap.py | **68** | _register_experimental_models()，仅在该开关为真时注册 exp_netqa_* |
| 概念索引失效钩子 | backend/app/experimental/netqa/concept_index.py | **61** | invalidate_concept_index()，审核后需调用 |

### A.2 T-Box 硬编码位置（议题一「静态」的证据）

| 硬编码项 | 文件 | 行号 |
|---|---|---|
| 5 个 OWL 顶层类 | backend/app/experimental/netqa/owl_exporter.py | **51**（CONCEPT_CLASSES） |
| 6 个对象属性映射 | backend/app/experimental/netqa/owl_exporter.py | **110**（RELATION_TO_PROPERTY） |
| 抽取侧 5 类白名单 | backend/app/experimental/netqa/llm_extractor.py | **31**（CONCEPT_TYPES） |
| 抽取侧 5 种关系白名单 | backend/app/experimental/netqa/llm_extractor.py | **40**（RELATION_TYPES） |

### A.3 已就绪可复用的接口（双端改造的地基）

| 能力 | 路由 | 实现位置（router → service） |
|---|---|---|
| 文档列表 + 五类统计 | GET /api/experimental/netqa/documents | router.py:523 → service.py:66 list_documents / :136 summarize_by_source |
| 文档删除（v1 拒删） | DELETE /api/experimental/netqa/documents/{id} | router.py:535 → service.py:180 delete_document |
| pending 审核队列 | GET /api/experimental/netqa/relations/pending | router.py:547 → service.py:213 list_pending_relations |
| 审核统计 | GET /api/experimental/netqa/relations/review-stats | router.py:565 → service.py:380 get_review_stats |
| 一键终审三态 | PATCH /api/experimental/netqa/relations/{id}/review | router.py:572 → service.py:328 review_relation |
| 本体质检报告 | GET /api/experimental/netqa/ontology/report | router.py:597 → service.py:457 build_ontology_report |
| OWL/TTL 导出 | GET /api/experimental/netqa/ontology/export | router.py:604 → service.py:527 export_ontology_files |
| Neo4j 同步 | POST /api/experimental/netqa/ontology/sync-neo4j | router.py:623 → service.py:559 sync_ontology_to_neo4j |
| 图库规模 | GET /api/experimental/netqa/neo4j/stats | router.py:637 |
| 知识问答（含 llm_only） | POST /api/experimental/netqa/ask | router.py:195 |
| 语料统计 | GET /api/experimental/netqa/status | router.py:151 |
| 本体子图可视化 | GET /api/experimental/netqa/ontology/subgraph | router.py:405 |
| 学生错题（仅本人） | GET /api/quiz/wrong-questions | backend/app/api/quiz.py:128 |
| 学情-错题分析（仅本人） | GET /api/analysis/wrong | backend/app/api/analysis.py:32 |
| 学情-知识点（仅本人） | GET /api/analysis/knowledge | backend/app/api/analysis.py:40 |
| 学情-进度（仅本人） | GET /api/analysis/progress | backend/app/api/analysis.py:49 |

### A.4 需 API 化的现有 CLI

| 脚本 | 位置 | 双端中的归属 |
|---|---|---|
| 多源入库 | backend/scripts/netqa_ingest.py → discover_source_files / async def main | T4 课程资源管理（拟 POST /api/teacher/ingest） |
| 检索消融评测 | backend/scripts/netqa_eval.py → evaluate_model / main | 论文实验，不上双端界面 |

### A.5 双端改造要新建的文件

| 文件 | 用途 |
|---|---|
| backend/alembic/versions/xxxx_users_add_role.py | users 加 role / student_no / class_name |
| backend/alembic/versions/xxxx_tbox_extensions.py | T-Box 受控扩展表（方案 B） |
| backend/app/api/teacher.py | 教师端新增接口（T1-T5 中标注需新增的部分） |
| backend/app/api/student.py | 学生端新增接口（S1-S4 中标注需新增的部分） |
| frontend/src/views/teacher/* | 教师端 5 模块页面 |
| frontend/src/views/student/* | 学生端 4 模块页面 |

---

## 附录 B · 各改造项的出处标注

> 第三节与第四节的每条改动都可在此找到确切位置。路径相对 `backend/`。

### B.1 对应 3.2 账号与角色体系

| 改造点 | 出处 |
|---|---|
| users 加三列 | `app/db/database.py:121`（class User） |
| 登录响应加 role | `app/api/auth.py` 登录端点（同文件 create_access_token 调用处） |
| require_teacher 依赖 | `app/utils/auth.py`（get_current_user 同文件新增） |

### B.2 对应 3.3 教师端 T1 本体构建与治理台

| 功能 | 现状出处 |
|---|---|
| 候选关系审核队列 | `experimental/netqa/router.py:547` → `service.py:213` |
| 一键终审三态 | `router.py:572` → `service.py:328` |
| 本体健康看板 | `router.py:597` → `service.py:457` |
| 导出 OWL/TTL | `router.py:604` → `service.py:527` |
| 同步 Neo4j | `router.py:623` → `service.py:559` |
| T-Box 扩展提议 | **需新增**；硬编码位置见 A.2（owl_exporter.py:51/110、llm_extractor.py:31/40） |
| 概念管理 | `service.py:407` load_ontology_from_db 已能读 concepts；concepts 缺审核字段需加 |
| 快照与回滚 | **需新增** |

### B.3 对应 3.3 教师端 T2-T5

| 功能 | 现状出处 |
|---|---|
| T2 学生管理 | **需新增**（database.py:121 加 role 是前提） |
| T2 班级进度总览 | `api/analysis.py:49` /progress（现仅本人，需教师视角聚合） |
| T3 班级错题看板 | `api/quiz.py:128` /wrong-questions（现仅本人，需跨学生聚合） |
| T3 知识点掌握度 | `api/analysis.py:40` /knowledge（现仅本人，需班级聚合） |
| T3 提问知识点分析 | **需新增**（依赖 chat 消息表 + concept_index.py 实体链接） |
| T4 文档上传/删除 | `netqa/router.py:523/535` → `service.py:66/180` |
| T4 触发入库 | **需新增**；CLI 在 `scripts/netqa_ingest.py`（见 A.4） |
| T5 生成测验 | `api/quiz.py` /generate |
| T5 提交统计 | `api/quiz.py` /result-history（现仅本人） |

### B.4 对应 3.4 学生端 S1-S4

| 功能 | 现状出处 |
|---|---|
| S1 课程知识问答 | `api/chat.py` /ask |
| S1 本体引导问答 | `netqa/router.py:195` /ask |
| S1 纯 LLM 对比 | `netqa/router.py:195` 同函数 llm_only 参数 |
| S2 浏览课程文档 | `netqa/router.py:523` → `service.py:66` |
| S2 上传自己的资料 | `api/document.py` /upload（需定私有/共享，见 3.6） |
| S3 完成作业 | `api/quiz.py` /submit |
| S3 错题与解析 | `api/quiz.py:128` /wrong-questions |
| S3 我的进度 | `api/analysis.py:49` /progress |
| S4 笔记 | `api/notes.py` |
| S4 提问记录 | `api/chat.py` 会话历史（需按知识点归类） |

### B.5 对应第四节 开题报告修改点的代码依据

| 开题修改点 | 依据出处 |
|---|---|
| 双端角色体系 | `app/db/database.py:121`（无 role 字段，需新增） |
| 本体动态性设计 | A.2 四处硬编码 + `concept_index.py:61` 失效机制 + `service.py:328` 审核三态 |
| Palantir 对比 | 无代码改动，纯第 2 章文字 |
| 权限设计 | `app/utils/auth.py` get_current_user + 新增 require_teacher |
| 应用层验证（提问知识点分析） | 需新增，依赖 `api/chat.py` 消息表 + `concept_index.py` 实体链接 |


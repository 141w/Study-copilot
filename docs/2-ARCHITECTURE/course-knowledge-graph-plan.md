# 课程知识图谱落地技术方案（产品侧）

| | |
|---|---|
| 状态 | **v1.1 已实施**（2026-11-03 后端 + 前端落地，29+7+2 测试全绿；本文保留为设计依据，实现差异见 §11） |
| 日期 | 2026-11-03 |
| 参考 | [ontology-integration-plan.md](ontology-integration-plan.md)（插入点 A/B 的产品侧细化）、`05-ONTOLOGY-CONSTRUCTION-SPEC.md`、`02-ENGINEERING-IMPLEMENTATION.md` §6 |
| 关联 | 教学实验演示页（`/experimental/netqa`，exp_ 隔离通道）、课程空间（`CourseDetailView.vue`） |
| 范围 | 后端产品表 + 异步任务 + API；前端独立页面 `/courses/:id/kg`；**v1 不接检索增强**（列为范围③，见 §9） |

> 证据分级：**【实测】**= 有归档可复现；**【规划】**= 本方案设定、尚未实施；**【待定】**= 实施时需先验证再落笔。

---

## 1. 背景与问题

### 1.1 为什么现在做

毕业设计的消融实验（M0~M5）已收官并冻结（`netqa_eval_v1/results.json`，实测六组数据），结论明确：**在图结构同样用于扩展上下文时，教学方向约束 + 预算封顶优于无向扩展**（M5 vs M2：nDCG@10 +0.0922 且 Token 反降 3.5%；M2 的 nDCG 0.3915 反而低于纯向量基线 M0 的 0.5427）。

但该结论目前只存在于**隔离的实验通道**（`exp_netqa_*` 表 + 脚本灌入的冻结语料）中：产品主链路（上传 → 解析 → 分块 → 向量化 → RAG 问答）**没有任何图谱能力**。实验结果已冻结，落地产品不影响论文数据；而「验证过的结论变成产品功能」正是毕设从"能做研究"到"能落地系统"的关键一跃。

### 1.2 产品现状与缺口

| 链路 | 现状 | 证据 |
|---|---|---|
| 上传 → 解析 → 分块 → 向量化 → RAG 问答 | **已有** | `document_service.py` + `ChatView.vue`【实测】 |
| 切片级 0-LLM 概念标注 | 算法已有（`annotate_chunks()` 纯函数，不依赖任何表） | `experimental/netqa/ontology.py:594`【实测】 |
| 课程级图谱构建（含 Kahn 防环 / 传递约简 / CQ） | 算法已有，编排在实验脚本里 | `netqa_ontology_build.py`【实测】 |
| 产品侧本体表 | **不存在**（alembic 中仅 `exp_` 三表迁移） | `c5d6e7f8a9b0`【实测】 |
| 异步建图任务 | **不存在**（`task_worker` 派发链无此类型） | `task_worker.py:134-155`【实测】 |
| 图谱可视化 | 组件已有（`OntologySubgraphCard` / `AblationChart`） | 11-03 刚落成【实测】 |
| 领域词表 | 已有但**仅覆盖《计算机网络》**（523 概念） | `data/seed_concepts.json`（66 KB / 523 条）【实测】 |

**缺口归纳为三件新工作**：产品表 migration、`course_ontology_build` 异步任务、独立页面。其余全部复用。

---

## 2. 总体设计

### 2.1 架构图

```
产品上传链路（已有，不改）
  文档 → document_service 解析/分块 → document_chunks（已有）
                                              │
                              ┌───────────────┘
                              ▼
              ① 用户点击「构建图谱」（课程知识图谱页）
                  POST /api/courses/{id}/ontology/build
                              │  创建 async_task(task_type=course_ontology_build)
                              ▼
              ② task_worker 认领（timeout 1800s，进度分段上报）
                  ├─ 读该课程全部 document_chunks
                  ├─ 字段映射 → annotate_chunks()（0-LLM，复用）
                  ├─ 写 ontology_chunk_concepts
                  ├─ 关系挖掘（build_*_candidates，复用）+ merge/adjudicate
                  ├─ 图质量护栏（find_cycles/break_cycles/transitive_reduce，复用）
                  ├─ 写 ontology_concepts / ontology_relations
                  └─ evaluate_cqs()（复用）→ 结果写 task.result
                              │
                              ▼
              ③ 独立页面 /courses/:id/kg
                  顶栏指标（概念/关系/标注覆盖/CQ）+ 子图探查（复用 OntologySubgraphCard）
                  + 概念/关系列表 + CQ 报告 + 空态提示
```

### 2.2 与 exp_ 实验通道的边界声明（硬约束）

| 维度 | exp_ 实验通道 | 产品通道（本方案） |
|---|---|---|
| 表 | `exp_netqa_concepts/relations/chunk_concepts` | `ontology_concepts/relations/chunk_concepts`（新） |
| 语料 | 冻结（脚本灌入，`USER_ID="netqa_corpus"`） | 用户课程文档（可变，用户可随时重建） |
| 租户 | 无（单账号） | `user_id` + `course_space_id` 隔离 |
| 开关 | `EXPERIMENTAL_NETQA_ENABLED`（默认关） | 按课程显式触发构建（无全局开关） |
| 检索 | 六档消融 + 演示页 | **v1 不接检索**，图谱只读展示与探查 |
| 论文数据 | `netqa_eval_v1/results.json` 唯一真源 | 不产生、不修改任何评测产物 |

**三条铁律**：
1. 产品链路**不写** `exp_` 表，实验链路**不读**产品表；
2. 产品链路**不生成**、不改动论文评测产物；
3. 两侧共用 `ontology.py` 算法与 `seed_concepts.json` 词表，但**不复制代码**——算法保持纯函数，两侧各自编排（薄竖井原则，与实验通道一脉相承）。

### 2.3 共享资产（复用清单）

| 资产 | 位置 | 复用方式 |
|---|---|---|
| 概念标注 | `ontology.py:annotate_chunks()` | 纯函数直接调用，输入做字段映射（§4.2） |
| 词表与索引 | `seed_concepts.json` + `ConceptIndex.from_concepts()` | 直接加载；`lru_cache` 已在 `retrieval.py` 示范 |
| 关系挖掘 | `build_prerequisite_candidates` 等 5 个 builder + `merge_relations` | 直接调用 |
| 图质量护栏 | `find_cycles`/`break_cycles`/`transitive_reduce`/`adjudicate_relations` | 直接调用 |
| CQ 验证 | `evaluate_cqs()` | 直接调用，输出进 task.result |
| 子图可视化 | `OntologySubgraphCard.vue` + `/ontology/subgraph` 逻辑 | 组件复用；API 按产品表复刻一份 |

---

## 3. 数据库设计（产品表 DDL）

### 3.1 三张表（与 exp_ 同构 + 租户隔离）

```sql
-- ① 课程教学本体概念表（按课程实例化）
CREATE TABLE IF NOT EXISTS ontology_concepts (
    course_space_id VARCHAR(36)  NOT NULL,
    user_id         VARCHAR(36)  NOT NULL,
    lexicon_id      VARCHAR(64)  NOT NULL,   -- 词表概念 id，如 NET_CON_Architecture
    name            VARCHAR(128) NOT NULL,
    concept_type    VARCHAR(32)  NOT NULL,   -- CONCEPT/ALGORITHM/HARDWARE/DATASTRUCTURE/STATE
    aliases         JSONB        NOT NULL DEFAULT '[]'::jsonb,
    description     TEXT,
    chunk_count     INTEGER      NOT NULL DEFAULT 0,  -- 该课程内命中切片数
    created_at      TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now(),
    PRIMARY KEY (course_space_id, lexicon_id)
);
CREATE INDEX IF NOT EXISTS ix_ontology_concepts_user  ON ontology_concepts (user_id);
CREATE INDEX IF NOT EXISTS ix_ontology_concepts_type  ON ontology_concepts (concept_type);

-- ② 课程教学本体关系表（source/target 直接用 lexicon_id，无 ID 映射层）
CREATE TABLE IF NOT EXISTS ontology_relations (
    course_space_id     VARCHAR(36) NOT NULL,
    user_id             VARCHAR(36) NOT NULL,
    source_id           VARCHAR(64) NOT NULL,   -- lexicon_id
    target_id           VARCHAR(64) NOT NULL,   -- lexicon_id
    relation_type       VARCHAR(32) NOT NULL,   -- PrerequisiteOf/ContrastsWith/PartOf/ImplementedBy/Solves
    strength            VARCHAR(16) NOT NULL DEFAULT 'weak',
    status              VARCHAR(16) NOT NULL DEFAULT 'pending',  -- active 才可参与后续检索
    confidence          DOUBLE PRECISION NOT NULL DEFAULT 0,
    signal              VARCHAR(96) NOT NULL DEFAULT '',
    evidence_chunk_ids  JSONB       NOT NULL DEFAULT '[]'::jsonb,
    created_at          TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now(),
    PRIMARY KEY (course_space_id, source_id, target_id, relation_type)
);
CREATE INDEX IF NOT EXISTS ix_ontology_relations_user   ON ontology_relations (user_id);
CREATE INDEX IF NOT EXISTS ix_ontology_relations_source ON ontology_relations (source_id);
CREATE INDEX IF NOT EXISTS ix_ontology_relations_target ON ontology_relations (target_id);
CREATE INDEX IF NOT EXISTS ix_ontology_relations_type   ON ontology_relations (relation_type);
CREATE INDEX IF NOT EXISTS ix_ontology_relations_status ON ontology_relations (status);

-- ③ 课程切片概念标注表（chunk_id 为 document_chunks.id，全局唯一）
CREATE TABLE IF NOT EXISTS ontology_chunk_concepts (
    course_space_id VARCHAR(36) NOT NULL,
    chunk_id        VARCHAR(36) NOT NULL,      -- document_chunks.id
    lexicon_id      VARCHAR(64) NOT NULL,
    occurrences     INTEGER     NOT NULL DEFAULT 1,
    weight          DOUBLE PRECISION NOT NULL DEFAULT 0,
    PRIMARY KEY (chunk_id, lexicon_id)
);
CREATE INDEX IF NOT EXISTS ix_ontology_chunk_concepts_course  ON ontology_chunk_concepts (course_space_id, lexicon_id);
```

### 3.2 设计决策（含不采用的方案）

| 决策 | 理由 |
|---|---|
| **概念身份用 `lexicon_id`，不引入 UUID 代理键** | 算法输出的关系/标注本就以词表 id 为键；用 UUID 需要双向映射层，纯增复杂度。与 exp_ 表结构保持 1:1，评审时可直接对照 |
| **不加外键约束** | 与 exp_ 三表一致（无 FK，靠唯一约束 + 索引）；清理走显式 DELETE，避免级联的隐式成本 |
| **`chunk_count` 冗余在概念表** | 顶栏指标与概念列表要按命中数排序，避免每次聚合查询 |
| **`status` 默认 pending，active 才"可用"** | 与实验通道同语义：低置信边隔离，不参与后续检索（v1 不接检索，但字段先立住，范围③直接复用） |
| 不采用：概念表做全局共享、仅关系按课程隔离 | 概念表含 `chunk_count`（课程内统计），共享会导致串味；按课程实例化语义最干净 |

### 3.3 清理与悬垂

- **幂等重建**：构建任务开始先按 `course_space_id` DELETE 三张表再写（与 `netqa_ontology_build.py` 同模式）；
- **文档删除**：`document_service.delete_document` 中连带删除该文档 chunk 的标注行（`chunk_id` 维度），并**标记该课程图谱为 stale**（v1 简化：删除后页面提示"图谱可能过期，建议重建"）；
- **课程删除**：连带 DELETE 该课程三张表；
- **账号删除**：`user_id` 维度清理（既有账号注销流程里加一步）。

---

## 4. 后端设计

### 4.1 异步任务流程 `course_ontology_build`

```
POST /api/courses/{course_id}/ontology/build
  → 校验课程归属（course_spaces.user_id == current_user，越权 404）
  → task_service.create_task(task_type="course_ontology_build", metadata={course_space_id})
  → 返回 task_id（前端轮询既有任务进度）

task_worker._execute_job 新增分支（L154 else 之前插入）：
  elif job.task_type == "course_ontology_build":
      timeout = 1800                      # 跨文档重型计算，对齐 plan §5.2 建议值
      result = await asyncio.wait_for(_run_course_ontology_build(job, db), timeout=timeout)

_run_course_ontology_build 分段上报进度：
  0.05  载入课程文档 chunks（JOIN documents WHERE course_space_id AND deleted_at IS NULL）
  0.10  字段映射（§4.2）+ ConceptIndex 载入（lru_cache）
  0.30  annotate_chunks() → DELETE 旧标注 → 写 ontology_chunk_concepts
  0.60  关系挖掘（§4.3 信号矩阵）→ merge_relations
  0.80  图质量护栏：find_cycles → break_cycles → transitive_reduce → adjudicate_relations
        写 ontology_concepts（含 chunk_count）/ ontology_relations
  0.95  evaluate_cqs() → cq 报告
  1.00  task.result = {concepts, relations, active, pending, annotated_chunks, coverage, cq}
```

看门狗与失败路径复用既有机制（`task_worker.py:159-192`）：超时转 failed + 定制文案「课程图谱构建超时（超过 1800s），常见原因：课程文档过多」。

### 4.2 标注输入映射（产品 chunk → 算法输入）

`annotate_chunks` 需要的字段与产品 `document_chunks` 的对应关系：

| 算法字段 | 产品来源 | 说明 |
|---|---|---|
| `id` | `document_chunks.id` | 直接取 |
| `content` | `document_chunks.content` | 直接取 |
| `unit_title` | `context_header`（面包屑）**或** `chunk_metadata` 中的标题字段 | 【待定】实施时先跑 10 个 chunk 抽样看哪个字段有标题语义；影响标注的 title boost 权重 |
| `section_path` | `context_header` / `chunk_metadata` | 【待定】决定 `_chapter_index()`（章节时序信号）能否生效 |
| `unit_ordinal` | `chunk_index` | 层序信号 `layer_stack` 的输入 |

> 映射是本方案唯一需要现场验证的环节（预计 0.5 天）。若产品 chunk 确实不带章节语义，`chapter_order_jaccard`/`layer_stack` 两个信号强度会弱于实验侧——**这一点必须写进限制说明（§6），不得掩盖**。

### 4.3 关系信号可用性矩阵

| 信号（实验侧 582 边的来源） | 产品侧可用性 | 说明 |
|---|---|---|
| `curated_prerequisite` / `curated_mapping` | ✅ 可用 | 人工校准对，无外部依赖 |
| `part_of` / `implemented_by` / `problem_solution` | ✅ 可用 | 常量候选对 + chunk 证据 |
| `definition_phrase` | ✅ 可用 | 定义句式正则，吃 chunk 文本 |
| `layer_stack` | ⚠️ 依赖 §4.2 映射 | 需要 `unit_ordinal`；用 `chunk_index` 近似 |
| `chapter_order_jaccard` | ⚠️ 依赖 §4.2 映射 | 需要 `section_path`；缺失则该信号大幅减少 |
| `exam_contrast` | ❌ **不可用** | 依赖 408 考题证据；产品侧无题库。`ContrastsWith` 24 条 curated 对仍会建（signal=`curated_pair`、weak），但无真题证据加成 |

### 4.4 API 端点（新增，全部挂在 `/api/courses/{id}/ontology` 下）

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/build` | 触发构建（幂等：重复点击 = 重建），返回 task_id |
| GET | `/` | 图谱总览：指标（概念/关系/active/pending/标注覆盖）+ CQ 汇总；无图谱时 404 + 空态标记 |
| GET | `/concepts` | 概念列表（按 chunk_count 排序，支持 type 过滤与名称搜索，分页） |
| GET | `/relations` | 关系列表（type/status 过滤，分页） |
| GET | `/subgraph?concepts=&hops=2` | 局部子图（逻辑复刻实验通道 `/ontology/subgraph`：BFS + 角色标注 + 截断优先级，读产品表） |

权限：所有端点先校验 `course_spaces.user_id == current_user`（复用课程空间既有归属校验模式）。

---

## 5. 前端设计

### 5.1 信息架构

```
课程空间（已有）
  ├─ CourseListView.vue        课程列表（已有）
  └─ CourseDetailView.vue      课程详情（已有：大纲/文档/笔记 三 tab）
        └─ 新增入口：「知识图谱」tab 或头部按钮 → 跳独立页

新增独立页面：/courses/:id/kg  「课程知识图谱」
```

**为什么是独立页面而不是 tab**：图谱画布需要大面积（子图卡在演示页已占 300px 高，tab 内展不开）；答辩时「课程知识图谱」作为独立功能点比藏在 tab 里更醒目；与文档管理职责不同，独立演进。

### 5.2 页面原型（`CourseKgView.vue`）

```
┌────────────────────────────────────────────────────────┐
│ 返回课程详情    《课程名》· 知识图谱        [构建/重建图谱] │
├────────────────────────────────────────────────────────┤
│ 顶栏指标卡（与 NetQAView 同构，读 GET /ontology）        │
│  [概念数]  [关系数 active/pending]  [标注覆盖率]  [CQ n/20]│
│  构建中：进度条 + 阶段文案（复用 TaskPanel 模式）          │
├────────────────────────────────────────────────────────┤
│ 【本体拓扑子图】OntologySubgraphCard 复用                 │
│   支持输入任意概念名做局部探查（1-2 跳）                   │
├────────────────────────────────────────────────────────┤
│ Tabs: 概念列表（可搜索/按类型过滤）                        │
│       关系列表（按类型/状态过滤）                          │
│       CQ 验证报告（20 项，复用 cq_report 渲染）            │
├────────────────────────────────────────────────────────┤
│ 空态（未构建）：引导按钮 + 预计耗时说明                     │
│ 空态（非网络课程）：⚠ 当前内置《计算机网络》领域词表，      │
│   其他课程标注结果可能为空（见 §6 限制说明）                │
└────────────────────────────────────────────────────────┘
```

### 5.3 组件复用清单

| 组件 | 来源 | 改动 |
|---|---|---|
| `OntologySubgraphCard.vue` | 11-03 刚落成 | 无（props 形态已对齐：concepts/mode/hops） |
| 顶栏指标卡 + 空态/错误态 | `NetQAView.vue` 模式 | 复制模式不复制代码（抽 `netqa-metrics` 共享片段可选） |
| 任务进度展示 | `TaskPanel.vue` 模式 | 复用轮询逻辑 |
| CQ 报告 | 新写（~80 行） | 读 `task.result.cq` |

路由注册：`router/index.ts` 加 `{ path: '/courses/:id/kg', component: () => import('../views/CourseKgView.vue'), meta: { requiresAuth: true } }`（懒加载，与既有风格一致）。

---

## 6. 限制说明（必须如实写入页面与论文）

1. **词表仅覆盖《计算机网络》**（523 概念，`NET_*` id）。用户上传其他课程文档时，标注结果为空或极稀疏，图谱建不出来或不完整。**页面必须明示**，不得静默显示空图。通用自动抽词（0-LLM 新词发现）是另一个课题，列为未来工作。
2. **关系信号在产品侧退化**：`exam_contrast`（真题证据）不可用；`chapter_order_jaccard`/`layer_stack` 依赖 §4.2 映射结果，可能弱于实验侧。因此**产品侧图谱的边规模与 active 比例会低于论文实验的 582/225**，这是预期而非缺陷。
3. **v1 图谱"可见不可用"于问答**：不接入 RAG 检索（范围③）。页面与论文均不得表述为"图谱已增强产品问答"。
4. **标注算法的固有局限延续**：0-LLM 词表匹配对同义词与上下文消歧弱（实验侧已用消歧规则部分缓解），产品侧同样存在。
5. **图谱随文档变更过期**：文档增删后需手动重建（页面提示 stale），无增量更新。

---

## 7. 验收标准

| # | 标准 | 验证方式 |
|---|---|---|
| A1 | 对已关联《计算机网络》课件的课程构建图谱，概念/标注/CQ 数字与**同语料直接跑实验脚本**一致 | 对拍测试：同一批 chunk 分别走产品链路与 `netqa_ontology_build` 的标注段，比对 `ontology_chunk_concepts` 行数与权重分布 |
| A2 | `exp_` 三表与论文评测产物**零改动** | 建图前后对 `exp_netqa_*` 行数 + `results.json` 哈希比对 |
| A3 | 多租户隔离：用户 A 调用户 B 的课程图谱 API 得 404 | API 测试 |
| A4 | 非网络课程构建成功但概念数≈0，页面给出明确空态提示，不报错 | 前端用例 |
| A5 | 重复点「构建」= 幂等重建，无重复行、无悬垂标注 | 唯一约束 + 重建后行数核对 |
| A6 | 删文档/删课程后图谱数据级联清理，无悬垂 | 集成测试 |
| A7 | 回归：既有 pytest 全绿（覆盖率门禁 ≥65%）、前端全量绿、`vue-tsc` 0 错、build 成功 | CI 门禁 |
| A8 | 构建进度分段可见，超时走 failed + 定制文案 | 任务单测 |

---

## 8. 测试计划

**后端**（`backend/tests/`）：
- `test_course_ontology_migration.py`：upgrade/downgrade 可逆，三表结构与唯一约束生效；
- `test_course_ontology_annotate_mapping.py`：产品 chunk → 标注输入的字段映射（含 `context_header` 缺失时的降级）；
- `test_course_ontology_build_task.py`：fixture 造课程 + chunk → 跑 handler → 断言三表落库、进度上报、幂等重建、CQ 输出；
- `test_course_ontology_api.py`：build 触发与越权 404、总览/列表/subgraph 查询、未构建时 404；
- `test_course_ontology_parity.py`（对拍，A1）：同语料产品链路 vs 实验链路标注一致。

**前端**（`frontend/tests/views/CourseKgView.test.js`）：
- 空态（未构建 / 非网络课程 / 接口失败）三态渲染；
- 有数据时顶栏指标、概念/关系列表、CQ 报告渲染；
- 「构建图谱」按钮触发 POST 并轮询进度；
- 子图卡复用（已有测试覆盖，不重复）。

**门禁**：`pytest` 全量 + 覆盖率 ≥65%、`vitest run` 全量、`vue-tsc --noEmit`、`vite build`、`ruff`/`mypy`（与既有 CI 一致）。

---

## 9. 实施步骤与工作量

| 步骤 | 内容 | 工作量 |
|---|---|---|
| S0 | §4.2 字段映射抽样验证（10 个产品 chunk） | 0.5 天 |
| S1 | migration + ORM 模型（`database.py` 加三模型，与 exp_ 模型同构） | 0.5 天 |
| S2 | `course_ontology_service.py`（编排：映射→标注→建图→护栏→CQ）+ `_run_course_ontology_build` 接线 `task_worker` | 1 天 |
| S3 | API 五个端点 + 越权校验 + 测试 | 0.5 天 |
| S4 | `CourseKgView.vue` + 路由 + `CourseDetailView` 入口 + 测试 | 1 天 |
| **合计** | | **≈3.5 天** |

**范围③（检索增强，不在本方案内，列为后续）**：把 `retrieval.py` 的 scaffold/contrast + 70/30 预算移植进产品检索路径，`ChatView` 加「课程图谱增强」开关（默认关）。预计 +1.5~2 天。建议在 S4 完成、答辩准备间隙评估，**不得挤占开题文书时间**（距 11-10 任务书截止的时间敏感项优先）。

---

## 10. 风险

| 风险 | 影响 | 缓解 |
|---|---|---|
| §4.2 映射后章节语义丢失 | `chapter_order_jaccard`/`layer_stack` 信号减弱，产品图谱边数低于论文 | S0 先验证；如实写进 §6 限制，不掩盖 |
| 词表领域特异性 | 非网络课程建不出图 | 页面明示 + 论文限制说明；通用抽词列未来工作 |
| 多租户数据隔离出错 | 越权可见他人图谱 | API 层统一归属校验 + A3 测试 |
| 建图耗时超出预期 | 大课程 1800s 超时 | 进度分段上报；超时走既有 failed 路径；页面提示文档量建议 |
| 与并行会话改同一批文件（`task_worker.py`/`database.py`/`router/index.ts`） | 合并冲突 | 实施时先 `git status` 归因，按路径分批提交（沿用 11-03 做法） |

---

## 11. 实施记录（2026-11-03，v1.1）

**落地文件**：迁移 `0f1e2d3c4b5a_course_ontology.py`（四表，单 head，挂在 exp_ 迁移之后）；`app/services/course_ontology_service.py`（编排）；`app/api/course_ontology.py`（五端点）；`task_worker.py` 派发 + 看门狗 + 闸门释放；`frontend/src/views/CourseKgView.vue` + 路由 + 课程详情入口。

**门禁**：后端全量 **980 passed / 1 skipped**（含新增对拍 2 例）、前端 **507 passed / 68 文件**、`vue-tsc` 0 错、`vite build` 成功、`ruff` 本功能文件全清、`mypy app` 新模块零错（唯一报错为本地环境缺 `types-PyYAML` 桩，该桩在 pyproject dev 依赖与 uv.lock 中，CI 具备）。

**真数据验证**（2026-11-03，本地 PG）：
- **A1 对拍**：2,820 个 exp_ 切片走产品标注函数 → 11,550 条，与实验落库 `exp_netqa_chunk_concepts` **键集合一致、权重零偏差**；该性质已固化为 `test_course_ontology_parity.py`（fixture 对拍，CI 可跑）。
- **端到端**：真实课程（1,296 就绪切片）跑完整构建，五段进度上报正常，产出 21 概念 / 11 关系 / 412 标注切片 / CQ 0/20（非网络内容，如实呈现）；验证数据已清理，四表归零，`exp_` 三表 523/582/11,550 未动。

**实现相对方案的修正（均已文档化于代码 docstring）**：
1. 取数改走 `course_service.get_course_documents` 双源——方案的单源 `WHERE course_space_id` 会漏掉 `/courses/generate` 只写 `description.source_doc_ids` 的课程；
2. 排除 `is_parent` 与 `index_status != ready` 切片，与检索路径同口径；
3. 概念集收敛为「至少命中 1 个切片」，非网络课程不再灌入 523 概念 + 582 条无关边；
4. 「算完再单事务换图」取代方案的「先删后算」——超时/失败不清空用户已有图谱；
5. `ontology_chunk_concepts` 主键加 `course_space_id`（同一课件被两门课程引用会撞主键）并以 FK CASCADE 替代服务层钩子；
6. 新增 `ontology_builds` 表承载运行记录 / 并发闸门（PG 部分唯一索引）/ `doc_set_hash` 过期判定；
7. 未构建时总览返回 `200 + built=false` 而非方案的 404（避免全局 axios 拦截器弹 toast）。

**范围③未做**：图谱暂不接产品 RAG 检索（v1 只读展示与探查），列入后续。

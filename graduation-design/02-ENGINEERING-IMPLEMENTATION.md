# 工程落地实施技术方案：Study-Copilot 架构演进与核心实现

| 模块 | 实施规范与标准 |
|---|---|
| **工程底座** | Study-Copilot (FastAPI + SQLAlchemy 2.0 Async + PostgreSQL 16/pgvector) |
| **设计原则** | 零破坏性 (Zero Breaking Changes)、渐进式演进、默认关闭防线、租户物理隔离 |
| **核心插入点** | 切块与向量化之间 0-LLM 标注、异步后台建图任务、双轨 RRF 混合检索先修回溯 |
| **证据分级** | 【实测】= 有归档可复现；【规划】= 毕设方案设定、尚未实施；【待定】= 已提出但无数值 |
| **文档定位** | 面向系统研发、代码评审、数据库迁移与系统上线的工程落地技术规格说明书 |

---

## 1. 系统架构演进与插入点全景图

```
学员上传教材 (PDF/PPT/DOCX)
    │
    ▼
1. 文档解析与自适应切块 (backend/app/services/document_service.py:206~256)
    ├─ profile_document 画像 -> select_chunking_chain 降级链 -> deduplicate_chunks (0.85 阈值)
    └─ 记录物理坐标与 context_header；【规划】网络课程语料目标产出约 2,200 个切片（thesis §5.1）
    │
    ▼ [★ 插入点 A: 0-LLM 概念注标阶段 (第 256 行至第 271 行之间)]
2. 计算机网络教学概念抽取与标注 (extract_net_concepts, 0-LLM jieba + 专有词典)
    ├─ 提取单块 <= 8 个概念对象，注入 chunk_metadata JSONB
    └─ 默认不拼入向量文本（避免基线波动），等待影子 A/B 验证
    │
    ▼
3. 向量持久化入库 (backend/app/core/pgvector_store.py:100 add_chunks)
    ├─ 768 维向量 (text2vec-base-chinese / 候选 BAAI/bge-base-zh-v1.5) 写入 document_chunks
    ├─ ix_document_chunks_metadata GIN 倒排索引加速概念预过滤
    └─ H-1 维度预检保证数据一致性
    │
    ├──────────────────────────────────────────┐
    ▼ (文档处理完成后异步触发)                 ▼ (问答即时检索)
4. 异步构建课程知识图谱                    5. 双轨混合检索与先修回溯
    (task_worker.py:149 通用 exp_ 扩展点)     (pgvector_store.py:263 search)
    ├─ 跨切片共现与章节自然时序                ├─ 单 SQL: 向量 <=> 与 zhparser 全文 ts_rank
    ├─ 生成 Prerequisite / Contrasts 边         ├─ RRF (k=60) 融合重排
    └─ 入库 ontology_concepts / relations     └─ 拓扑感知: 沿 Prerequisite DAG 向上回溯 1~2 级
                                               │
                                               ▼
                                           6. 阶梯式教学回答生成
                                               ├─ 70% 目标上下文 + 30% 先修支架
                                               └─ ContrastsWith 触发概念辨析对比矩阵
```

---

## 2. 数据库模式演进 (Alembic 迁移脚本)

### 2.1 课程教学本体数据表定义【实测·已全量落库】

> **实测进展（2026-10-31）**：本体表已通过 Alembic 迁移脚本 `c5d6e7f8a9b0_exp_netqa_ontology.py` 完成库表升级与落库，当前 PostgreSQL 库中已实存：`exp_netqa_concepts` (**523 行**)、`exp_netqa_relations` (**582 行**，含 225 条 active)、`exp_netqa_chunk_concepts` (**11,550 行**)。
在 PostgreSQL 中新增本体概念表与拓扑关系表，严格遵循多租户隔离约束：

```sql
-- 1. 计算机网络课程教学本体概念表
CREATE TABLE ontology_concepts (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    course_space_id VARCHAR(36) REFERENCES course_spaces(id) ON DELETE CASCADE,
    name VARCHAR(128) NOT NULL,              -- 概念中文名，如 '拥塞控制'
    canonical_name VARCHAR(128) NOT NULL,    -- 规范英文标识，如 'Congestion Control'
    concept_type VARCHAR(32) NOT NULL,       -- 'concept' | 'algorithm' | 'hardware' | 'datastructure' | 'state'
    chapter_index VARCHAR(32),               -- 归属教材章节，如 '3.2'
    importance_level INT DEFAULT 3,          -- 1~5 考点重要度权重
    occurrence_count INT DEFAULT 1,          -- 语料中出现频次
    status VARCHAR(16) DEFAULT 'active',     -- 状态：'active' | 'pending' | 'stale'
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT (NOW() AT TIME ZONE 'utc'),
    updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT (NOW() AT TIME ZONE 'utc')
);
CREATE INDEX ix_onto_concepts_user_course ON ontology_concepts(user_id, course_space_id);
CREATE INDEX ix_onto_concepts_name ON ontology_concepts(name);

-- 2. 计算机网络课程教学关系拓扑表
CREATE TABLE ontology_relations (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    course_space_id VARCHAR(36) REFERENCES course_spaces(id) ON DELETE CASCADE,
    source_concept_id VARCHAR(36) NOT NULL REFERENCES ontology_concepts(id) ON DELETE CASCADE,
    target_concept_id VARCHAR(36) NOT NULL REFERENCES ontology_concepts(id) ON DELETE CASCADE,
    relation_type VARCHAR(32) NOT NULL,      -- 'prerequisite' | 'contrasts' | 'part_of' | 'implemented_by' | 'solves'
    strength VARCHAR(16) DEFAULT 'strong',   -- 'strong' (DAG主干) | 'weak' (辅助背景知识)
    weight FLOAT DEFAULT 1.0,                -- 拓扑边权重
    confidence FLOAT DEFAULT 1.0,            -- 边置信度得分 (人工金标校准)
    evidence_chunk_ids JSONB DEFAULT '[]',   -- 支撑该关系的底层切片物理坐标溯源
    status VARCHAR(16) DEFAULT 'active',     -- 'active' | 'pending'（隔离状态）
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT (NOW() AT TIME ZONE 'utc'),
    updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT (NOW() AT TIME ZONE 'utc'),
    CONSTRAINT uq_onto_rel_edge UNIQUE (user_id, source_concept_id, target_concept_id, relation_type)
);
CREATE INDEX ix_onto_rel_source_type ON ontology_relations(source_concept_id, relation_type);
CREATE INDEX ix_onto_rel_target_type ON ontology_relations(target_concept_id, relation_type);
```

### 2.2 切片元数据预算与存储开销实测
单切片概念提取采用本地字典分词，严格控制每切片注入的概念上限：
- **上限约束**：单切片严格限制 `<= 8` 个核心概念对象；
- **开销实测**（基于 20,000 行生产切片数据基准实测）：
  - 5 条概念对象注入使 `pg_column_size(chunk_metadata)` 均值由 `142.7 B` 增加至 `682.7 B`（增量约 +540 B/行）；
  - GIN 倒排索引空间由 `2,952 kB` 增至 `3,720 kB`（增量约 +38 B/行）；
- **当前库内实测规模**（integration plan L123 / L459）：`document_chunks` **1804 行 / 23 条文档记录（原归档记为 16 文档）**，平均 `chunk_metadata` **0.75 kB**；表堆 `pg_relation_size` **9608 kB**、`ix_document_chunks_metadata` **3096 kB**；整表 `pg_total_relation_size` **1253 MB**（大字段在 TOAST）——**元数据是主堆上的小对象，膨胀只影响堆与 GIN，不影响 TOAST**；
- **按实测口径外推**（integration plan L178）：当前 1804 chunk 概念注入后堆增量约 **+1.0 MB**；10 万 chunk 约 +54 MB 堆、+3.8 MB GIN → 可接受，但**必须限制 top-N（建议 <= 8）**，否则线性放大。

---

## 3. 核心源码锚点与代码实施步骤

### 3.1 插入点 A：切片概念注标 (0-LLM 本地提取)
- **所在文件**：`backend/app/services/document_service.py`
- **精确行号**：行 256 (`spans.end_stage('chunk')`) 与行 271 (`spans.start_stage('embed')`) 之间。
- **改动实现**（示意代码：`extract_net_concepts` 与 `concept_extractor.py` **当前不存在**，需随本方案新增）：
  ```python
  # 在 chunk 阶段结束之后、embed 阶段开始之前插入 concept 阶段
  await spans.start_stage('concept')
  try:
      # 调用 0-LLM 网络课程概念抽取器（jieba + 网络核心词典）
      chunks = extract_net_concepts(chunks, max_concepts_per_chunk=8)
      await spans.end_stage('concept', f'tagged {len(chunks)} chunks')
  except Exception as e:
      logger.warning(f'网络概念标注异常，安全降级继续执行: {e}')
      await spans.end_stage('concept', 'fallback without concepts')
  ```
- **持久化对齐**：概念注入 `chunk['chunk_metadata']['concepts']`，直接进入 `pgvector_store.py:100` 的 `add_chunks` 批量写入，完全复用现有表结构。

### 3.2 插入点 B：实验任务注册（不改主 dispatch）
- **所在文件**：新增 `backend/app/experimental/netqa/tasks.py`；主 `task_worker.py` 仅加**一处通用扩展点**。
- **精确行号**：`task_worker.py:149`（`document_auto_tag` 分支）之后，加约 5 行 `elif job.task_type.startswith("exp_"):` 委托给实验 handler 注册表；**不写任何领域分支**。
- **任务命名**：`exp_netqa_ontology_build`（原 `net_ontology_build` 命名作废，避免领域词进入主队列语义）。
- **防踩坑要点**：
  - `task_worker.py:155` 对未识别类型直接 `raise ValueError`，实验类型必须先在注册表登记，否则仍会抛错；
  - 超时常量为 `TASK_TIMEOUT_SEC=600`（`:18`）与 `CLASSROOM_TASK_TIMEOUT_SEC=3600`（`:22`）；本任务属跨文档重型计算，取值【待定】；
  - 实验任务结果不进入主任务面板（后端 `scope` 过滤）。

### 3.3 插入点 C：先修路由的落点（主检索签名零改动）
- **所在文件**：新增 `backend/app/experimental/netqa/retrieval.py`。
- **主文件 `pgvector_store.py:263` 不修改。** 实验包以现有签名取基础结果后自行扩展：
```python
  base = await store.search(query, doc_ids, top_k=top_k, rrf_k=60)
  # 1) 从 base 的 chunk_metadata 取命中概念（§3.1 的 concepts 字段）
  # 2) 沿 exp_ontology_relations 的 strong 边向上回溯 ≤2 跳
  # 3) 先修切片走二次检索（按概念 ID 过滤），再做 70/30 预算编排
  return compose(base, scaffold, budget=0.7)
```
- **为什么不在 `search()` 加开关**：一旦 `enable_scaffolding` 进入通用检索签名，领域语义就写进了主代码，关停、换课、回滚都要动主文件，违背 §6 的隔离原则。

---

## 4. 关键依赖修复与环境收敛规范 (Phase 0 双轨度量尺)

### 4.1 PostgreSQL 中文全文检索 `zhparser` 依赖修复
实测发现：`init-zhparser.sql:11` 的条件为 `IF NOT EXISTS (SELECT 1 FROM pg_ts_config WHERE cfgname='zh')`，在已有数据卷上因已存在 `COPY = simple` 的占位配置，**脚本会静默跳过**，导致中文分词实际处于降级态。

**严谨的收敛执行顺序（实测不可颠倒）**：
```sql
-- 步骤 1: 必须先 DROP 依赖该配置的表达式索引，否则直接 DROP CONFIGURATION 会报错阻断
DROP INDEX IF EXISTS ix_document_chunks_content_fts;

-- 步骤 2: 删除原降级为 simple 的 zh 配置
DROP TEXT SEARCH CONFIGURATION IF EXISTS zh;

-- 步骤 3: 重新创建基于 zhparser 的分词解析器配置
CREATE TEXT SEARCH CONFIGURATION zh (PARSER = zhparser);

-- 步骤 4: 映射中文名词、动词、形容词、成语、简称等至 simple 字典
ALTER TEXT SEARCH CONFIGURATION zh ADD MAPPING FOR n,v,a,i,e,l,j WITH simple;

-- 步骤 5: 重建全文检索表达式索引
CREATE INDEX ix_document_chunks_content_fts ON document_chunks 
USING gin(to_tsvector('zh', content));
```

### 4.1.1 查询构造：`plainto_tsquery` 的 AND 语义陷阱【实测】

修复 zhparser **并不足以**让中文词法通道生效。本机复现（cmedqa，1001 切片 / 40 query）显示：dense 与 hybrid 的 R@1/R@5/R@10/R@100 完全一致，说明词法通道贡献恒为零。

原因是 `plainto_tsquery` 会把查询的**所有词元 AND 起来**。中文问句平均切出 19.1 个词元，要求单一切片同时包含全部词元，实测 **40/40 查询命中 0 条**；改为 OR 后同一批查询可命中 492~903 条。

因此收敛清单必须再加两条：

```text
① 查询构造：plainto_tsquery(整句) → websearch_to_tsquery / 关键词抽取后再构造
② 可观测性：词法通道连续零命中要告警，禁止静默退化为纯向量
```

> 该缺陷会表现为"hybrid 与 dense 指标完全相同"——这是一个很容易被误读为"本体/混合检索没用"的假象。逐条诊断记录见 `04-TRACEABILITY-AUDIT.md` §5.2.1。

### 4.2 词典就绪硬性断言
- 必须确保 SCWS 词典 `dict.utf8.xdb` 存在于 PostgreSQL 的 `tsearch_data` 目录；
- 实证表明：“无词典的错误 zhparser 比 simple 降级更差”（FinanceQA R@10 从 0.806 崩溃到 0.603）；
- 因此系统启动探测时，若词典缺失，应保持 `simple` + 明确告警，绝不静默启用空词典。

### 4.3 向量模型选型权衡
| 模型方案 | 维度 | 列迁移要求 | 特点与工程权衡 |
|---|---|---|---|
| **text2vec-base-chinese (既有)** | 768 维 | **零迁移** | 现有基线，中文覆盖较好，轻量易跑 |
| **BAAI/bge-base-zh-v1.5 (建议方案)** | 768 维 | **零迁移** | MMARCO 评测达 0.9767，**维度相同，免库表破坏性迁移** |
| **BAAI/bge-small-zh-v1.5** | 512 维 | 需列迁移 | 需执行 `ALTER TABLE ... TYPE vector(512)` 破坏性列重构与全量重新嵌入 |

---

## 5. 验收标准与持续集成测试套件

1. **单测覆盖门禁**：
   - 后端全部单测通过（`pytest tests/` 保持 600+ 用例通过，覆盖率 >= 65%）；
   - 前端单元测试与 `vue-tsc` 类型检查 0 错误；
2. **检索回归基线**：
   - 在同一测试集 3 次独立运行中，`Hybrid >= max(BM25, Dense)`；
3. **多租户数据隔离**：
   - 验证用户 A 的本体概念和关系不会在用户 B 的查询上下文中泄露（`user_id` 过滤断言）。
---

## 6. 隔离式实验通道（Experimental Channel）

**设计决策（2026-10-18）**：毕设相关能力**不进入主链路**，而是以"实验通道"形式与主项目共存于同一仓库、同一部署，但**代码、路由、数据、任务四层隔离**，可整体删除而不影响主系统。

### 6.1 隔离边界（竖井）

```
新增（可整体删除）
  backend/app/experimental/netqa/
    router.py          # /api/experimental/netqa/*（唯一对外出口）
    ontology.py        # 概念抽取 / 先修建图 / 消歧检索
    pack/              # 领域内容：词表、CQ、易混对、Prompt
    models.py          # exp_ 前缀表模型
    tasks.py           # 实验任务 handler 注册表
  frontend/src/experimental/netqa/
    NetQAView.vue      # 入口页（懒加载）
    components/        # 支架式回答、对比矩阵、概念锚点
  backend/alembic/versions/xxxx_exp_netqa.py   # exp_ 前缀表迁移

复用（只读调用，不修改）
  app.core.llm / embedder / pgvector_store / document_parser
  app.utils.auth
```

**薄竖井原则**：实验目录只放"领域逻辑"（本体构建、支架检索、消歧、领域 UI），**不得复制** LLM 封装、embedding、鉴权、文档解析等底座能力；需要新底座能力时，应评估其上收到主干的收益，而不是在实验目录里再写一遍。

### 6.2 唯一触碰点（3 条，逐条可 review）

| # | 文件 | 改动 | 风险 |
|---|---|---|---|
| 1 | `backend/app/main.py` | 挂载实验路由：`app.include_router(netqa_router, prefix="/api")` | **已接入**，测试通过 |
| 2 | `frontend/src/router/index.ts` | 注册路由 `/experimental/netqa` 指向 `NetQAView.vue` | **已接入**，测试通过 |
| 3 | `frontend/src/components/common/AppSidebar.vue` | 侧栏添加导航项 `{ path: '/experimental/netqa', label: '教学实验 (NetQA)' }` | **已接入**，测试通过 |

> **除此之外不得修改任何既有文件。** 若某项功能无法在上述 3 条缝合线内实现，说明设计需要退回重做，而不是扩大触碰面。

> 备注：`pgvector_store.search()` **不新增** `enable_scaffolding` 参数。先修回溯与消歧改为在实验包内"调 `search()` 拿基础结果 → 自行做拓扑扩展与预算编排"，语义上等价，但**主检索签名零改动**。

### 6.3 数据隔离

- 表前缀 `exp_`：`exp_ontology_concepts` / `exp_ontology_relations` / `exp_netqa_sessions` 等；
- 实验入口产生的会话与任务**不进入主会话列表与主任务面板**（后端 `scope` 过滤 + 前端入口限定）；
- **不推荐**复用 `document_chunks`：该表被 `analysis` / `progress` 等统计口径消费，混入实验切片会污染既有指标。

### 6.4 任务隔离

`task_worker.py:155` 对未知 `task_type` 直接 `raise ValueError`。实验任务**不向主 dispatch 加业务分支**，改由实验包供给 handler：

```python
# app/experimental/netqa/tasks.py
HANDLERS = {"exp_netqa_ontology_build": run_ontology_build}
```

主 worker 只需一个通用扩展点（约 5 行）：`if job.task_type.startswith("exp_"): 委托给实验注册表`。

### 6.5 验收红线（可自动检查）

1. `EXPERIMENTAL_NETQA_ENABLED=false` 时，`/api/experimental/*` 全部 404；
2. **删除演练**：删掉 `backend/app/experimental/` 与 `frontend/src/experimental/` 后，主系统能启动、测试全绿、前端能构建；
3. 主链路回归：现有后端测试（634 个）与前端用例全绿；
4. `backend/app/` 内（`experimental/` 除外）不出现 `tcp|udp|拥塞|net_con` 等领域字面量；
5. 实验模块有独立测试目录，不拖慢主 CI。

### 6.6 答辩话术

"实验性"不是"没做完"，而是**隔离式实验通道**：教学侧算法（本体构建、支架检索、消歧）与通用底座的生命周期不同，先隔离验证、成熟后再评估上收主干。答辩现场可直接演示"关闭开关 → 主系统行为完全不变"，这本身就是工程成熟度的证据。

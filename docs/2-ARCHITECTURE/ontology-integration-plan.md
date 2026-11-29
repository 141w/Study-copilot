# 本体（Ontology）引入 RAG 建库链路 — 技术方案（v2 修订版）

| | |
|---|---|
| 状态 | Revised v2.1（v2 复核修订 + 与既有检索优化 spec 对齐；待二次评审） |
| 版本 | v1 = 2026-09-24（初稿）/ v2 = 2026-10-13（全部锚点当日复核）/ v2.1 = 2026-10-13（对齐 spec、更正指标口径、实测收敛顺序） |
| 修订依据 | 对 v1 的评审 + 2026-10-13 实测：数据库探针、JSONB/GIN 实验、源码复核、评测结果归档（§10.2）；v2.1 追加：`docs/compose/spec/rag-retrieval-optimization.md` 进度快照与三份评测 summary 的逐列复核 |
| 上游依据 | ① 本项目 RAG 建库链路源码勘察；② [semantica-agi/semantica](https://github.com/semantica-agi/semantica)（本地镜像目录 `semantica/`） |
| 范围 | 后端 `backend/app/` 为主；新增表走 Alembic；前端仅三期涉及导航/检索过滤展示 |
| 关联文档 | [semantica-integration.md](semantica-integration.md)（溯源/决策/冲突方向；本文为其「知识点图谱」方向的具体化）；[rag-retrieval-optimization.md](../../compose/spec/rag-retrieval-optimization.md)（**第 0 步的执行单，本文不重做**，§7.1） |

> **来源标注约定**：本文所有 `文件:行号` 均在 2026-10-13 经实际读取核对（v1 锚点同日复核仍有效）。行号可能随后续提交漂移，**以关键字 grep 定位为准**（如 `select_chunking_chain`、`add_chunks`、`_do_process_document`、`_get_fts_config`）。
> **证据分级约定**：凡标「实测」者，均可在 §10.2 找到复现命令与原始输出；凡标「推导」者，为逻辑推论，**必须实测确认后才能作为实施依据**。
> **v2 原则**：不保留任何无法核对、无法执行、或与本项目实测数据相矛盾的结论。

---

## 0. 修订摘要（第 1–10 条为 v2 相对 v1；第 11–14 条为 v2.1 相对 v2）

| # | v1 的说法 | v2 的处理 | 依据 |
|---|---|---|---|
| 1 | 一期即把概念拼入向量输入（`header + [概念] A; B; C + body`） | 降级为**默认不注入**；先做「同一分块产物 + 两种 embed 文本」的影子 A/B，显著提升才开开关 | 单 chunk 词频概念上限低（§5.1）；当前基线 cross-run 波动量级大于预期增益（§7.1、§7.2） |
| 2 | 收益②「语义去重第二信号」 | **删除** | 去重在链内完成：`chunking_pipeline.py:93`（候选层）、`:129`（`similarity_threshold=0.85`），早于 `run.chunks` 回到 `document_service`，插入点 A 结构上无法影响它 |
| 3 | 预过滤 `chunk_metadata->'concepts' ?\| ARRAY[...]`（称 GIN 直吃） | 改 `chunk_metadata @> '{"concepts":[{"name":"…"}]}'`，并在验收中断言执行计划出现 **Bitmap Index Scan** | 实测：对象数组上 `?\|` 恒 **0 行**且走 Seq Scan（`Rows Removed by Filter: 20000`）；`@>` 命中正确且走 Bitmap Index Scan（§10.2） |
| 4 | 一期验收「Recall@k / nDCG@k 对比」 | 拆为可执行部分（Recall@k + 执行计划断言 + 影子 A/B 同一分块产物）；**v2.1 更正**：nDCG 并非「未接线」——检索评测早已输出并归档 `nDCG@10`（三份 summary 报表有该列，JSON 含 `metrics.ndcg{1,5,10,100}`），只有 `chunking_eval.py` 的结果字典没落该键 | v2.1 实测：`summary-20260919T064518Z.md:13` 等三份报表的 nDCG@10 列；`harness.py:55 ndcg_at_k`、`:96 Metrics.ndcg`、`to_dict()`；`chunking_eval.py:188-195` 只存 recall 键 |
| 5 | 未排优先级（缺口③ 只写进缺口清单） | 新增 **§7.1 第 0 步：中文全文通道 + embedding 换代 + 基线复现**，前置于原一期 | 评测归档显示 hybrid 反而低于纯 BM25 单通道（§1）；而中文全文通道当前**实测无分词器**（§1） |
| 6 | 「标注失败仅 `concepts=[]`」 | 补 `logger.warning` + 计数器 + 验收断言，禁止静默 | 对照 `_get_fts_config` 降级路径（`pgvector_store.py:41-61`）：即使降级也至少 WARNING |
| 7 | 插入位置「`document_service.py:174` L272–L273 之间」 | 改到 `spans.end_stage("chunk")`（:256）与 `spans.start_stage("embed")`（:271）之间，新增 `concept` stage | 源码复核：:271 起进入 embed 阶段；`STAGE_ORDER`（`parse_span_service.py:28`）与前端标签表（`ParseTimeline.vue:96`）须同步 |
| 8 | `add_chunks` 记为「L273」 | 实为 `document_service.py:274`（:272 清旧切片、:273 建 store） | 源码复核 |
| 9 | 二期表仅 `course_space_id` | 补 `user_id`（多租户隔离）、`updated_at`、关系唯一约束、悬垂清理与 `stale` 状态 | `documents.user_id` 为 NOT NULL、`course_space_id` 可空（实测 `information_schema`）；租户隔离是本项目既有约定 |
| 10 | semantica「21 万行」；反模式「4 条」 | 实测 **410,424 行 / 947 个 `.py`**；反模式清单 **5 条**（第 5 条恰是最需要正面回答的一条，§4） | 本地镜像统计 |
| 11 | 第 0 步被写成本文自定的方案 | **对齐既有执行单**：`docs/compose/spec/rag-retrieval-optimization.md`（Phase 0/1 ✅、Phase 2 代码与部署产物 ✅ 但**激活未完成**、Phase 3 ✅ 默认关闭、Phase 4 🟡 预备完成、Phase 5 ✅）；本文只补它未覆盖的三个缺口（§7.1） | spec §0 执行进度快照 |
| 12 | embedding 换代泛写「bge-base-zh 类模型」 | 以 spec Phase 4 选型为准：`BAAI/bge-small-zh-v1.5`（512 维）；并把 `BAAI/bge-base-zh-v1.5`（768 维、**免列迁移**、公开集更高）作为显式决策点（§7.1 第 4 步） | `summary-p4b-embedding3way-20260919T112926Z.md`：dense-bge（bge-small）R@10 mmarco 0.9467 / cmedqa 0.7123；dense-bge-base（bge-base）0.9767 / 0.7775；别名映射 `backend/evaluation/baselines/dense.py:18-19` |
| 13 | 「部署顺序歧义」标为推导 | **升级为实测**：已有卷上 `init-zhparser.sql:11` 的 `IF NOT EXISTS (cfgname='zh')` 对「zh 已存在但为 simple」的现场**静默无操作**（本机现状即如此）；收敛顺序实测为「先 DROP 索引 → 再 DROP 配置 → 才可重建」 | §10.2 命令 7（三条探针，均 `BEGIN … ROLLBACK` 无副作用） |
| 14 | 缺口③ 只引 R@1 | 补权威口径：三份归档报表的「环境说明」原文即「hybrid 评测实例未安装 zhparser…中文词法通道近乎失效，hybrid 分数为向量主导的 RRF」——现有 hybrid 基线是**降级态** | `summary-20260919T{064518,154525,234540}Z.md:26` / `:43` |

---

## 1. 背景与问题

当前建库链路（源码勘察结论，详见 §3）：

```
上传 → 解析 → 文档画像 → 自适应分块链 → 向量化(pgvector) → ready → 混合检索(向量+全文RRF)
```

这条链路能回答「相似的内容是什么」，但有三类学习场景问题它结构上回答不了：

| # | 问题 | 现状 | 缺口 | v2 优先级 |
|---|---|---|---|---|
| ③ | 「查询词与文档用词不一致」 | 全文通道 `zh` 配置实测由 **default 解析器**支撑（等同 `simple`），CJK 召回弱 | 无语义同义词扩展通道；中文全文通道实际失效 | **P0（已证实最大杠杆，见下）** |
| ① | 「这个概念还出现在哪些文档里？先修关系是什么？」 | 检索以 chunk 为最小单位，无跨文档概念层 | 无概念层、无课程级关联 | P1（本文主体） |
| ② | 「小子块脱离父块后语义漂移」 | HierarchicalChunker 子块约 250 字，检索时父块被 `is_parent` 过滤（`pgvector_store.py:323`/`:334`） | 小子块缺乏最短上下文补偿 | P1（已有更省抓手，见 §5.1） |

**实测校准（为什么把缺口③ 提到第 0 步）**：

1. **混合检索当前跑不过单通道**（`backend/evaluation/results/summary-20260919T*.md` 三次运行归档；数值列序 R@1 / R@10 / nDCG@10）：
   - mmarco（300 query）：hybrid **0.0350 / 0.7183 / 0.3018** ＜ BM25 **0.6550 / 0.8450 / 0.7601**，也 ＜ dense 0.5817 / 0.8300 / 0.7109；
   - cmedqa（300 query）：hybrid **0.0109 / 0.3228 / 0.1600** ＜ BM25 0.1276 / 0.3536 ＜ dense 0.1554 / 0.4585；
   - financeqa（84 query）：hybrid R@10 **0.8057** ＜ BM25 **0.9303**；英文 reranker 亦全线负增益（hybrid-rerank R@10 三次为 0.3359 / 0.6033 / 0.8057）。
   混合通道不但没加分，还在拉低——在修好中文全文通道之前，任何「新增一层语义信号」的收益都难以被测量。
   - **口径警告（v2.1）**：三份报表的「环境说明」自己写明「hybrid 评测实例未安装 zhparser：PostgreSQL 全文配置降级为 simple，中文词法通道近乎失效，hybrid 分数为向量主导的 RRF；生产（zhparser 就绪）会更高」。即上表 hybrid 是**降级态**基线，不能当作 RRF 架构的最终结论——英文 financeqa 上 hybrid R@10 0.8057 ＞ dense 0.4426，说明融合本身有效，问题在中文词法通道。
2. **`zh` 配置实测无分词器**（2026-10-13，本地库 `study_copilot`）：
   - `SELECT c.cfgname, p.prsname FROM pg_ts_config c JOIN pg_ts_parser p ON p.oid = c.cfgparser` → `simple/english/zh` **全部为 `default`**；`SELECT count(*) FROM pg_ts_parser` = **1**（集群里只有 default）；
   - `array_length(tsvector_to_array(to_tsvector('zh','机器学习的先修课程是线性代数')),1)` = **1**，与 `simple` 完全相同 → 整句变一个 token，中文全文通道等价于失效。
3. **部署侧本来有正确做法，但与迁移冲突**：
   - `deploy/postgres/init-zhparser.sql:7` 建 zhparser 扩展、`:12` `CREATE TEXT SEARCH CONFIGURATION zh (PARSER = zhparser)`；
   - `deploy/postgres/Dockerfile:49` 已把它 COPY 到 `/docker-entrypoint-initdb.d/10-zhparser.sql`，`docker-compose.yml:10-11` 指向该 Dockerfile；
   - 但迁移 `backend/alembic/versions/f1a2b3c4d5e6_add_pgvector_chunks.py:53-55` 是**无条件** `CREATE TEXT SEARCH CONFIGURATION zh (COPY = simple)`，而 init 脚本是 `IF NOT EXISTS ... (PARSER = zhparser)`（`:11`）——**两者抢同一个名字**：
     - 空数据卷首启：init 先建 zhparser 版 → 迁移再建同名配置将报 duplicate object（**推导**；本机无法实测，本地无 zhparser 扩展）；
     - 已有数据卷：init 被 `IF NOT EXISTS` 跳过 → `zh` 永久停留在 `COPY = simple`（与本地实测现象一致）。
   - **v2.1 实测**：`init-zhparser.sql:11` 的判定键是 `cfgname='zh'`，因此在「卷里 zh 已存在但为 simple」的现场（本机现状）该脚本**静默无操作**，手工重跑也救不回来；必须先去索引再换配置（§7.1 第 2 步、§10.2 命令 7）。
   - **词典就绪是硬前提**：spec Phase 2 新实证「坏的 zh 配置（无词典）比 simple 降级更糟」——financeqa hybrid R@10 由 0.806 崩到 0.603（英文文本被无词典解析器破坏）。故 `zhparser` 与 scws 词典必须同时校验；词典缺失时应保持 `simple` + 告警（生产 `deploy/postgres/Dockerfile` 已编译 scws 并安装 `dict.utf8.xdb`）。
   因此「镜像里装了 zhparser」≠「运行时 FTS 走 zhparser」。该问题已由 spec Phase 2 立项（部署产物 ✅；本地 macOS 因 zhparser lextype segfault 无法集成验证，生产 Linux 为标准路径）；本文不再重复立项，只补「已有卷收敛」与「词典就绪」两个缺口。

本体（概念 + 关系的形式化层）正针对缺口①②。但 semantica 的文档同样给出了明确的反模式清单（§4），因此本方案的核心工作不是「要不要本体」，而是**在本项目链路的哪个位置、以多大成本、在什么前置条件下引入**。

---

## 2. 目标 / 非目标

### 2.1 目标

1. **零破坏**：不改动现有分块链降级语义、span 记录、失败回滚、`is_parent` 检索过滤。
2. **零 Schema 改动起步**：一期概念标注完全落在现有 `chunk_metadata` JSONB 列内。
3. **确定性优先**：概念抽取与本体归纳默认 0 LLM；LLM 只用于可选的异步精炼，且照抄现有 `document_auto_tag` 成本控制模式。
4. **可量化验收**：用仓库已有评测框架度量引入前后的检索质量变化，不「为了用本体而用本体」。
5. **（v2 新增）基线可复现**：任何对比实验必须在**同一份分块产物**上、重复运行并给出极差；单次运行结果不作为验收依据。v2.1 补充：还必须**固定并记录 `zh` 配置状态（parser + 词典）、embedding 模型与分块参数**——spec Phase 2 把 0.603 那次归因于无词典 `zh` 配置，与归档极差数值吻合（§7.1 第 5 步）。
6. **（v2.1 新增）不与既有执行单重复**：第 0 步直接以 `docs/compose/spec/rag-retrieval-optimization.md` 为执行单，本文只补其未覆盖的缺口（§7.1）。

### 2.2 非目标

- **不引入 semantica 整包依赖**（实测 **410,424 行 / 947 个 `.py`**，默认内存图、部分模块半成品），只吸收设计与算法思路。与 [semantica-integration.md](semantica-integration.md) §2.2 一致。
- **不引入 Neo4j / RDF 三元组库**作为强制存储；图关系落 PostgreSQL 关联表。
- **不先设计本体 schema 再抽取**（自顶向下 bootstrap 仅在没有图的冷启动时考虑）。
- **不做「本体指导分块」先行**（依据见 §4 发现 2）。
- **（v2 新增）不在第 0 步完成前启动一期质量对比**：中文全文通道未修复时，基线的噪声（或配置态差异）大于待测增益。
- **（v2.1 新增）不重做 spec 已完成项**：Phase 0 基线固化、Phase 1 CI 召回门禁、Phase 3 reranker 门控、Phase 5 Agentic/chunking 量化均已完成，本文只引用不复述。

---

## 3. 依据一：本项目建库链路现状（逐阶段来源，2026-10-13 复核）

| 阶段 | 实现 | 源码锚点 |
|---|---|---|
| 上传 | `upload_document`：格式校验 → 50MB 大小校验 → `uploads/<user_id>/<doc_id>.<ext>` → `Document(status=processing)` → `create_task` + `enqueue`；worker 未启动则同步回退 | `backend/app/services/document_service.py:64` |
| 解析 | `document_parser.extract_pages`；PDF：>30 页 PyMuPDF 回退 / ≤30 页 Docling / 扫描件 OCR；跨页页眉页脚剔除 | `backend/app/core/document_parser.py:446`、`:184` |
| 画像 | `profile_document` 产出 `DocProfile`；`select_chunking_chain` 按标题/章节/字数选策略链 | `backend/app/core/chunk_strategy.py:78`、`:140` |
| 分块 | `run_chunking_chain(allow_embed=True)`：逐层 `create_chunker` → `deduplicate_chunks`（候选层 `:93`；最终 `:129 similarity_threshold=0.85`）→ `validate_chunks`（五法则）；拒绝/异常记 `rejected` 降级；全拒 fixed 兜底 | `backend/app/core/chunking_pipeline.py:42`；`backend/app/core/chunker.py:747` |
| 父子结构 | HierarchicalChunker：父块约 1000 + 子块约 250；子块 dict 带 `parent_id`/`parent_text`（`chunker.py:726-727`）、`is_parent=False`（`:728`）；检索时 `is_parent IS NOT TRUE` 过滤父块 | `backend/app/core/chunker.py:638`、`:712-739`；`backend/app/core/pgvector_store.py:323`、`:334` |
| **span 边界（v2 补充）** | `chunk` stage 结束于 `document_service.py:256`；`embed` stage 起于 `:271`，首次写库动作 `:272`（清旧切片）→ `:273`（建 store）→ `:274`（`add_chunks`） | `backend/app/services/document_service.py:256`、`:271-275` |
| 向量化 | `add_chunks`：向量输入 = `context_header + 正文`（`:107-112`）；H-1 维度预检（`:124-135`）；chunk dict 除 `text/id/source_content` 外**所有键自动进 `chunk_metadata`**（`:139`） | `backend/app/core/pgvector_store.py:100`、`:107-112`、`:124-135`、`:139` |
| 落库 | `document_chunks`：`embedding vector(768)`（迁移 `:34`）+ HNSW；`zh` 全文配置（`:53-55` `COPY = simple`）+ 表达式 GIN（`:59`）；`chunk_metadata` GIN（`:71`） | `backend/alembic/versions/f1a2b3c4d5e6_add_pgvector_chunks.py:34`、`:45`、`:53-59`、`:71` |
| **二次嵌入路径（v2 补充）** | 单 chunk 编辑重嵌：`reindex_chunk` **会读回 `context_header`** 拼成 `f"{header}\n\n{content}"` 再嵌入；调用方 `chunk_service._reindex_chunk` 负责 `delete_by_chunk_id` + `reindex_chunk` + `index_status` 翻转 | `backend/app/core/pgvector_store.py:214-238`（`:229-234` 拼文本）；`backend/app/services/chunk_service.py:242-259` |
| 清旧切片 | 重处理前 `sa_delete(DocumentChunk)` 先清旧切片（历史事故：重复处理只 INSERT 曾致切片重复五倍） | `backend/app/services/document_service.py:272` |
| 完成 | `status=ready` + `chunk_count`（`:282-283`）；成功后异步入队 `document_auto_tag`（失败仅 warning 不阻断，payload `{doc_id, skip_if_tagged}`） | `backend/app/services/document_service.py:282`；`backend/app/core/task_worker.py`（`_run_document_process` 尾部，约 `:244-255`） |
| 检索 | `search()`：单条 SQL，向量（HNSW 余弦）+ `to_tsvector('zh', content)` 全文，FULL OUTER JOIN RRF 融合；**签名无 metadata 过滤参数**，仅按 `doc_ids` 与 `is_parent IS NOT TRUE` 过滤 | `backend/app/core/pgvector_store.py:263`（签名 `:263-273`、SQL `:316-353`）、`:41`（`_get_fts_config`） |
| 检索调用链 | `rag_engine.retrieve` 是主链路唯一入口，参数经 `retrieval_config` 覆盖（`rrf_k`/权重/阈值）；其余 `.search(` 命中为 regex 或 FAISS legacy | `backend/app/core/rag_engine.py:458-484` |

**关键既有资产（引入本体时直接复用，含 v2 实测补充）**：

- `chunk_metadata` JSONB + GIN 索引，索引名与定义实测：`CREATE INDEX ix_document_chunks_metadata ON public.document_chunks USING gin (chunk_metadata)`（迁移 `f1a2b3c4d5e6:71`）→ 概念过滤「结构上可用」，但**仅当查询写成 `@>` 形式**时才用得上索引（§5.1、§10.2）；
- 当前数据量实测：`document_chunks` **1804 行 / 16 个文档**，平均 `chunk_metadata` **0.75 kB**；`pg_relation_size('document_chunks')` 9608 kB、`ix_document_chunks_metadata` **3096 kB**、整表 `pg_total_relation_size` 1253 MB（大字段在 TOAST）——**元数据是主堆上的小对象，膨胀主要影响堆与 GIN，不影响 TOAST**；
- chunk 已有 `char_start/char_end/source_content/context_header`（迁移 `b7c8d9e0f1a2_chunk_coords.py`，实测 15 列）→ 概念可回查原文、可高亮；
- `parent_text` 已在子块上（`chunker.py:727`）→ 缺口② 有比「概念注入」更直接、更省成本的抓手（§5.1）；
- jieba 已是依赖（`backend/pyproject.toml:37` `"jieba>=0.42.1"`），本地 CJK 分词零新依赖；
- `document_auto_tag` 是成熟的「文档完成后异步 LLM 后处理」先例（`backend/app/services/document_tag_service.py:210`：编号传候选省 token、`MIN_CONFIDENCE` 阈值、失败上抛可见）；
- `memory_service` 的 pending 隔离是「低置信产物不进主路径」的先例（`backend/app/services/memory_service.py:96`、`:119`）；
- 评测框架已在位：**检索评测**（`backend/evaluation/run.py:123-126` 注册 `bm25/dense/dense-bge/dense-bge-base/dense-bge-m3/hybrid/hybrid-rerank`）已输出 recall/hit_rate/mrr/**nDCG**/ctx_precision（`harness.py:55 ndcg_at_k`、`:96 Metrics.ndcg`、`to_dict()` 序列化），三份归档 summary 报表均含 `nDCG@10` 列；**只有** `backend/evaluation/chunking_eval.py:188-195` 的结果字典未落 nDCG 键（指标同源、补键即可）。`ragas_eval.py:45`/`:60` 另报 context_recall/faithfulness。

---

## 4. 依据二：semantica 学习结论（五条影响定位的发现）

| # | 发现 | semantica 锚点 | 对本方案的约束 |
|---|---|---|---|
| 1 | 本体有两个方向：**自底向上**（KG→本体，确定性零 LLM）与自顶向下（本体指导 Split，需 LLM bootstrap） | `semantica/semantica/ontology/engine.py`（`OntologyEngine.from_data` / `from_text`）；`semantica/docs/guides/ontology.md`「Generating the ontology」6 阶段 | 本项目无现成 KG，**必须先抽取概念、再归纳本体**；不得反过来先设计 schema |
| 2 | **ontology_aware 分块是桩**：直接委托 entity-aware | `semantica/semantica/split/methods.py:1354`（`split_ontology_aware`），实现体内注释原文 "For now, use entity-aware splitting as ontology concepts are similar to entities"（`:1373-1374`） | 「本体指导分块」是全行业最不成熟的一层，**优先级最低** |
| 3 | 实体带**字符偏移**，与 chunk 坐标天然对齐 | `semantica/semantica/semantic_extract/types.py`（`Entity(text, label, start_char, end_char, confidence, metadata)`） | 概念标注应记录 `start_char/end_char`，复用本项目已有坐标列 |
| 4 | 检索期增强 = 向量种子 + 多跳图扩展 + 透明混合；hop 与 token 指数相关 | `semantica/docs/guides/graphrag.md` L89–96（`AgentContext(graph_expansion=True, max_expansion_hops=3, hybrid_alpha=0.6)`）；`semantica/semantica/context/context_retriever.py` L20/L32（BFS 多跳 + `hybrid_alpha` 混合） | 检索期增强列为**三期**，`max_hops=2` 起步，扩展预算封顶 |
| 5 | 明确的**反模式清单**（`docs/guides/ontology.md`「When To Use / When Not To Use」，约 L32 起，**共 5 条**） | 前四条："Simple semantic search over text documents / Lightweight RAG where vector similarity is sufficient / Prototype development where the schema changes rapidly / Single-use data analysis that doesn't need reusability"；**第 5 条（v1 漏引）**："Cases where the overhead exceeds the complexity of your domain" | 必须逐条正面回答，尤其第 5 条：本方案的**增量成本必须是可证明为负（省钱/省时）或可忽略**的。v2 的回答：一期零 Schema、零 LLM、插入点在既有 span 内（§5.1）；三期默认关闭、仅课程级查询启用（§5.3） |

补充方法论资产：

- **Competency Questions**：用「本体必须能回答的问题」作为功能需求驱动建模（`semantica/semantica/ontology/competency_questions.py:42`）→ 二期启动前先写 10 条能力问题；
- **KnowledgeGraph 极简三件套**：entities（至少 id/type）+ relationships（至少 source/target/type）+ metadata（`semantica/semantica/kg/knowledge_graph.py:21`）→ 新表设计不必过度工程；
- **EntityLinker**：URI 分配 + Jaccard 词重叠跨文档链接（`semantica/semantica/context/entity_linker.py`）→ 二期实体对齐算法参考；
- **抽取方法分级**：NER `pattern/regex/rules/ml(spaCy)/huggingface/llm`（`semantic_extract/ner_extractor.py`）、关系 `pattern/regex/cooccurrence(邻近共现,0 LLM)/dependency/huggingface/llm`（`semantic_extract/relation_extractor.py`）→ 一期选确定性档。

---

## 5. 本体引入位置评估

链路中的四个候选插入点（对应 §3 各阶段）：

```
③ Profile ──→ ④ Chunk ──→ ★A（chunk 后 / embed 前）──→ ⑤ Embed ──→ ⑥ Finalize
                                                              │
                                              ★B（ready 后异步任务层）
                                                              ↓
⑦ Retrieve ──→ ★C（RRF 融合后）        ★D（③ 与 ④ 之间：分块链新增层）
```

### 5.1 插入点 A：chunk 完成后、向量化前（一期；v2 已收窄）

**位置（v2 校正）**：`document_service.py:174` `_do_process_document` 内，`await spans.end_stage("chunk", ...)`（`document_service.py:256`）之后、`await spans.start_stage("embed")`（`:271`）之前；`:272` 清旧切片的动作保持其后不变。

| 维度 | 评估（v2 修订后） |
|---|---|
| Schema 成本 | **零**。`pgvector_store.py:139` 意味着给 chunk dict 加 `concepts` 键即自动落入 `chunk_metadata` JSONB，该列已有 GIN |
| 风险 | **低但非零**。标注失败仅 `concepts=[]`，不阻断入库（与链式降级哲学一致）；但必须补 WARN + 计数器（§0 第 6 条） |
| 坐标对齐 | chunk 已有 `char_start/char_end/source_content`；**输入必须固定为 chunk body（`chunk["text"]`），不含 `context_header`**，否则与 `attach_source_coords` 的源文档坐标系错位。偏移需实测校验「body == source_content[char_start:char_end]」在父子块与编辑后是否成立（`chunk_service.py:227-239` 只在等长编辑时维持该等式） |
| 收益① | 小子块上下文补偿（概念拼入向量输入，`pgvector_store.py:107-112` 拼接口）——**但不作为一期默认行为**，先影子 A/B（§7.2） |
| 收益② | ~~语义去重第二信号~~ **删除**：`chunking_pipeline.py:93`/`:129` 在链内先去重，插入点在链后，结构上无法影响 |
| 收益③ | 检索预过滤：`chunk_metadata @> '{"concepts":[{"name":"X"}]}'`（**禁止**对象数组上用 `?\|`）；实测走 Bitmap Index Scan |
| 收益④（v2 新增，成本更低） | 缺口② 可先用既有 `parent_text`（`chunker.py:727`）做 small-to-big：命中子块时用父块文本补上下文，**不需要任何新模块**。建议与概念标注并行评估，避免「用新本体解决老问题」 |
| 成本 | 纯本地（jieba + 词频）百毫秒级/文档；可选异步 LLM 精炼对齐 `auto_tag` 的 token 级成本（编号传参 + 阈值 + 失败上抛） |
| 数据膨胀（v2 实测） | 5 条概念对象 ≈ **+540 B/chunk**（142.7 → 682.7 B），GIN ≈ **+38 B/行**（20 000 行实验）。当前 1804 chunk ≈ +1.0 MB 堆；10 万 chunk ≈ +54 MB 堆、+3.8 MB GIN → **可接受，但必须限制 top-N（建议 ≤8）**，否则线性放大 |

### 5.2 插入点 B：document ready 后的异步课程级 KG + 本体归纳（二期）

**位置**：`backend/app/core/task_worker.py` 的 `document_auto_tag` 入队处（`_run_document_process` 尾部，约 `:244-255`：`create_async_task` + `enqueue`）旁新增 `document_ontology` 任务；分支加在 `task_worker.py:149-153`（`document_auto_tag`, `timeout=120`）之后。**注意 `else: raise ValueError(f"Unknown type: {job.task_type}")`（`:154-155`）**：任务类型未接线会直接失败。

| 维度 | 评估 |
|---|---|
| 为什么必须异步 | 本体归纳要跨 chunk 汇总，绝不能放进 600s 的 `document_process` 看门狗；`document_auto_tag` 已证明该模式可行（`skip_if_tagged` + 失败仅 warning） |
| 超时 | 新增常量（对齐 `CLASSROOM_TASK_TIMEOUT_SEC`，`task_worker.py:22` = 3600），建议 1800s |
| 可观测性 | `metrics.py` 只按 task status 聚合（`:39-63`），新任务类型无需额外接线即可见于状态计数 |
| 方法论 | 严格自底向上（依据 §4 发现 1）：收集概念 → 跨文档实体对齐（EntityLinker Jaccard 思路）→ 共现关系（0 LLM）→ 类层级/SKOS 归纳（`OntologyEngine.generate_from_graph` 6 阶段确定性思路）→ 落库 |
| 数据落点 | 新表 `ontology_concepts` / `ontology_relations`，挂 `documents.course_space_id`（该列已存在，迁移 `b3c4d5e6f7a8_add_document_course_space_id.py`；实测**可空**） |
| 多租户（v2 新增） | 两表均须带 `user_id`（`documents.user_id` 实测 NOT NULL，本项目租户隔离约定） |
| 收益 | 跨文档链接、先修关系/学习路径、思维导图数据源、查询词法扩展 |

### 5.3 插入点 C：检索期图扩展（三期）

**位置**：`backend/app/core/pgvector_store.py:263` `search()` 的 RRF 融合之后，或 `adaptive_retriever` 策略层。

**v2 新增的关键事实**：`search()` 签名（`:263-273`）只有 `query/doc_ids/top_k` + `rrf_k/vector_weight/keyword_weight/keyword_threshold`，**没有任何 metadata/chunk 过滤参数**；SQL 仅按 `doc_ids` 与 `is_parent IS NOT TRUE` 过滤。`rag_engine.retrieve`（`:458-484`）是主链路唯一入口，`retrieval_config` 已在贯通（`:465-483`）。因此：

- 「按概念预过滤」必须**新增显式参数**（如 `concept_names: list[str] | None`）并从 `retrieval_config` 贯通，不能只在调用侧拼 SQL；
- 图扩展应作用于 **chunk 召回层**：先由概念沿 `ontology_relations` 扩展到 chunk id，再参与融合/重排；这样扩展规模天然受 `top_k` 约束，优于对最终 top-k 文本做拼接。

| 维度 | 评估 |
|---|---|
| 价值 | 真实，但完全依赖 B 的图质量（`graphrag.md` L66 原文警告："GraphRAG retrieval quality depends heavily on graph quality, consistent entity linking, and meaningful relationships"） |
| 成本约束 | `graphrag.md` L70 原文警告："Larger hop counts exponentially increase the amount of retrieved context, which can significantly increase LLM token usage and processing time. Start with 2-3 hops" → `max_hops=2` 起步（`context/context_retriever.py:177` 默认 `max_expansion_hops=2`）；扩展 token 预算封顶（复用 `document_bundle.py` 的公平预算分配思路） |
| 启用条件 | 仅课程级跨文档查询；单文档 QA / 主题相似检索不启用（`graphrag.md` 明确后者是过度设计） |

### 5.4 插入点 D：分块链新增 ontology 层（暂缓）

**位置**：`backend/app/core/chunk_strategy.py:140` `select_chunking_chain` 增加 `ontology` 层。

| 维度 | 评估 |
|---|---|
| 技术成本 | 几乎为零：`chunking_pipeline.py:42` 的链式降级架构天然支持，加一个字符串即可试错 |
| 价值 | **最低**。semantica 自己的 `split_ontology_aware` 都是桩（`split/methods.py:1354`）；本项目的 HierarchicalChunker 父子块 + heading_chain 面包屑已覆盖「结构感知分块」 |
| 触发条件 | 仅当 A 稳定运行后，实测发现分块边界确实切断概念时再做 |

---

## 6. 最终定位结论

**本体不应寻找单一插入点，而应按「抽取 → 归纳 → 应用」分三层进入现有链路**；且第 0 步（检索基线）先于一切：

| 阶段 | 插入点 | 改造位置 | 数据落点 | LLM 成本 | Schema 改动 |
|---|---|---|---|---|---|
| **第 0 步（P0）** | 中文全文通道 + embedding 换代 | **执行单**：`docs/compose/spec/rag-retrieval-optimization.md`（不重做）；本文补已有卷收敛（`init-zhparser.sql` / 幂等迁移）、词典就绪断言、embedding 选型（§7.1） | `zh` 全文配置、`document_chunks.embedding` | 0 | 视选型而定：bge-base-zh(768) **免列迁移**；bge-small-zh(512) 需破坏性列迁移（§7.1） |
| 一期（P1） | **A：chunk 级概念标注** | `document_service.py:256` 与 `:271` 之间（新增 `concept` stage） | chunk dict `concepts`/`concept_names` → `chunk_metadata` JSONB（GIN 已有） | 0（jieba+词频）或一次异步精炼 | **无** |
| 二期（P1.5） | **B：课程级 KG + 本体归纳** | `task_worker.py:149` 后加分支 + 入队处（约 `:244-255`） | 新表 `ontology_concepts`/`ontology_relations`（带 `user_id`） | 0（确定性归纳）或异步精炼 | 2 张新表 |
| 三期（P2） | **C：检索期图扩展** | `pgvector_store.py:263` 融合后 + 新增 `concepts` 过滤参数 | 复用二期表 | 0 | 无 |
| 暂缓 | D：ontology chunker | `chunk_strategy.py:140` | — | — | 无 |

**一句话回答「放在哪个位置」**：

- **概念层的主插入点**在 `document_service.py` 的 chunk 与 embed 之间（`:256`–`:271`）——唯一同时满足「零 Schema 改动、失败非致命」的位置；
- **本体（概念 + 关系的形式化层）的正式位置**在 `task_worker.py` 的异步任务层——因为本体是归纳产物而非预设 schema，必须等 KG 先存在（semantica 自底向上路径，§4 发现 1）；
- **但两件事都不要先做**：先把中文全文通道修好（§1 实测），否则没有可复现的度量尺。

---

## 7. 分阶段实施方案

### 7.1 第 0 步（P0）：中文全文通道修复 + embedding 换代 + 基线复现

**这一步不重做——执行单是既有 spec**：`docs/compose/spec/rag-retrieval-optimization.md`（《RAG 检索优化执行计划》）已把该阶段拆为 Phase 0–5 并给出验收总表；其 §0 执行进度快照与本计划的对应关系：

| spec 阶段 | 快照状态 | 本文的处理 |
|---|---|---|
| Phase 0 评测基线固化 | ✅ 完成 | 直接复用（`backend/evaluation/results/` 归档 + 复跑说明） |
| Phase 1 CI 召回门禁 | ✅ 完成 | 直接复用（`.github/workflows/retrieval-eval.yml`：PR 触发 + 路径过滤 + `recall@10` 下降 >2pt fail + `baseline.json` 12 方法基线） |
| Phase 2 zhparser 部署 + FTS 降级告警 | 🟡 代码 ✅、部署产物 ✅、**激活未完成** | 本文补 2 个缺口：已有卷收敛（步骤 2）与词典就绪（步骤 3） |
| Phase 3 reranker | ✅ 默认关闭（`backend/app/config.py` 的 `reranker_enabled = False`） | 不重复 |
| Phase 4 embedding 换代 | 🟡 预备完成、**激活有硬门槛**（真实用户 query 抽样验证） | 本文补**选型决策**（步骤 4） |
| Phase 5 Agentic / chunking 量化 | ✅ 完成 | 不重复 |

**目标**：让混合检索至少不低于 `max(BM25, dense)` 单通道，并产出可复现的对比基线。

**步骤**：

1. **实测当前 `zh` 的解析器**（§10.2 命令 1）。若 `prsname = 'default'` → 继续 2。
2. **收敛已有卷的 `zh`（v2.1 实测，本文对 spec 的增量）**：spec 的部署产物只保证**空数据卷**首启正确——`deploy/postgres/init-zhparser.sql:11` 的条件是 `IF NOT EXISTS (SELECT 1 FROM pg_ts_config WHERE cfgname='zh')`，而现场（如本机库）`zh` 已存在为 `COPY = simple`，该脚本**静默无操作**。收敛两条路线任选其一，但必须在 PR 中写明选的是哪条：
   - **路线 A（部署路线，对齐 spec）**：已有卷手工执行一次重建 SQL。顺序实测为 `DROP INDEX IF EXISTS ix_document_chunks_content_fts` → `DROP TEXT SEARCH CONFIGURATION IF EXISTS zh` → `CREATE TEXT SEARCH CONFIGURATION zh (PARSER = zhparser)` + `ALTER ... ADD MAPPING`（照抄 `init-zhparser.sql:12-15` 的映射集合）→ 重建表达式索引（迁移 `f1a2b3c4d5e6:59` 的定义）；
   - **路线 B（幂等 Alembic 迁移，`down_revision = "f3a4b5c6d7e8"`）**：把同一序列写成迁移，可被 CI / 自托管环境自动收敛，代价是多一条 DDL 迁移；
   - **实测依赖顺序（不可颠倒）**：直接 `DROP TEXT SEARCH CONFIGURATION zh` 会报 `cannot drop text search configuration zh because other objects depend on it`（`DETAIL: index ix_document_chunks_content_fts depends on ...`）；
   - **前置断言**：扩展不存在时 `CREATE ... (PARSER = zhparser)` 实测报 `text search parser "zhparser" does not exist` → 迁移必须**明确失败并给出安装指引**，不得回落为静默 `simple`（对照 `_get_fts_config`：降级可以有，静默不行）。
3. **词典就绪断言（v2.1 新增）**：spec Phase 2 实证——「坏的 zh 配置（无词典）比 `simple` 降级更糟」：financeqa hybrid R@10 由 0.806 崩到 0.603（英文文本被无词典解析器破坏）。因此 `zh` 的 **parser 与词典必须一起校验**；词典缺失时应保持 `simple` 并告警，而不是启用无词典 `zhparser`。生产路径 `deploy/postgres/Dockerfile` 已编译 scws 并把 `dict.utf8.xdb` 装入 `tsearch_data`。
4. **embedding 选型（v2.1 修订，以 spec Phase 4 为决策基线）**：spec 选 `BAAI/bge-small-zh-v1.5`（512 维，配置 `EMBEDDING_MODEL` / `EMBEDDING_DIMENSION=512`），破坏性列迁移脚本 `backend/scripts/embedding_migration_bge_small_zh.sql` 已就绪（脚本头注明三条前置硬条件：真实 query 验证、全量重建就绪、配置同步）。v1/v2 泛写的「bge-base-zh 类」现按评测别名对齐为两个显式选项：
   - `dense-bge` = `BAAI/bge-small-zh-v1.5`（512 维）：mmarco R@10 **0.9467**、cmedqa R@10 **0.7123**（`summary-p4b-embedding3way-20260919T112926Z.md`）→ 满足 spec Phase 4 验收（mmarco ≥0.94 / cmedqa ≥0.70），但需把 `document_chunks.embedding` 由 `vector(768)` 迁到 `vector(512)`，向量列体积降 1/3；
   - `dense-bge-base` = `BAAI/bge-base-zh-v1.5`（768 维）：mmarco R@10 **0.9767** / R@1 0.8567、cmedqa R@10 **0.7775** → 公开集更高，且**维度不变、免列迁移**（迁移 `:34` 即 `vector(768)`）；
   - 别名↔模型映射见 `backend/evaluation/baselines/dense.py:18-19`（另有 `dense-bge-m3` = `BAAI/bge-m3`，注册于 `backend/evaluation/run.py:123-126`）；
   - 两者都必须先过 spec Phase 4 的硬门槛（真实用户 query 抽样、不劣化）才能激活；切换后**必须全量重处理**（向量空间不可混用）：`backend/scripts/reindex_all.py`；维度不符时 `pgvector_store.py:124-135` 的 H-1 预检会提前抛出中文指引。
5. **基线复现**：同一数据集（`backend/evaluation/datasets/`，registry 定义 mmarco/cmedqa/financeqa/crudrag）、同一份分块产物，**重复 3 次**，记录均值与极差。单次结果不可用（实测）：同一 financeqa hybrid R@10 三次为 **0.8057 / 0.6033 / 0.8057**（极差 **20.2pt**），R@1 为 0.2024 / 0.0238 / 0.2024（`financeqa-hybrid-20260919T{064518,154525,234540}Z.json`，n_queries=84）。
   - **口径警告（v2.1）**：spec Phase 2 把 0.603 那次归因于「无词典 `zh` 配置」，与归档数值完全吻合 → 这 20.2pt 极差**很可能主要是配置状态差异而非随机波动**。故对比实验必须固定并记录 `zh` 的 parser 与词典、embedding 模型、分块参数，否则会把配置差异误当噪声（§2.1 目标 5）。
   - 应用语料侧另有低成本对照探针：`backend/scripts/retrieval_probe.py`（按 ready 文档构造 query，看来源文档是否被召回）。

**验收**：
1. `pg_ts_config` 中 `zh` 的 parser = `zhparser`，且 scws 词典就绪（词典缺失时**不得**启用 `zhparser`，应保持 `simple` + 告警）；
2. `array_length(tsvector_to_array(to_tsvector('zh','机器学习的先修课程是线性代数')),1) > 1`；
3. 同一数据集 3 次运行，hybrid R@1/R@10 **不低于 `max(BM25, dense)`**；spec 给出的量化目标为 Phase 2 后 mmarco R@1 ≥0.5 / cmedqa R@1 ≥0.15，Phase 4 后 mmarco R@10 ≥0.94 / cmedqa ≥0.70（若未达标，给出差距缩小的量化值与极差，不得用单次结果充数）；
4. 对比实验记录必须包含当次的 `zh` 配置状态、embedding 模型与分块参数（v2.1 新增）；
5. `alembic heads` 输出**单条**（历史事故：双 head 导致启动迁移卡死）；
6. `ruff` / `mypy` 零新增。

### 7.2 一期（P1）：chunk 级概念标注（收窄版）

**新模块**：`backend/app/core/concept_extractor.py`。

**概念结构（零 Schema 改动，两个键）**：

- `concept_names: ["A", "B"]`（字符串数组，便于表达与后续查询）；
- `concepts: [{"name": str, "confidence": float, "start_char": int, "end_char": int}]`（带坐标，复用 §4 发现 3，供回查原文/高亮）。

**过滤查询规则（写进文档与单测）**：对象数组上**禁止** `?|`（实测恒 0 行）；一律用 `@>`：`chunk_metadata @> '{"concepts":[{"name":"X"}]}'` 或 `chunk_metadata @> '{"concept_names":["X"]}'`。

**改造点**：

1. `document_service.py:256`–`:271` 之间新增 `concept` stage，失败仅 WARN + 计数器 + `concepts=[]`；
2. `parse_span_service.py:28 STAGE_ORDER` 插入 `"concept"`（位于 `"chunk"` 与 `"embed"` 之间；`:118` 的 cascade 标记依赖该顺序）；
3. 前端 `ParseTimeline.vue:96` 的阶段标签表补 `concept`，否则时间线漏渲染；
4. 抽取输入固定为 chunk body；坐标以 chunk 自身 `char_start` + body 内 offset 计算，并对「body == source_content[char_start:char_end]」做实测校验（编辑路径见 `chunk_service.py:227-239`）；
5. **向量注入默认关闭**：先跑影子 A/B——同一份分块产物、同一 DB 快照，对比「当前 embed 文本」vs「追加概念串」的 Recall@k；显著提升才开开关（开关 + 回填重嵌）；
6. **若开启注入**，必须同步改二次嵌入路径 `pgvector_store.py:214-238`（当前只读回 `context_header`，`:229-234`）与 `chunk_service._reindex_chunk`（`:242-259`），否则编辑过的 chunk 会静默丢失概念向量；
7. 概念噪声控制：单 chunk 词频的高频词多为领域泛词，需 (a) 文档级 DF 上限（跨 chunk 出现率过高者降权/剔除）、(b) 可插拔领域词典/停用词、(c) top-N ≤ 8（膨胀约束，§5.1 实测）。

**检索侧消费（一期即可用）**：

- 预过滤：`@>` 形式（GIN 命中，实测 Bitmap Index Scan）；
- 查询扩展：query 经 jieba + 同义词（二期本体产物）扩展后再检，属缺口③ 的语义侧补充，但**排在第 0 步之后**。

**验收（全部可执行）**：

- 功能：上传后 `chunk_metadata ? 'concepts'` 非空；`preview-chunking`（`api/document.py:63`，`allow_embed=False` 见 `:106`）返回概念预览，且与入库结果一致（同一 `run_chunking_chain` 路径）；
- 索引：真实表上 `EXPLAIN (ANALYZE)` 断言 `chunk_metadata @> ...` 出现 **Bitmap Index Scan**（不得是 `document_chunks` 上的 Seq Scan）；
- 质量：`backend/evaluation/chunking_eval.py` 同一数据集 Recall@k（**nDCG 在检索评测已可用**：三份归档 summary 报表均有 `nDCG@10` 列、JSON 有 `metrics.ndcg`；若要在 chunking_eval 也输出，只需在其结果字典补 `ndcg@{1,5,10}` 键，`:188-195`，属一行改动）；对比必须同一分块产物、同一 `zh`/embedding 配置状态；
- 门禁：`ruff`/`mypy` 零新增；单测覆盖抽取、坐标校验、失败兜底（WARN+计数）、`@>` 过滤 SQL。

### 7.3 二期（P1.5）：课程级 KG + 本体归纳

**前置**：按 Competency Questions（`semantica/semantica/ontology/competency_questions.py:42`）先写 10 条能力问题（如「X 的先修概念是什么」「概念 Y 出现在哪些文档」），作为本体设计的功能需求与验收依据。

**任务接线**：

- `task_worker.py:149-153`（`document_auto_tag`, `timeout=120`）之后新增 `document_ontology` 分支，超时常量对齐 `CLASSROOM_TASK_TIMEOUT_SEC`（`:22`，默认 3600），建议 1800s；**未接线时 `else: raise ValueError`（`:154-155`）会直接失败**；
- 入队点在 `_run_document_process` 尾部的 auto_tag 入队处（约 `:244-255`，`create_async_task` + `enqueue`），payload 含 `doc_id`、`course_space_id`，`skip_if_done` 语义对齐；
- `metrics.py` 按 task status 聚合（`:39-63`），无需额外接线。

**流水线（自底向上，五步）**：

```
1. 汇总   课程内全部文档的 chunk concepts（一期产物）
2. 对齐   跨文档概念归一：规范化 + Jaccard 词重叠（EntityLinker 思路，
          semantica/semantica/context/entity_linker.py）
3. 关系   课程内概念共现统计 → KG 边（0 LLM，对应 relation_extractor 的
          cooccurrence 档）
4. 归纳   类层级 + SKOS 关系（上位/下位/相关）确定性推导
          （OntologyEngine.generate_from_graph 6 阶段思路，
          semantica/docs/guides/ontology.md）
5. 落库   ontology_concepts / ontology_relations（KnowledgeGraph 极简三件套
          为设计蓝本，semantica/semantica/kg/knowledge_graph.py:21）
```

**表设计要点**（UUID PK、`_utcnow_naive`，与现有约定一致；全部走 Alembic）：

- `ontology_concepts`：`id, user_id(FK, NOT NULL), course_space_id(FK, 可空), name, canonical_name, concept_type, confidence, status(active/pending/stale), occurrence_count, source_doc_ids(JSONB), created_at, updated_at`；
- `ontology_relations`：`id, user_id(FK, NOT NULL), course_space_id(FK), source_concept_id, target_concept_id, relation_type(broader/narrower/related/cooccur), weight, confidence, evidence_chunk_ids(JSONB), created_at, updated_at`；**唯一约束** `(user_id, source_concept_id, target_concept_id, relation_type)` 防重复；
- `status=pending` 隔离低置信概念（抄 `memory_service.py` MemoryItem 先例），pending 不进检索路径；
- **迁移接线**：`down_revision = "f3a4b5c6d7e8"`（实测唯一 head）；新增后必须复核 `alembic heads` 仍为单条。

**reprocess / 悬垂一致性**：`document_service.py:272` 清旧 chunk 时，同步将受影响概念标 `stale`；概念删除时级联清理关系或标 `stale`（对应 semantica 的 ontology drift 警告，§8）。

**验收**：10 条能力问题可经 `ontology_relations` 回答（如先修关系查询）；课程级跨文档概念链接可查；`document_auto_tag` 不受影响；跨用户数据不可见（租户隔离单测）。

### 7.4 三期（P2）：检索期图扩展

**改造点**：`pgvector_store.py:263` `search()` RRF 融合之后增加可选图扩展步；**新增显式概念过滤参数**（`:263-273` 当前无任何过滤参数），经 `rag_engine.retrieve`（`:458-484`）的 `retrieval_config` 贯通；默认关闭（对齐 `PIPELINE_V2_ENABLED` 双轨哲学）。

- 种子 = top-k 向量命中中的概念；BFS 沿 `ontology_relations` 扩展，**`max_hops=2` 起步**（`graphrag.md` 警告）；先扩到 chunk id 再参与融合，规模受 `top_k` 约束；
- 最终分 = 向量相关度与图连通度透明混合（`hybrid_alpha` 小权重起步）；
- **扩展 token 预算封顶**：复用 `document_bundle.py` 的公平预算分配；
- 启用条件：仅课程级/跨文档查询；单文档 QA 不启用。

**验收**：课程级跨文档查询的 Recall@k 提升（`backend/evaluation/ragas_eval.py`）；扩展 token 用量有上限且可观测（Langfuse trace 对照）。

### 7.5 附带小改动：画像阶段增加领域类型判定

`chunk_strategy.py:78` `profile_document` 当前只看结构特征（标题级/章节数/代码行），建议增加 `domain` 判定（数学/计算机/语言/法律…）。两个用处：① 指导 `select_chunking_chain`（`:140`）选链；② 决定一期概念抽取用哪个领域词典。呼应 Competency Questions 思路——先想清楚要回答什么问题，再决定建模深度。

---

## 8. 风险与对策

| 风险 / semantica 警告（来源） | 本项目对策 |
|---|---|
| **静默降级**（v2 新增）：抽取失败只是空概念；`zh` 降级只在首次探针 WARNING 一次（`pgvector_store.py:41-61`，结果进模块级缓存） | 所有降级路径一律 WARN + 计数器；验收里对「降级未发生」写断言（§7.1 验收 1-2、§7.2 失败兜底单测） |
| **索引不被使用**（v2 新增实测）：`chunk_metadata->'concepts' ?\| …` 对对象数组恒 0 行且走 Seq Scan | 一律 `@>`；验收断言 Bitmap Index Scan |
| **元数据膨胀**（v2 新增实测 +540 B/chunk） | top-N ≤ 8；必要时一期只存 `concept_names`，坐标细节留二期表 |
| **编辑路径不一致**（v2 新增）：`reindex_chunk`（`pgvector_store.py:214-238`）与 `chunk_service._reindex_chunk`（`:242-259`）是第二条嵌入路径 | 概念进入 embed 文本时同步改两处，并加单测 |
| **部署顺序歧义**（v2 新增，v2.1 实测）：init 脚本（`init-zhparser.sql:11-15`）与迁移（`f1a2b3c4d5e6:53-55`）都建 `zh`；已有卷上 init 的 `IF NOT EXISTS (cfgname='zh')` **静默无操作**；直接 DROP 配置又被表达式索引依赖阻塞 | §7.1 第 2 步：先 `DROP INDEX ix_document_chunks_content_fts` → `DROP CONFIGURATION zh` → `CREATE ... PARSER = zhparser` → 重建索引（路线 A/B 任选）；`alembic heads` 单条自检 |
| **无词典 `zhparser` 反而更差**（v2.1 新增，spec Phase 2 实证）：financeqa hybrid R@10 0.806 → 0.603 | §7.1 第 3 步把「parser 就绪」与「词典就绪」一起断言；词典缺失时保持 `simple` + 告警，不启用无词典 `zhparser` |
| **多租户 / 悬垂**（v2 新增） | 二期表带 `user_id`；关系唯一约束 + `stale`/级联清理 |
| "GraphRAG retrieval quality depends heavily on graph quality, consistent entity linking, and meaningful relationships"（`docs/guides/graphrag.md` L66） | 概念带 `confidence` + `status=pending` 隔离（抄 `memory_service.py` 先例）；pending 不进检索路径 |
| "Larger hop counts exponentially increase the amount of retrieved context… Start with 2-3 hops"（`graphrag.md` L70） | 三期 `max_hops=2` 起步（semantica `context/context_retriever.py:177` 自身默认 `max_expansion_hops=2`）；先扩 chunk id 再融合，token 预算封顶 |
| ontology drift：「When new entity types appear in your graph, the ontology becomes stale unless you regenerate or incrementally update it」（`docs/guides/ontology.md`） | 二期增量归纳；`document_service.py:272` 清旧 chunk 处同步标 `stale` |
| over-modeling：「Don't create 50 classes when 10 would suffice」（`docs/guides/ontology.md`） | 一期只做概念标注不建类层级；二期限 10–20 个类，以能力问题收敛 |
| LLM 成本失控 | 分级：第 0 步与一期本地 0 LLM、二期确定性归纳 0 LLM；仅精炼步骤走 LLM，且照抄 `document_auto_tag`（`document_tag_service.py:210`）的编号传参省 token |
| 「不当用」第 5 条："Cases where the overhead exceeds the complexity of your domain"（`docs/guides/ontology.md` When-Not-To-Use） | 一期增量成本须可证明为「零 Schema + 一次链后线性扫描」（§5.1）；三期默认关闭、仅课程级查询启用（§5.3） |
| 范围蔓延成「重做知识图谱」 | 严格按 §2.2 非目标；D（ontology chunker）暂缓，需单独评审 |

---

## 9. 与现有文档/特性的关系

| 对象 | 关系 |
|---|---|
| [semantica-integration.md](semantica-integration.md) | 该文覆盖溯源（PROV-O 哈希链）/决策/冲突/规则四个方向，其 P3「知识点实体消歧图谱」为可选项；**本文将该选项具体化为分阶段方案**。两文非目标一致（不引整包、不强制 Neo4j/RDF）。该文的本地镜像路径已同步更正为 `semantica/`（包体 `semantica/semantica/`） |
| WeKnora M2 自适应分块（`chunk_strategy.py` / `chunking_pipeline.py`） | 一期不改分块链本身，只在链后挂概念标注；D 若要启用也走同一链式降级架构 |
| WeKnora M3 长期记忆（`memory_service.py`） | 借鉴其 pending 隔离与词法召回的「0 LLM on query path」哲学 |
| `document_auto_tag`（`task_worker.py` / `document_tag_service.py:210`） | 二期任务接线与 LLM 成本控制的直接先例 |
| 评测框架（`backend/evaluation/`） | 第 0 步/一期的量化验收工具；**检索评测已输出 recall / MRR / `nDCG@10` / ctx_precision**（`harness.py:55`、`:96`；三份 summary 报表均有 `nDCG@10` 列），只有 `chunking_eval.py:188-195` 未落 nDCG 键（一行改动）；`ragas_eval.py` 另报 context_recall/faithfulness |
| [rag-retrieval-optimization.md](../../compose/spec/rag-retrieval-optimization.md) | **第 0 步的执行单**（spec §0：Phase 0/1/3/5 已完成或已就绪，Phase 2/4 **激活未完成**）。本文与之的关系：不重做，只补「已有卷 `zh` 收敛」「词典就绪断言」「embedding 选型决策」三个缺口，并把基线口径（配置状态 × 3 次重复 + 极差）写进验收 |
| 洋葱管线 PIPELINE_V2 | 不侵入；三期图扩展若进管线，以新插件 + 开关接入 |

---

## 10. 参考来源汇总

### 10.1 本项目源码锚点（2026-10-13 复核）

| 主题 | 锚点 |
|---|---|
| 上传编排 / 入库主函数 / chunk↔embed span 边界 / 清旧切片 | `backend/app/services/document_service.py:64` / `:174` / `:256`–`:271` / `:272` / `:274` |
| 解析工厂 / 页眉页脚剔除 | `backend/app/core/document_parser.py:446` / `:184` |
| 文档画像 / 策略链选择 / 五法则校验 | `backend/app/core/chunk_strategy.py:78` / `:140` / `:169` |
| 链执行器 / 链内去重（候选层与最终层） | `backend/app/core/chunking_pipeline.py:42` / `:93` / `:129` |
| 三种分块器 / 父子块键 / 去重函数 | `backend/app/core/chunker.py:185` / `:388` / `:638` / `:712-739`（`parent_id` `:726`、`parent_text` `:727`）/ `:747` |
| 向量库 add_chunks（向量输入/维度预检/meta 自动入 JSONB） | `backend/app/core/pgvector_store.py:100` / `:107-112` / `:124-135` / `:139` |
| 二次嵌入（编辑重嵌） | `backend/app/core/pgvector_store.py:214-238`；`backend/app/services/chunk_service.py:242-259` |
| 混合检索 search（签名/SQL/过滤）与 fts 探针 | `backend/app/core/pgvector_store.py:263`（`:263-273`、`:316-353`）/ `:41-61` |
| 检索主链路调用与参数贯通 | `backend/app/core/rag_engine.py:458-484` |
| span 阶段顺序 / 前端阶段标签 | `backend/app/services/parse_span_service.py:28`、`:118`；`frontend/src/components/ParseTimeline.vue:86-94`（`LABELS` 表）、`:96`（`stageLabel`） |
| 预览分块接口（allow_embed=False） | `backend/app/api/document.py:63`、`:99-106` |
| 任务队列 / 分支与超时 / auto_tag 入队 | `backend/app/core/task_worker.py:22` / `:137` / `:149-155` / `:244-255` |
| 自动打标（LLM 后处理先例） | `backend/app/services/document_tag_service.py:210` |
| 记忆词法召回（pending 隔离先例） | `backend/app/services/memory_service.py:96` / `:119` |
| ORM 模型（Document / DocumentChunk） | `backend/app/db/database.py:107` / `:315` |
| pgvector 建表迁移（列维度 / HNSW / zh 配置 / 表达式 GIN / metadata GIN） | `backend/alembic/versions/f1a2b3c4d5e6_add_pgvector_chunks.py:34` / `:45` / `:53-59` / `:71` |
| 当前 alembic 唯一 head | `f3a4b5c6d7e8`（源码解析 27 个迁移文件所得，与 `alembic_version` 表实测一致） |
| zhparser 部署资产 | `deploy/postgres/init-zhparser.sql:7`、`:11-15`；`deploy/postgres/Dockerfile:49`；`docker-compose.yml:10-11` |
| embedding 配置 | `backend/.env.example:17`（`EMBEDDING_MODEL=shibing624/text2vec-base-chinese`）、`:19`（`EMBEDDING_DIMENSION=768`）；`backend/app/config.py`（`settings.embedding_dimension`） |
| jieba 依赖 | `backend/pyproject.toml:37` |
| 评测框架 | `backend/evaluation/`（`chunking_eval.py`、`ragas_eval.py`、`harness.py`、`datasets/`）；`run.py:123-126` 注册 `dense-bge`/`dense-bge-base`/`dense-bge-m3` |
| embedding 候选模型别名 | `backend/evaluation/baselines/dense.py:18-19`（`BGE_ZH_SMALL = "BAAI/bge-small-zh-v1.5"`、`BGE_ZH_BASE = "BAAI/bge-base-zh-v1.5"`）、`:22`（`BGE_M3`） |
| 第 0 步执行单（既有 spec） | `docs/compose/spec/rag-retrieval-optimization.md`（§0 进度快照 / §3 Phase 0-5 / §6 验收总表） |
| 重处理 / 检索探针 / 破坏性列迁移脚本 | `backend/scripts/reindex_all.py`、`backend/scripts/retrieval_probe.py`、`backend/scripts/embedding_migration_bge_small_zh.sql` |
| 召回门禁 CI | `.github/workflows/retrieval-eval.yml`（+ `baseline.json`） |

### 10.2 v2 实测数据与复现命令（2026-10-13，库 `study_copilot`）

1. **`zh` 配置的解析器**（若输出 `prsname = default`，说明 FTS 中文通道未生效）：

```sql
SELECT c.cfgname, p.prsname AS parser
FROM pg_ts_config c JOIN pg_ts_parser p ON p.oid = c.cfgparser
WHERE c.cfgname IN ('zh','simple','english');
SELECT count(*) FROM pg_ts_parser;                    -- 实测 1（仅 default）
SELECT array_length(tsvector_to_array(to_tsvector('zh','机器学习的先修课程是线性代数')),1);  -- 实测 1
```

2. **对象数组上 `?|` 恒 0 行、`@>` 走 Bitmap Index Scan**（20 000 行临时表，concepts 为对象数组）：

```sql
EXPLAIN (ANALYZE, COSTS OFF) SELECT count(*) FROM tmp WHERE chunk_metadata->'concepts' ?| ARRAY['概念1'];
-- Seq Scan，Filter 命中 0 行，Rows Removed by Filter: 20000
EXPLAIN (ANALYZE, COSTS OFF) SELECT count(*) FROM tmp WHERE chunk_metadata @> '{"concepts":[{"name":"概念1"}]}'::jsonb;
-- Bitmap Index Scan on tmp_meta_gin（+ Bitmap Heap Scan）
```

3. **元数据膨胀**（同一 20 000 行实验，5 条概念对象/行）：`pg_column_size(chunk_metadata)` 均值 **142.7 B → 682.7 B**（+540 B/chunk）；GIN **2952 kB → 3720 kB**（+768 kB，≈ +38 B/行）。
4. **当前数据规模**：`document_chunks` 1804 行 / 16 文档；平均 `chunk_metadata` 0.75 kB；表堆 9608 kB、`ix_document_chunks_metadata` 3096 kB、`pg_total_relation_size` 1253 MB。
5. **`documents` 租户/课程列**：`user_id` NOT NULL、`course_space_id` 可空。
6. **评测归档**（`backend/evaluation/results/`）：`summary-20260919T{064518,154525,234540}Z.md`、`mmarco|cmedqa|financeqa-{bm25,dense,hybrid,hybrid-rerank}-20260919T*.json`、`summary-p4-embedding-20260919T065427Z.md`、`summary-p4b-embedding3way-20260919T112926Z.md`、`chunking-eval-afterfix-20260920.json`、`probe-before/after-20260928.json`、`reindex-compare-20260928.md`。
   - 三份 summary 为 8 列口径（queries / R@1 / R@5 / R@10 / R@100 / MRR@10 / **nDCG@10**）；三次运行的 financeqa-hybrid 逐列为 R@10 = 0.8057 / **0.6033** / 0.8057、R@1 = 0.2024 / 0.0238 / 0.2024、nDCG@10 = 0.4627 / 0.2352 / 0.4627 → R@10 极差 **20.24pt**（`financeqa-hybrid-20260919T{064518,154525,234540}Z.json`，n_queries=84）。
   - 同批归档的「环境说明」原文：「hybrid 评测实例未安装 zhparser：PostgreSQL 全文配置降级为 simple，中文词法通道近乎失效，hybrid 分数为向量主导的 RRF；生产（zhparser 就绪）会更高」（`summary-20260919T064518Z.md:26`、`summary-20260919T154525Z.md:43`）。
7. **`zh` 收敛顺序实测**（2026-10-13，本地库 `study_copilot`；三条探针全部包在 `BEGIN … ROLLBACK` 内，对本机库无副作用）：

```sql
-- (a) 无扩展时显式失败：证明「必须明确报错 + 给安装指引」，不得静默降级
BEGIN; CREATE TEXT SEARCH CONFIGURATION zz_probe (PARSER = zhparser); ROLLBACK;
-- ERROR: text search parser "zhparser" does not exist
-- (b) 配置被表达式索引依赖，不能直接 DROP
BEGIN; DROP TEXT SEARCH CONFIGURATION zh; ROLLBACK;
-- ERROR: cannot drop text search configuration zh because other objects depend on it
-- DETAIL: index ix_document_chunks_content_fts depends on text search configuration zh
-- (c) 先去索引再重建配置：顺序可行（三条语句均成功）
BEGIN;
  DROP INDEX IF EXISTS ix_document_chunks_content_fts;
  DROP TEXT SEARCH CONFIGURATION IF EXISTS zh;
  CREATE TEXT SEARCH CONFIGURATION zh (COPY = simple);   -- 生产替换为 (PARSER = zhparser) + ADD MAPPING
ROLLBACK;
```
8. **embedding 候选的公开集实测**（`summary-p4b-embedding3way-20260919T112926Z.md`，n_queries=300、top_k=100）：`dense-bge`（`BAAI/bge-small-zh-v1.5`）mmarco R@10 **0.9467** / cmedqa R@10 **0.7123**；`dense-bge-base`（`BAAI/bge-base-zh-v1.5`）mmarco R@10 **0.9767** / R@1 0.8567、cmedqa R@10 **0.7775**；基线 `dense`（text2vec-base-chinese）mmarco 0.8300 / cmedqa 0.4585。别名↔模型映射：`backend/evaluation/baselines/dense.py:18-19`。

### 10.3 semantica 源码/文档锚点（本地根 `semantica/`）

| 主题 | 锚点 |
|---|---|
| 本体引擎（自底向上/自顶向下两方向） | `semantica/semantica/ontology/engine.py` |
| 能力问题方法论 | `semantica/semantica/ontology/competency_questions.py:42` |
| 本体当用/不当用清单（5 条）与 pitfalls | `semantica/docs/guides/ontology.md`（「When Not To Use」约 L39–44） |
| ontology_aware 分块是桩 | `semantica/semantica/split/methods.py:1354`（`:1373-1374` 注释原文） |
| 五个 KG 分块器 | `semantica/semantica/split/kg_chunkers.py` |
| 实体/关系数据类型（带字符偏移） | `semantica/semantica/semantic_extract/types.py` |
| NER / 关系抽取方法分级（含 0-LLM cooccurrence） | `semantica/semantica/semantic_extract/ner_extractor.py` / `relation_extractor.py` |
| KnowledgeGraph 极简三件套 | `semantica/semantica/kg/knowledge_graph.py:21` |
| 跨文档实体链接 | `semantica/semantica/context/entity_linker.py` |
| GraphRAG 检索增强与三条警告 | `semantica/docs/guides/graphrag.md`（L66 / L70 / L89-96） |
| 混合检索器（hybrid_alpha + BFS） | `semantica/semantica/context/context_retriever.py`（L20/L32/L177） |
| 抽取工作流总览 | `semantica/docs/guides/semantic-extraction.md` |
| 规模实测 | `semantica/` 镜像：**410,424 行 / 947 个 `.py`** |

---

## 11. 修订记录

| 版本 | 日期 | 变更 |
|---|---|---|
| v1 | 2026-09-24 | 初稿：四插入点评估、三层进入路线、分阶段方案 |
| v2 | 2026-10-13 | 见 §0 第 1–10 条：新增第 0 步（P0）；概念注入降级为影子实验；修正预过滤 SQL 与索引事实；修为可执行的验收；补多租户/悬垂/编辑路径/部署歧义风险；修正 semantica 规模与反模式条数；校正行号与 span/任务接线位置 |
| v2.1 | 2026-10-13 | 见 §0 第 11–14 条：第 0 步对齐既有 spec（不重做，只补三个缺口）；更正「nDCG 未接线」；embedding 选型以 spec 为准并给出 bge-small(512) vs bge-base(768) 的实测权衡；「部署顺序歧义」升级为实测（已有卷静默无操作 + DROP 顺序）；补「无词典 zh 更糟」与词典就绪断言；修正 §1 中 mmarco/financeqa 的指标列错位（R@10 与 nDCG@10 混淆）并补齐三次运行极差与降级态口径 |

*本文档为设计基线。实施过程中若插入点/表名需调整，在 PR 中更新本文并保持「最终定位结论」与「参考来源汇总」同步；行号漂移时按文首来源标注约定的 grep 关键字重新定位。凡新增结论，必须给出可复现证据或明确标注为「待验证」。*

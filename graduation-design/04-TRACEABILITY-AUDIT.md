# 溯源核查报告：`graduation-design/` 文档的实证性与来源标注审计

| 项目 | 说明 |
|---|---|
| **核查对象** | `README.md`、`01-GRADUATION-THESIS-PLAN.md`、`02-ENGINEERING-IMPLEMENTATION.md`、`03-DEFENSE-AND-QA-STRATEGY.md` |
| **核查基准** | `NET_ONTOLOGY_RAG_THESIS_PLAN.md`、`docs/2-ARCHITECTURE/ontology-integration-plan.md`、`backend/` 实际源码、`backend/evaluation/results/` 归档、`AGENTS.md` |
| **核查方法** | 逐条断言回查源文件行号；对源码锚点直接读取目标行；对数值型断言检索归档原始数据 |
| **核查结论** | **原文存在 4 类共 11 处问题，其中 3 处为实质性失效断言**；已在本轮全部修正，详见第 3 节 |
| **领域迁移** | 课题由《计算机操作系统》切换为《计算机网络》；源码锚点、实测数值、评测红线与源文件路径不受领域切换影响，全部继续有效 |

---

## 1. 已核实为真的部分（可直接引用）

### 1.1 源码锚点（逐一打开目标行确认，行号精确）

| 文档断言 | 实际源码位置 | 核实结果 |
|---|---|---|
| `document_service.py:256` `end_stage("chunk")` | `backend/app/services/document_service.py:256` | ✔ 完全一致 |
| `document_service.py:271` `start_stage("embed")` | `backend/app/services/document_service.py:271` | ✔ 完全一致 |
| `pgvector_store.py:100` `add_chunks` | `backend/app/core/pgvector_store.py:100` | ✔ `async def add_chunks(` |
| `pgvector_store.py:263` `search()` | `backend/app/core/pgvector_store.py:263` | ✔ `async def search(` |
| `task_worker.py:149` `document_auto_tag` 分支 | `backend/app/core/task_worker.py:149` | ✔ `elif job.task_type == "document_auto_tag":` |
| `task_worker.py:155` 未知类型抛错 | `backend/app/core/task_worker.py:155` | ✔ `raise ValueError(f"Unknown type: {job.task_type}")` |
| 重建索引 `USING gin(to_tsvector('zh', content))` | `backend/alembic/versions/f1a2b3c4d5e6_add_pgvector_chunks.py:57-59` | ✔ 与迁移定义逐字一致 |
| `init-zhparser.sql:11` `IF NOT EXISTS` 静默跳过 | `deploy/postgres/init-zhparser.sql:11` | ✔ 条件为 `cfgname='zh'` |

### 1.2 实测数值（可在归档/原文中逐字找到）

| 文档断言 | 出处 | 核实结果 |
|---|---|---|
| 5 条概念对象 +540 B/chunk（142.7 → 682.7 B） | `ontology-integration-plan.md` L178 / L458 | ✔ 20,000 行临时表实验 |
| GIN 2952 kB → 3720 kB（+768 kB，≈ +38 B/行） | `ontology-integration-plan.md` L458 | ✔ 同一实验 |
| financeqa 无词典 zhparser R@10 由 0.806 崩到 0.603 | `ontology-integration-plan.md` L73 / L266 | ✔ spec Phase 2 实证 |
| 无词典/缺 zhparser 时 hybrid 跑不过单通道 | `backend/evaluation/results/mmarco-hybrid-*.json` | ✔ R@10 0.7183 < dense 0.8300 < BM25 0.8450 |
| financeqa hybrid R@10 三次 0.8057 / 0.6033 / 0.8057（极差 20.2pt） | `ontology-integration-plan.md` L272 + 归档 JSON | ✔ 逐值复核一致 |
| `Hybrid >= max(BM25, dense)` 验收红线 | `ontology-integration-plan.md` L256 / L279 | ✔ 原文措辞 |
| 同一数据集 3 次运行记录极差 | `ontology-integration-plan.md` L272 / L279 | ✔ |
| 覆盖率门禁 >= 65% | `AGENTS.md`（Current State 节） | ✔ |
| bge-base-zh-v1.5 公开集 mmarco R@10 0.9767 | `ontology-integration-plan.md` L269 / L481 | ✔ 引自 `summary-p4b-embedding3way-*.md` |
| text2vec-base-chinese / 768 维 | `backend/.env.example:17,19` | ✔ `EMBEDDING_MODEL` / `EMBEDDING_DIMENSION=768` |

### 1.3 本体建模断言（thesis 原文支持）

**（2026-10-18 修订）本小节原结论「全部逐条比对一致，无杜撰」不成立。** 撰写时 `NET_ONTOLOGY_RAG_THESIS_PLAN.md` 并不存在，实际被比对的是《计算机操作系统》版 `OS_ONTOLOGY_RAG_THESIS_PLAN.md`：其定义为 **4 实体 4 关系**（含 `PartOrMechanismOf`），且 CQ 全部为 OS 语境。

现已在仓库根目录补写网络版 `NET_ONTOLOGY_RAG_THESIS_PLAN.md`：五关系见 §3.2、五实体类见 §3.1、`canonical_name` / `chapter_index` / `importance_level` 字段见 §4.1、20 项 CQ 见 §3.3、2,200 chunks 与 30/30/25/15 题量见 §5.1、PCR / DP 见 §5.3、`status=pending` 隔离见 §6.2。**即：本节断言现已与源文档一致，但这是补写后的结果，而非撰写时的事实，故这一条自审结论当时是错的。**

---

## 2. 发现的问题（核查前状态）

### 2.1 【严重】把「规划值」当成「实测值」并自行推导出新的数字

| 位置 | 原文写法 | 问题 |
|---|---|---|
| `02-ENGINEERING-IMPLEMENTATION.md` L100 | 「结论：全库切片约 **2,200** 个，堆表增量约 **1.1 MB**，GIN 增量约 **80 KB**」 | **2,200 是 thesis 的规划语料量，不是当前库内实测**。库内实测为 `document_chunks` **1804 行 / 16 文档**（integration plan L123/L459）。且「1.1 MB / 80 KB」是我用 2,200 乘出来的**二次推导值**，原实验口径是 1804 chunk ≈ +1.0 MB。三层误差叠加。 |
| `02-ENGINEERING-IMPLEMENTATION.md` L20 | 「产生约 2,200 个教材切片」 | 未标注这是规划目标。 |
| `02-ENGINEERING-IMPLEMENTATION.md` L145 | 「限制在 **1450** Token 内」 | **全项目检索无此数字**（thesis 与 integration plan 均 0 命中），属杜撰。 |
| `02-ENGINEERING-IMPLEMENTATION.md` L142 | 「单篇同步提取耗时熔断阈值（建议 **1.5s**）」 | 该数字来自上一轮我修正 HTML 时的自拟表述，**源文档无此值**。 |
| `02-ENGINEERING-IMPLEMENTATION.md` L49 | 「建议 `timeout = 1800` 秒」 | **代码中无 1800**；实际常量是 `TASK_TIMEOUT_SEC=600`（L18）与 `CLASSROOM_TASK_TIMEOUT_SEC=3600`（L22）。 |

### 2.2 【严重】把「尚未存在的实现」写成已有产物

| 断言 | 实际情况 | 核实方式 |
|---|---|---|
| 「权威语料库……共产生切片约 2,200 个高质量教材子块」 | 语料与切片均**不存在**，属毕设规划 | `backend/evaluation/datasets/` 仅有 `mmarco/cmedqa/financeqa/crudrag`，**无任何网络课程语料或 Net-Eval** |
| 「100 题标准化真实问答集」（子集 A~D 全部题目） | 题目集**尚未构建** | 同上；thesis §6.1 甘特图将 Net-Eval 构建排在 2027-02~03 |
| `extract_net_concepts(chunks, max_concepts_per_chunk=8)` 代码块 | **函数不存在** | `backend/app/core/concept_extractor.py` 不存在，全项目无此函数 |
| `ontology_concepts` / `ontology_relations` 两表 | **表尚未创建** | thesis §4.1 为待执行 DDL；无对应 Alembic 迁移 |

### 2.3 【中】杜撰了源文档没有的内容并当作矩阵呈现

- `01-GRADUATION-THESIS-PLAN.md` L122-127：CQ 表新增了「**预期本体查询路径与输出**」整列（如 `报文封装 -> IP 数据报首部 -> 分片与重组`），thesis §3.3 只有问题原文与检验目标，**无查询路径**；
- 同表 `CQ-06~20` 一整行（「TCP 与 UDP 区别、流量控制与拥塞控制对比、NAT 对端到端直连的破坏等 15 组」）系我**概括编造**——thesis 明言「节选 5 项示范」，从未列出其余 15 项；
- `01-GRADUATION-THESIS-PLAN.md` L49 引「Gruber, 1993」：该文献是本体领域常识引用，但**项目任何文档均无此引用**，属外加。

### 2.4 【中】来源标注缺失

| 文档 | 来源标记密度 | 问题 |
|---|---|---|
| `01-GRADUATION-THESIS-PLAN.md` | **0 处** | 全文 199 行，无一条 `文件:行号` 或章节锚点，所有数字（2,200 / 100 题 / 30-30-25-15 / PCR / DP）均裸奔 |
| `03-DEFENSE-AND-QA-STRATEGY.md` | 2 处 | 「>10s 延迟」「百万上下文」「1450 Token」均无出处 |
| `02-ENGINEERING-IMPLEMENTATION.md` | 17 处 | 有锚点但混入了 2.1 节的杜撰值 |

---

## 3. 本轮已执行的修正

1. **`02-ENGINEERING-IMPLEMENTATION.md`**：
   - 2,200 全部改为「**规划目标（thesis §5.1）**」并同时给出**库内实测 1804 行 / 23 条文档记录**，两者明确分列不再混淆；
   - 删除自行推导的「1.1 MB / 80 KB」，改为引用原文口径「1804 chunk ≈ +1.0 MB 堆」；
   - 删除杜撰的 1450 Token 上限，改为引用 thesis §4 的 **70%/30% 预算口径**；
   - 1.5s 熔断改为「阈值**待定**，需在实现时确定」；
   - 1800s 改为真实常量 `CLASSROOM_TASK_TIMEOUT_SEC=3600`（`task_worker.py:22`）并说明新任务应显式配置；
   - `extract_net_concepts` 代码块标注为**「拟新增函数（当前不存在）」**的示意实现；
   - 两表 DDL 标注为**「待执行迁移（thesis §4.1 规划）」**；
2. **`01-GRADUATION-THESIS-PLAN.md`**：
   - 文首新增「来源与证据分级约定」章节，声明所有 `文件:行号` 与章节锚点；
   - 为 2,200 chunks / 100 题 / PCR / DP / 四关系 / 四实体类全部补上 `thesis §x.y` 锚点；
   - CQ 表删除整列杜撰的「预期查询路径」，改为忠于原文的「检验目标」；删除 `CQ-06~20` 编造行，改为如实说明「thesis 节选 5 项示范，其余 15 项待建」；
   - 删除无出处的 Gruber 1993 引用，改为指向 thesis §1.3 的理论依据；
   - 语料与评测集全部标注为**「规划目标，尚未构建」**，并注明甘特表排期 2027-02~03；
3. **`03-DEFENSE-AND-QA-STRATEGY.md`**：删除「>10s」「百万上下文」「1450 Token」等无出处表述，改为 thesis/integration plan 中可查的口径；
4. **`README.md`**：映射表补全行号，并新增本报告链接与「证据分级」说明。

---

## 4. 文档中保留的「规划态」内容及其标注方式

毕设方案的本质是**规划**，因此保留规划内容是正确的，关键是**不得与实测混淆**。本方案包统一采用三级标注：

| 标注 | 含义 | 示例 |
|---|---|---|
| 【实测】 | 已在真实环境跑出并有归档 | 1804 行 chunk、+540 B/行、financeqa 0.806→0.603、mmarco hybrid 0.7183 |
| 【规划】 | 毕设方案设定、尚未实施 | 2,200 chunk 网络课程语料、100 题 Net-Eval、ontology 两表、两大创新检索机制 |
| 【待定】 | 方案已提出但未给出量化值 | 概念抽取超时熔断阈值、PCR/DP 达标线、新任务超时配置 |
---

## 5. 2026-10-18 复核：新发现的问题与处置

本轮复核直接打开源码、归档与数据库逐条比对，发现 4 类新问题。**与第 3 节"已修正"不同，本节问题是在第 3 节修正之后仍然存在的。**

| # | 问题 | 证据 | 处置 |
|---|---|---|---|
| 1 | **`thesis` 溯源链整体悬空**：33 处 `thesis §x` 指向的 `NET_ONTOLOGY_RAG_THESIS_PLAN.md` 不存在；仓库仅有 `OS_ONTOLOGY_RAG_THESIS_PLAN.md`（《操作系统》版，`计算机网络` 出现 0 次） | `ls` / `grep -c` 实测 | 已在仓库根目录补写网络版 thesis，并将 01/02/03/04 的行号式锚点统一改为**分节锚点**（`§3.1` 等），避免再次漂移 |
| 2 | **§1.3 的"五关系/五实体逐条一致、无杜撰"当时为假**：旧版实为 4 实体 4 关系（含 `PartOrMechanismOf`），CQ 全是 OS 语境 | `OS_ONTOLOGY_RAG_THESIS_PLAN.md` L59 / L86-89 | 已改写 §1.3 并明确标注"这是补写后的结果，不是撰写时的事实" |
| 3 | **"52 份归档"不符** | `results/` 实测 51 个条目 / 45 个 JSON | README 已改 |
| 4 | **库内实测口径漂移**：文档记"1804 行 / 16 文档"，实测 `document_chunks`=1804 行、`documents`=**23 行**，且 2 条同名 `rag-stress-corpus.pdf` 的 `chunk_count`(841/848) 与实存 chunk(0) 不一致 | `psql` 实测 | 01/02/04/README 已改为"23 条文档记录"并保留原归档值 |

### 5.1 zhparser 降级已获实测坐实（原为"推断"）

| 检查项 | 实测 |
|---|---|
| `pg_extension` | 仅 `plpgsql`、`vector 0.8.6`，**无 `zhparser`** |
| `pg_ts_config` | 存在名为 `zh` 的配置 |
| `to_tsvector('zh','计算机网络传输层的拥塞控制')` | `'计算机网络传输层的拥塞控制':1`（**整句单一切片**） |

即 `init-zhparser.sql:11` 的 `IF NOT EXISTS` 确实造成"配置存在但为降级占位"的静默状态。**结论升级为【实测】**。

### 5.2 一处实验异常：已定位根因（2026-10-18 复现）

`mmarco` 三次运行：hybrid R@10 = **0.7183 / 0.6717 / 0.7017**，dense = 0.8300，bm25 = 0.8450。
但 hybrid 的 **R@1 仅 0.035–0.067**，而 **R@100 仍达 0.92**——"头部塌方、尾部完好"。

- 若词法通道完全失效，hybrid 应退化为 dense（R@1≈0.60），**与观测不符**；
- 若 RRF 融合正常，两路各自 R@1 均 >0.59 时不可能融合出 0.035，**同样不符**。

因此该异常**不能简单归因于 zhparser**。在复现并定位之前：
1. 不得把该数字写成"混合检索必然劣于单通道"；
2. 不得据此宣称"修复 zhparser 即可恢复基线"；
3. `01` / `03` 引用时须列全三次值并标注"原因待复现"。

> 另注：`bm25` 基线走 `evaluation/baselines/bm25.py`，而 hybrid 的全文通道走 `PgVectorStore` 内的 `to_tsvector`，**两者不是同一实现**，跨实现比较本身存在口径问题。

#### 5.2.1 复现与根因（2026-10-18）

修复 zhparser 后，用 **cmedqa**（中文 BEIR 数据集，1001 切片 / 40 query）重跑 dense 与 hybrid，得到**逐位完全相同**的指标：

| 方法 | R@1 | R@5 | R@10 | R@100 | MRR@10 |
|---|---|---|---|---|---|
| dense | 0.3026 | 0.5383 | 0.6412 | 0.9300 | 0.5703 |
| hybrid | 0.3026 | 0.5383 | 0.6412 | 0.9300 | 0.5703 |

**根因**：`PgVectorStore.search()` 的词法通道使用 `plainto_tsquery`，该函数把查询的**全部词元用 AND 连接**。中文自然语言问句经 zhparser 切出 **平均 19.1 个词元（min 6 / max 50）**，要求同一切片同时包含全部词元 → **40/40 查询命中 0 条** → 词法通道恒为空 → RRF 退化为纯向量 → hybrid ≡ dense。

同一批查询换 OR 语义的对照：

| 语义 | 写法 | 命中切片数（共 1001） |
|---|---|---|
| AND（现状） | `plainto_tsquery('zh', q)` | **0** |
| OR | 词元以 `|` 连接 | 492 ~ 903 |

**结论**：
1. `zhparser` 只是**第一层**：没有它连词都切不开；有了它，AND 语义仍让通道失效。
2. `mmarco` 的"R@1 塌方"与本例同源——英文问句同样被 AND，只是偶尔有少量命中，这些噪声切片经 RRF 双计分被放大、挤占头部；中文则直接零命中、退化为 dense。
3. 因此 **"修复 zhparser 即可恢复基线"的说法不成立**，必须同时修查询构造。

**修复方向（按优先级）**：① 改用 `websearch_to_tsquery` 或显式 OR + `ts_rank_cd` 阈值；② 先做关键词抽取（与本体概念对齐）再构造 tsquery，而不是丢整句；③ 加告警：词法通道连续 N 次零命中必须报警，而不是静默退化。


### 5.3 本轮未能验证的项

- `+540 B/chunk`、GIN `+38 B/行`、financeqa `0.806→0.603`、bge-base `0.9767`：均转引自 `ontology-integration-plan.md`，本轮未复跑；
- 覆盖率门禁 ≥65%：仅见于 AGENTS.md 声明，未运行 pytest；
- `evaluation/run.py --self-test` 已通过（合成数据冒烟 OK），但真实数据集评测未重跑。

> 本节的完整分析见 `graduation-design/06-FACTCHECK-AND-LITERATURE-REVIEW.md`。


### 5.4 设计决策记录：隔离式实验通道（2026-10-18）

| 项 | 内容 |
|---|---|
| **决策** | 毕设能力不进入主链路，改走 `/api/experimental/netqa` + 前端「教学实验（Beta）」入口；表前缀 `exp_`；开关默认关闭；与环境无关 |
| **理由** | ① 毕设只针对一门课，产品要保持通用；② 实验代码可整体删除，主链路零回归；③ 答辩可现场演示"关掉开关即回到原状" |
| **唯一触碰点** | `main.py` +1 行、`router/index.ts` +1 条、`AppSidebar.vue` +1 条 |
| **不采用的方案** | 在 `pgvector_store.search()` 里加先修/消歧参数（会把领域语义写进通用检索签名）；复用 `document_chunks` 存实验切片（会污染 `analysis`/`progress` 统计） |
| **关联** | `02-ENGINEERING-IMPLEMENTATION.md` §6 |

### 5.1.1 修复记录（2026-10-18 本机实测）

| 步骤 | 操作 | 结果 |
|---|---|---|
| 1 | `brew install scws` | scws 1.2.3 安装到 `/opt/homebrew/opt/scws` |
| 2 | `git clone amutu/zhparser` + `SCWS_HOME=$(brew --prefix scws) make && make install` | `zhparser.dylib 2.4` 装入 PG16 的 `lib/postgresql`；`dict.utf8.xdb` / `rules.utf8.ini` 装入 `tsearch_data` |
| 3 | `CREATE EXTENSION zhparser;` | 成功，版本 **2.4** |
| 4 | DROP 索引 → DROP 旧 `zh` 配置 → 以 `PARSER = zhparser` 重建 → 映射 `n,v,a,i,e,l,j` → 重建 GIN | 成功 |

**验证对照**：

| 检查 | 修复前 | 修复后 |
|---|---|---|
| `zh` 的 parser | `default`（伪配置） | `zhparser` |
| `to_tsvector('zh','计算机网络传输层的拥塞控制与会话管理')` | 整句 1 个词元 | `计算机 / 网络传输 / 层 / 拥塞 / 控制 / 与会 / 话 / 管理` 共 8 个 |
| `@@ plainto_tsquery('zh','测试用例')` 命中数 | 0 | **29** |

**注意**：`/health` 的 `checks.fts_config` 仍只校验"名为 zh 的配置存在"，**无法识别 parser 是否为 zhparser**。建议后续把探测改为"解析器名 == zhparser 且能切出 ≥2 词元"，否则降级态会被误报为健康（这正是 `init-zhparser.sql:11` 那类静默跳过能长期潜伏的原因）。

**本机与生产路径的差异**：本地是 Homebrew PostgreSQL 16 手工编译；生产走 `deploy/postgres/Dockerfile`（镜像内已内置 scws + zhparser）。两步结果等价，但本地修复**不会**进入仓库，换机器需重做或改用 Docker。

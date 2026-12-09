# 三类本体融合与主链路闭环 · 实际进度与验收跟踪表

> **本文是活文档**：每完成一个 Step / Gate 就回填对应行，并在文末「执行更新日志」追加一条记录。
> 与 [unified-ontology-optimization-plan.md](unified-ontology-optimization-plan.md)（`Approved v1.1`）配套——**方案讲「做什么、怎么判」；本文讲「做到哪、跑出什么数、是否达预期」**，供后续逐阶段审阅使用。

| 属性 | 内容 |
|---|---|
| **跟踪方案** | [unified-ontology-optimization-plan.md](unified-ontology-optimization-plan.md)（`Approved v1.1`，方案 A + 双组对照） |
| **基线提交** | `master @ 6bcc252`（起始 Alembic 单头：`c2d3e4f5a6b7`） |
| **执行分支** | `feat/unified-ontology-wave1`（从 `master @ 6bcc252` 创建，2026-12-08） |
| **最后更新** | 2026-12-09 |
| **总体进度** | Wave 1 核心必做：**10 / 10**（100%）｜Wave 2 推荐衔接：**4 / 4**（100%）｜Wave 3 Phase 4：**3 / 3**（100%） |
| **当前开关状态** | `ONTOLOGY_RAG_ENABLED=false`｜`ONTOLOGY_INFERRED_STORAGE_ENABLED=false`｜`ONTOLOGY_UNIFIED_READ_ENABLED=false`｜`ONTOLOGY_OBJECT_POLICY_ENABLED=false`｜`ONTOLOGY_NEO4J_OUTBOX_ENABLED=false`｜`ONTOLOGY_IR_GUARD_ENABLED=false` |

---

## 状态图例与填写规范（方便后续审阅）

| 标记 | 含义 |
|---|---|
| ⏸️ | 未开始 |
| 🔄 | 进行中 |
| 🔶 | 代码已写完，待实测/补单测/跑门禁 |
| ✅ | 已完成且通过本步验收标准（需附证据） |
| ⚠️ | 已完成但相对方案有偏差（须在 §6 偏差表说明） |
| 🚫 | 被外部依赖阻塞 |
| ➖ | 经评估主动跳过/延后 |

> **每次回填建议包含 4 要素（审阅最快）**：① `commit SHA`（或未提交说明）；② 实际改动的文件/迁移 revision；③ 关键实测命令输出或数字（如单测数、覆盖率、延迟、A/B 指标）；④ 若有未达预期或偏离方案处，记入 **§6 偏差与待审阅清单**。

---

## 1. 总览进度与预期效果仪表盘

| 波次 / 阶段 | 任务数 | 已完成 | 状态 | 本阶段核心预期效果 | 当前实测状态 |
|---|---:|---:|---|---|---|
| **准备期** | 3 | 3 | ✅ | 独立分支就绪、PG 5432 与后端 8000 可达、Alembic 单头确认 | 分支从 `6bcc252` 创建；PG OPEN；`alembic heads/current` 均仅 `c2d3e4f5a6b7`；`/health` 为 `healthy / fts_config=zh / database=ok` |
| **Wave 1 · Phase 0**（基线与观测） | 3 | 3 | ✅ | 主产品 `/api/chat/ask` 100% 落 `qa_logs`；`/api/metrics` 出现本体计数器；`Group-Pub` & `Group-Std` 双组 `P-Base` 基线 JSON 落盘；`CorrectiveGradePlugin` 遵守关闭开关 | 标准图 succeeded、双组基线落盘、Gate 0 全量通过 |
| **Wave 1 · Phase 1**（最小元模型内核） | 3 | 3 | ✅ | `backend/app/ontology/` 独立成核；C1–C3 在 `reasoning.py` / `actions.py` **零重复**；预留应用本体两处扩展位；既有推理/动作单测 100% 等价无漂移 | 双 Profile 真库冒烟通过，Gate 1 全量通过 |
| **Wave 1 · Phase 2**（主检索闭环 + 增量失效 + A/B） | 4 | 4 | ✅ | 主产品问答支持 70/30 先修支架 + 辨析矩阵（不顶掉 Top-3 核心命中）；`scaffold_hit_rate ≥ 30%`、总体 `hit@5/MRR` 不劣化（$\Delta \ge -0.01$）、B/D 机理题正向提升、P95 额外延迟 ≤ +120ms；A1/A2 单边变更触发推理边增量失效 < 500ms；关开关一键回滚 | 通过；A/B 与五红线证据见 §2.2 / §4 |
| **Wave 2 · Phase 3**（指标层 + 权限试点 + Outbox） | 4 | 4 | ✅ | 6 个核心指标经 `MetricRegistry` 统一口径与 `grain`（消除 `Quiz.concept_ids` 扇出虚高）；`GET /api/metrics/catalog` 上线；A1 权限在 3 个入口判定 100% 一致；Neo4j 断连自动入队补偿、恢复后 `lag=0` | Gate 3 全量通过；M3 单头可逆；Outbox 未配 Neo4j 优雅降级 |
| **Wave 3 · Phase 4**（薄 IR + 跨引擎防环） | 3 | 3 | ✅ | 8 类不可变 AST 支持 Python + SQLAlchemy 双后端；T-Box 变更前可预览影响面；跨引擎执行环静态拦截且运行时 `cascade_depth <= 2` 熔断；第 7 个只读 Agent 工具 | Gate 4 全量通过；真库影响预览冒烟通过 |

---

## 2. 预期效果 vs 实测效果对照看板（核心审阅区）

### 2.1 四组系统快照对比（2026-12-08 起点 vs 阶段实测）

| 观测维度 | 2026-12-08 基线实测 | Phase 0 后实测 | Phase 2 后实测 | 预期达成效果 |
|---|---|---|---|---|
| 标准课产品四表 `ontology_builds / concepts / relations / chunk_concepts` | `0 / 0 / 0 / 0` | `3（2 succeeded）/ 503 / 569 / 6,707`；active 图 `C1–C3=0`，CQ `20/20` | `503 / 569 / 6,707`；active 图 `C1–C3=0`，CQ `20/20` | 至少 1 门标准课 `succeeded`，四表均有真实数据且 `C1–C3 = 0` |
| 实验侧冻结保护 `exp_netqa_concepts(active) / relations(active) / CQ / C1–C3` | `959 / 1,001 / 20-20 / 0` | `959 / 1,001 / 20-20 / 0`（零变化） | `959 / 1,001 / 20-20 / 0`（Gate 2 复核零变化） | **严格零漂移**（红线 4） |
| 主产品 `qa_logs` (`entry_channel='product_chat'`) | `0` 行（未埋点） | 真库冒烟非流式/流式各 1 行（2/2 写入，`hit_chunk_count=1`，测试用户与日志已清理） | 字段已接 `scaffold_concept_ids`；开关默认关，真机 API 冒烟待启用后执行 | 主路径每次问答 100% 落库，失败不阻断回答 |
| 主产品先修支架命中率 (`rag_scaffold_hit_rate`) | `0%`（未接线） | `0%`（开关关） | Group-Pub `40%` / Group-Std `40%`（A/B 全量问题集） | **≥ 30%**（在计网课程问题集上） |
| 推理边增量失效耗时（单边 A1/A2 变更） | 无（仅全图 `doc_set_hash`） | 无 | std `29.88ms` / pub `30.04ms`（<500ms） | **< 500 ms**，且受影响下游推导边 100% 撤销/重算 |
| Neo4j 同步滞后 (`ontology_neo4j_lag`，Phase 3) | 无观测 | — | `0`（未配置 Neo4j 优雅降级；断连恢复由 Outbox 追平） | 正常为 `0`，断连恢复后 Outbox 自动追平至 `0` |

### 2.2 双组 A/B 检索评测对照表（Phase 0 基线 vs Phase 2 接通后）

> 采样铁律：同问题集、同语料 \`doc_set_hash\`、同 embedding 权重（本地 \`.cache/text2vec-base-chinese\`，768 维）、同 \`fts_config=zh (zhparser)\`、同 \`top_k=5\`、同温度 \`0.0\`。严格 \`@5\` 只计前 5 个核心切片；\`@context\` 计完整增强上下文。

#### A. 主对照实验组 \`Group-Pub\`（公共课《计算机网络（第8版）》· \`netqa_v2_ed8\`）

| 模式 | 严格 hit@5 | 严格 Recall@5 | 严格 MRR@5 | context hit@5 | context Recall@5 | context MRR@5 | 平均上下文切片 | scaffold_hit_rate | C pair@5 | C pair@context | ontology P95 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| \`P-Base / off\` | 0.375 | 0.1121 | 0.2254 | 0.375 | 0.1121 | 0.2254 | 5.00 | 0% | 0% | 0% | 0 |
| \`P-Scaffold\` | 0.375 | 0.1121 | 0.2254 | 0.450 | 0.1400 | 0.2373 | 7.20 | 50% | 0% | 0% | 25.30 |
| \`P-Contrast\` | 0.375 | 0.1121 | 0.2254 | 0.825 | 0.4454 | 0.2942 | 7.38 | 0% | 0% | 70% | 43.33 |
| \`P-Full\` | 0.375 | 0.1121 | 0.2254 | **0.850** | **0.4733** | **0.2827** | 9.57 | 50% | 0% | **70%** | **64.59** |

* 严格 Top-5 四模式完全一致：核心切片始终排在支架/辨析切片之前，满足“不顶掉核心命中”。
* Full context 相对 Off：hit@5 \`+0.475\`、Recall@5 \`+0.3612\`、MRR@5 \`+0.0573\`；B+D context Recall \`0.0825 → 0.3342\`（\`+0.2517\`）。
* C 辨析配对同框率：pair@5 保持 \`0%\`，pair@context \`0% → 70%\`，证明收益来自完整生成上下文而非挤占 Top-5。
* \`scaffold_gain_hit@k=0\`（严格口径无退化）；机制收益以 context Recall 为准。

#### B. 标准课验真组 \`Group-Std\`（标准课 \`ontology_engine='standard'\`，20 题）

| 模式 | 严格 hit@5 | 严格 Recall@5 | 严格 MRR@5 | context hit@5 | context Recall@5 | context MRR@5 | 平均上下文切片 | scaffold_hit_rate | ontology P95 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| \`P-Base / off\` | 0.500 | 0.1967 | 0.2767 | 0.500 | 0.1967 | 0.2767 | 5.00 | 0% | 0 |
| \`P-Scaffold\` | 0.500 | 0.1967 | 0.2767 | 0.550 | 0.2050 | 0.2850 | 7.25 | 40% | 17.87 |
| \`P-Contrast\` | 0.500 | 0.1967 | 0.2767 | 0.500 | 0.1967 | 0.2767 | 5.00 | 0% | 2.54 |
| \`P-Full\` | 0.500 | 0.1967 | 0.2767 | **0.550** | **0.2050** | **0.2850** | 7.25 | 40% | **28.42** |

* Full context Recall 相对 Off \`+0.0083\`；B+D context Recall \`0.1517 → 0.1683\`（\`+0.0166\`）。
* 严格 Top-5 四模式完全一致，无退化；ontology P95 \`28.42ms ≤ 120ms\`。

* P-Base 产物：\`backend/evaluation/results/ontology-baseline-20261208.json\` / \`.md\`。
* A/B 产物：\`backend/evaluation/results/ontology-ab-20261208.json\` / \`.md\`；问题集 sha256、doc_set_hash、embedding/FTS/top_k/temperature 均记录在 JSON。
* 任一模式若全量检索为零切片，A/B 脚本非零退出，不再静默产出全 0 报告。


---

## 3. 逐步骤执行跟踪明细

### 准备期（施工前环境确认）

| 步骤 | 事项 | 状态 | 预期结果 | 实际执行记录（日期 / 输出 / 备注） |
|---|---|---|---|---|
| **Prep-1** | 从 `master @ 6bcc252` 切出 `feat/unified-ontology-wave1` | ✅ | 独立分支干净无冲突 | 2026-12-08：`git switch -c feat/unified-ontology-wave1` 成功；HEAD=`6bcc252d65954d2c25ea8f14202741be5cf12bbc`；用户已有未跟踪文档/草稿保持原位。 |
| **Prep-2** | 确认 PG 5432 在线、`alembic heads` 唯一 head `c2d3e4f5a6b7` | ✅ | `PG OK`，仅 1 个 head | 2026-12-08：`nc -z 127.0.0.1 5432` 成功；后端目录执行 `conda run -n study-c alembic heads/current` 均仅输出 `c2d3e4f5a6b7 (head)`。 |
| **Prep-3** | 启动后端 `8000` 并校验 `GET /health` | ✅ | `status=healthy`、`fts_config=zh` | 2026-12-08：现有 `python run.py` 后台启动（job `bash-23eeef58b2a0414c`）；`GET /health` → `{"status":"healthy","checks":{"fts_config":"zh","chunk_count_sync":"ok","database":"ok"}}`。 |

---

### Wave 1 · Phase 0：基线固化与主链路观测先行（核心必做）

| 步骤 | 事项 | 状态 | 预期效果与硬验收标准 | 实际产出与实测证据（填 commit / 文件 / 实测数） |
|---|---|---|---|---|
| **Step 0.1** | 迁移 M1：`exp_netqa_qa_logs` 增可空列 `entry_channel`、`ontology_profile`、`hit_chunk_count` | ✅ | `alembic upgrade head` 与 `downgrade -1` 均可逆；`alembic heads` 仅 1 头；既有 105 行历史日志保持 `entry_channel='netqa_ask'` 零丢失 | `commit: d0f379f2fece1dabef964f45448d2c17189694cd`<br>`revision: d3e4f5a6b7c8 → c2d3e4f5a6b7`<br>`evidence: 2026-12-08 真库 downgrade 后 total=105/新增列=0；upgrade 后 total=105、entry_channel=netqa_ask 105 行、hit_chunk_count=0 105 行、新增列=3；alembic heads 仅 d3e4f5a6b7c8。pytest 8 passed，ruff 0。` |
| **Step 0.2** | 主链路埋点 + `CorrectiveGradePlugin` 开关止血 | ✅ | ① `ask_question` / `ask_question_stream` 每次问答自动写 1 行 `entry_channel='product_chat'`（失败仅 warning 不阻断回答）；② `GET /api/metrics` 返回新增 `ontology_*` 计数器；③ `CORRECTIVE_RETRIEVAL_ENABLED=false` 时 `CorrectiveGradePlugin` 直接跳过 `retrieval_grader.grade` 仅关闭检索窗口 | `commit: 1fc02048e00851b2164def579954ca5cf3cedb89`<br>`files: chat_service.py / qa_log.py / metrics_counters.py / corrective_grade.py + 3 个测试文件`<br>`evidence: 定向回归 49 passed，metrics/observability 11 passed；全仓 ruff 0，mypy 145 files 0。真库 PostgreSQL 非流式+流式冒烟 2/2 落库（entry_channel=product_chat、hit_chunk_count=1、latency_ms=72/7），测试数据已清理；重启后真实 GET /api/metrics 返回 6 个 ontology_* 计数器且均为 0。` |
| **Step 0.3** | 双组基线建图与快照采集脚本 + **Gate 0** | ✅ | ① 1 门标准课完成 `course_ontology_build`（`ontology_builds.status='succeeded'`，记录概念/关系/覆盖率/CQ）；② `backend/scripts/snapshot_ontology_baseline.py` 产出 `Group-Pub` & `Group-Std` 的 `P-Base` JSON 快照并回填 §2.2；③ `ruff=0` / `mypy=0` / `pytest` 回归全绿 | `snapshot: backend/evaluation/results/ontology-baseline-20261208.{json,md}`<br>`std: course=0acef422… / build=ec3cd271… / 503 concepts / 569 relations(201 active) / 1575 chunks / coverage=96.83% / CQ=20/20 / active C1–C3=0`<br>`pub: 历史首轮 product_eval=unavailable（镜像产品切片0）；experimental hit@5=.325 / Recall@5=.1196 / MRR@5=.1954。当前同口径基线以 ontology-baseline-20261208.{json,md} 为准`<br>`commit: a2a725ba07c60fac0ddc7b9416ff36680f725abc`<br>`gate0: ruff=0 / mypy=0 / pytest=1276 passed,1 skipped,cov=78.32%；前端 vitest/vue-tsc/build 全部 exit 0` |

---

### Wave 1 · Phase 1：最小统一核心元模型 + 应用本体扩展位（核心必做）

| 步骤 | 事项 | 状态 | 预期效果与硬验收标准 | 实际产出与实测证据（填 commit / 文件 / 实测数） |
|---|---|---|---|---|
| **Step 1.1** | 新建 `backend/app/ontology/{__init__,metamodel,identity,constraints,profiles}.py` | ✅ | 完整定义 `SemanticRegime`、`EntityURN`、`Namespace(DomainKind.APPLICATION)`、`RelationImplementationSpec`、`Provenance`、`ConstraintSpec`；提供同构双 Profile 读接口 `ProductCourseProfileReader` 与只读 `NetqaReadOnlyProfileReader`（绝不写 `exp_` 表） | `commit: aa834b1744f56db5294098f33a27c0f6d148ebc0`<br>`files: metamodel.py / identity.py / constraints.py / profiles.py`<br>`evidence: 9 个 Profile 测试通过；真库只读冒烟 std=503 concepts / pub=494 concepts；NetQA 读取延迟 concepts=51.69ms / relations=48.33ms / chunks=16.32ms，均 <80ms；pending 概念已从 chunk 实体链接过滤。` |
| **Step 1.2** | C1–C3 唯一真源收敛（`reasoning.py` & `actions.py` 委托） | ✅ | 消除两处重复手写的 C1–C3 逻辑；`ExpNetqaActionLog.payload` 开始记录 `constraint_versions`；`test_netqa_owl_reasoning.py` 与 `test_dual_role_backend.py` 行为 100% 一致 | `commit: 46ce4de21735af1e72c04745c2b0c3e4a128a466`<br>`files: app/ontology/constraints.py + reasoning.py/actions.py 委托`<br>`evidence: 定向 96 passed；grep 确认 reasoning/actions 无 C1–C3 规则函数或错误分支；审计 payload 回归断言 constraint_versions=C1/C2/C3 1.0.0；ruff/mypy 0。` |
| **Step 1.3** | 补单测 `test_ontology_metamodel.py` + **Gate 1** | ✅ | 覆盖 `EntityURN`、多域 `Namespace`（含 `APPLICATION`）、`RelationImplementationSpec` 序列化与 C1–C3 对拍；`ruff=0` / `mypy=0` / 全量 `pytest` 通过 | `commit: aa834b1744f56db5294098f33a27c0f6d148ebc0`<br>`tests: test_ontology_metamodel.py + test_ontology_profiles.py + 既有 reasoning/actions 对拍`<br>`gate1: ruff=0 / mypy=0 / pytest=1285 passed,1 skipped,cov=78.36%` |

---

### Wave 1 · Phase 2：主检索闭环 + 增量失效 + 双组 A/B（核心必做，最高 ROI）

| 步骤 | 事项 | 状态 | 预期效果与硬验收标准 | 实际产出与实测证据（填 commit / 文件 / 实测数） |
|---|---|---|---|---|
| **Step 2.1** | 迁移 M2：新建 `ontology_inferred_relations`（GIN 索引 `depends_on_edge_keys`）与 `ontology_entity_links`；`ontology_concepts/relations` 补状态机与审核可空列 | ✅ | 单头可逆；不破坏既有 `ontology_*` 与 `exp_netqa_*` 查询；新增开关 `ONTOLOGY_RAG_ENABLED` / `ONTOLOGY_INFERRED_STORAGE_ENABLED` / `ONTOLOGY_UNIFIED_READ_ENABLED` 默认全 `False` | `commit: f3817db6221499c4b82c488946b5a26fdb7ca6a9`<br>`revision: e4f5a6b7c8d9 → d3e4f5a6b7c8`<br>`evidence: 真库 downgrade 后新表=0、基础图计数 503/569/6707 不变；upgrade 后新表=2、GIN=1、单头 e4f5a6b7c8d9；M1+M2 schema tests 4 passed，ruff/mypy 0；.env.example 已记录 6 个默认 false 开关。` |
| **Step 2.2** | `scaffold_engine.py` + `invalidation.py` 同批实现与接线 | ✅ | ① 70/30 Token 预算分配且**不顶掉 Top-3 核心命中**；`pending/rejected` 严格不入支架；② A1/A2 事实变更触发依赖图毫秒级增量撤销 + 2-hop 局部重算（**< 500ms**），审计日志记录 `invalidated_inferred / recomputed_inferred / elapsed_ms`；③ `_swap_graph` 单事务内同步刷新推理边，失败绝不清空既有图谱 | `commit: faaa581ccc9e945d66ad035b10f7269a28da908f`<br>`files: scaffold_engine.py / invalidation.py / reasoning.py / actions.py / course_ontology_service.py`<br>`elapsed_ms: 真库 std 29.88ms（56 recomputed）/ pub 30.04ms（119 recomputed）；全量物化 std 29.37ms / pub 48.44ms；scaffold+invalidation 16 passed，扩展回归 72 passed，ruff/mypy 0。` |
| **Step 2.3** | `OntologyEnrichPlugin` 接入洋葱管线 + `eval_service` A/B + `ChatView.vue` 透传 + `entity_links` | ✅ | ① `AskRequest` / `PipelineState` / `ChatView.vue` 透传 `course_space_id` 与 `ontology_mode`；② SSE 事件顺序（`session → thinking → sources → token/answer → done`）与 `<source index>` 100% 向后兼容；③ `AnswerReflectPlugin` 接入确定性辨析/先修约束清单；④ `POST /api/evaluation/run` 支持同套逻辑 A/B；⑤ 测验/笔记写路径同步落 `ontology_entity_links` | `commit: be03faeb2086ebac1cba746d4726517cd6f65501`<br>`files: pipeline plugin/base/builder + chat/eval API/service + rag mirror bridge + entity_links + ChatView/chat store`<br>`evidence: 后端 1315 passed/1 skipped/cov 78.57%，前端 523 passed + vue-tsc/build 0，ruff/mypy 0；真库 std/pub 均 core=5、ordered=17/21、scaffold_hit=true 且 Top3 保留；镜像文档桥接后 Group-Pub 产品检索可用。` |
| **Step 2.4** | 4 组专项单测 + 双组 A/B 实测报告 + 回滚验证 + **Gate 2** | ✅ | ① 4 个新测试文件全绿（`test_ontology_scaffold_engine` / `test_pipeline_ontology_contract` / `test_ontology_invalidation` / `test_ontology_dual_read_parity`）；② `Group-Pub` & `Group-Std` A/B 达 §2.2 预期门槛并落盘报告；③ 关闭 3 个开关验证主路径瞬间恢复 `P-Base`；④ 五条红线 100% 通过 + 前后端全量门禁全绿 | `commit: 5b757822c6336f894d557d23a4f3bae955eb68ce`<br>`ab_report: backend/evaluation/results/ontology-ab-20261208.{json,md}`<br>`rollback_ok: off 模式与 P-Base 同口径；6 个开关默认 false；插件 no-op 与 SSE/source 契约测试通过`<br>`gate2: 通过；外部审阅复审后严格 Top-5 四模式完全一致，Full context Recall Pub/Std=0.4733/0.2050，ontology P95=64.59/28.42ms` |

---

### Wave 2 · Phase 3：最小指标语义层 + A1 权限下沉 + Neo4j Outbox（推荐衔接）

| 步骤 | 事项 | 状态 | 预期效果与硬验收标准 | 实际产出与实测证据（填 commit / 文件 / 实测数） |
|---|---|---|---|---|
| **Step 3.1** | `metrics_registry.py` + `GET /api/metrics/catalog` + 改造 3 处服务 | ✅ | 6 个核心指标显式声明 `grain / fanout_policy / freshness_sla`；`weak_alerts` 消除 `Quiz.concept_ids` 扇出虚高且输出 `quiz_distinct_count`；`MetricResult` 携带 `data_as_of` / `freshness_ok` / `visibility_scope` | `commit: cd8adb2007137571806707095516330754019d57`<br>`files: metrics_registry.py + api/metrics.py + analysis/dual_role/course_ontology services`<br>`evidence: 6 个指标注册/catalog/freshness/JSON/三处消费测试 6 passed；Quiz 概念 distinct 后按 1/k 分摊；ruff/mypy 0。` |
| **Step 3.2** | `policy.py` + A1 关系审核对象级权限单点试点 | ✅ | 开关 `ONTOLOGY_OBJECT_POLICY_ENABLED`（默认 `False`）；新增产品审核端点 `PATCH /api/courses/{id}/ontology/relations/review`；同一关系对象经实验/教师/产品 3 入口调用权限判定 100% 一致，拦截均落 `validation_passed=False` 审计 | `commit: 23fba7120f0e2a86f03794e139a864aa26aa419f`<br>`files: policy.py + actions.py + experimental/router.py + teacher.py + course_ontology.py`<br>`evidence: 8 个专项用例通过，覆盖三入口一致/学生越权审计/owner-teacher 放行/public teacher-only/flag off 兼容/复合键隔离。` |
| **Step 3.3** | 迁移 M3 `ontology_sync_state` + Neo4j Outbox 补偿 | ✅ | 开关 `ONTOLOGY_NEO4J_OUTBOX_ENABLED`（默认 `False`）；Neo4j 断连时自动入队 `ontology_neo4j_sync`（最多重试 5 次），恢复后 `ontology_neo4j_lag == 0`；未配 `NEO4J_URI` 仍优雅降级不报错 | `commit: 2092f56cdd0373bdbb56e42cfe4881c50e2a102a`<br>`revision: f5a6b7c8d9e0 → e4f5a6b7c8d9`<br>`evidence: 真库 downgrade 后表不存在、upgrade 后单头 f5a6b7c8d9e0；A1/A2/A4 hooks + worker 补偿 + metrics lag；Outbox/权限/指标/动作回归 42 passed，ruff/mypy 0。` |
| **Step 3.4** | 补 2 组单测 + **Gate 3** | ✅ | `test_metrics_registry.py` + `test_ontology_policy_pilot.py` 全绿；全量门禁通过 | `commit: 2a08f8d6842ab3cad7a12ac4cd53c6c42509aa93`<br>`gate3: 1362 passed / 1 skipped / cov 79.11%；前端 523 passed / vue-tsc 0 / build OK；ruff/mypy 0；M3+唯一约束+缓存 epoch 真库可逆。` |

---

### Wave 3 · Phase 4：薄 IR + 跨引擎防环（远期可选）

| 步骤 | 事项 | 状态 | 预期效果与硬验收标准 | 实际产出与实测证据（填 commit / 文件 / 实测数） |
|---|---|---|---|---|
| **Step 4.1** | `backend/app/ontology/ir/{ast,evaluator,impact}.py` + T-Box 影响预检 + `EngineCycleGuard` | ✅ | 8 类不可变 AST 在 Python 与 SQLAlchemy 双后端求值等价；`POST /api/teacher/tbox-extensions/impact-preview` 返回受影响边/规则/指标/Action；静态防环 + 运行时 `cascade_depth <= 2` 熔断 | `commit: 71a413cc5f71df4b9b94b5480d2ea5e79bbe2e2a`<br>`files: ontology/ir/{ast,evaluator,impact}.py + teacher.py + tbox_service.py + task_worker.py + outbox.py`<br>`evidence: AST/SQLite 对拍、Kahn 环检测、depth>2 审计、教师鉴权/只读端点 8 passed；真库 ContrastsWith=149、PrerequisiteOf=219、Concept 类影响边=789。` |
| **Step 4.2** | （可选）ReAct Agent 第 7 只读工具 `OntologyLookupTool` | ✅ | 深度研究模式可查询概念先修链与辨析对，保持全部 Agent 工具严格只读 | `commit: 71a413cc5f71df4b9b94b5480d2ea5e79bbe2e2a`<br>`evidence: 默认 registry 7 工具、并发安全白名单、owner/public/teacher 作用域与越权拒绝测试通过。` |
| **Step 4.3** | `test_ontology_ir_and_cycles.py` + **Gate 4** | ✅ | AST 双后端对拍、影响分析与防环/熔断单测全绿；全量门禁通过 | `commit: 71a413cc5f71df4b9b94b5480d2ea5e79bbe2e2a`<br>`gate4 supplement: commit fef848edafd6cfb2d098bc3553ad09fd73c87e4e；1379 passed / 1 skipped / cov 79.23%；前端 523 passed / vue-tsc 0 / build OK；ruff/mypy 0；真实 Neo4j 演练与 9 项 Medium 修复回归均通过。` |

---

## 4. 质量门禁与五条红线核验台账（每次过 Gate 填一行）

| Gate | 日期 | Commit | `alembic heads` | `ruff` | `mypy` | `pytest` (passed / cov) | 前端 (`vitest` / `vue-tsc` / `build`) | 红线 1–5 核验 | 回滚开关验证 |
|---|---|---|---|---:|---:|---|---|---|---|
| **起点基线** | 2026-12-06 | `6bcc252` | 单头 `c2d3e4f5a6b7` | 0 | 0 | `1218 passed` (SQLite 4 PG-only) | `519 / 0 / OK` | 全绿 | — |
| **Gate 0** | 2026-12-08 | `a2a725b` | 单头 `d3e4f5a6b7c8` | 0 | 0 | `1276 passed / 1 skipped / 78.32%` | `exit 0 / 0 / OK` | R4 冻结计数 `959/1001` 零漂移；R1/R2/R3/R5 无新增行为 | 开关保持 false，纠错插件关闭门控已验证 |
| **Gate 1** | 2026-12-08 | `aa834b1` | 单头 `e4f5a6b7c8d9`（M2 文件已入链，尚未应用） | 0 | 0 | `1285 passed / 1 skipped / 78.36%` | Gate 0 通过，Phase 1 无前端改动 | R4 冻结计数 `959/1001` 零漂移；R1/R2/R3/R5 无新增运行时行为 | 所有 ontology 开关仍默认 false |
| **Gate 2** | 2026-12-08 | `5b75782` | 单头 `e4f5a6b7c8d9` | 0 | 0 | `1315 passed / 1 skipped / 78.56%` | `523 / 0 / OK` | R1/R2 契约测试通过；R3 原子换图测试通过；R4 `959/1001` 零漂移；R5 pending/rejected 隔离测试通过 | off 回滚基线一致；6 开关默认 false |
| **Gate 2 复审** | 2026-12-08 | `2a08f8d` | 单头 `a6b7c8d9e0f1` | 0 | 0 | `1362 passed / 1 skipped / 79.11%` | `523 / 0 / OK` | 严格 Top-5 四模式一致；Full context Recall Pub/Std=0.4733/0.2050；冻结 `959/1001` 零漂移 | off 回滚一致；6 开关默认 false |
| **Gate 3** | 2026-12-08 | `2a08f8d` | 单头 `a6b7c8d9e0f1` | 0 | 0 | `1362 passed / 1 skipped / 79.11%` | `523 / 0 / OK` | R1–R5 全量回归通过；冻结 `959/1001` 零漂移 | 6 开关默认 false；M3/唯一约束/缓存 epoch 可逆；Outbox 未配 Neo4j 零报错 |
| **Gate 4** | 2026-12-09 | `fef848e` | 单头 `a6b7c8d9e0f1` | 0 | 0 | `1379 passed / 1 skipped / 79.23%` | `523 / 0 / OK` | R1–R5 全量回归通过；冻结 `959/1001` 零漂移；IR/防环专项 8 passed；A/B 非延迟指标逐项一致 | `ONTOLOGY_IR_GUARD_ENABLED=false` 默认关闭；关开关保留原任务行为 |

> **五条红线速查（审阅必查）**：
> 1. **R1 来源引用不丢**：答案仍带完整 `sources` 且 `<source index>` 编号连续；
> 2. **R2 SSE 协议不变**：事件集合、顺序、`done` 收尾与前端完全兼容；
> 3. **R3 单事务换图不清空**：建图失败/超时绝不清空既有图谱；
> 4. **R4 论文冻结数据零漂移**：`exp_netqa_*` 冻结行与 `_derived/` 评测产物零改动；
> 5. **R5 Pending 严隔离**：`pending / rejected` 与未放行 `inferred` 绝不进入检索与 Prompt。

---

## 5. 交付物五件套验收进度（对应对比文档 §9.5）

- [x] **交付物 1 · 现状快照表**：基础四组快照已完成（见方案 §1.1）；主产品 `POST /api/evaluation/run` 基线已回填至 §2.2 与 `ontology-baseline-20261208.{json,md}`。
- [x] **交付物 2 · 改动清单**：已定稿（见方案 §4）。
- [x] **交付物 3 · 观测埋点落地**：主路径 `qa_logs` 写入与 `/api/metrics` 本体计数器已接入；真库冒烟证据见 Step 0.2，A/B 指标见 §2.2。
- [x] **交付物 4 · 回归红线与新增用例**：Gate 2 / Gate 3 专项与全量门禁均通过。
- [x] **交付物 5 · 接通前后双组 A/B 报告**：`backend/evaluation/results/ontology-ab-20261208.json` / `.md`。

---

## 6. 偏差、踩坑与待审阅问题登记表

> 执行中如果遇到「方案假设与代码不符」「指标未达预期」「临时权衡取舍」或「希望审阅重点关注的模块」，请记在此表，后续审阅直接从这里切入。

| # | 日期 | 涉及步骤 | 偏差 / 问题描述 | 临时处置或待决选项 | 审阅结论 |
|---|---|---|---|---|---|
| D0 | 2026-12-08 | 方案初始化 | （示例行，开始执行后可替换）真库 `ontology_*` 起始为 0 行，已通过双组对照 `Group-Pub + Group-Std` 化解 | 按方案 §0 拍板 2 执行 | 已确认 |
| D1 | 2026-12-08 | Step 0.2 | 为保证“100% 落库”，主产品 QA 日志采用请求 session 收尾处 await 提交，而非 fire-and-forget `create_task`；失败仍只 warning。`hit_chunk_count` 当前记录暴露给前端的 sources 数（最多 10），不是原始召回总数。 | Phase 0 先建立可证观测基线；Phase 2 接管线时透传原始检索计数并评估是否迁入独立 session/持久队列。 | 待审阅 |
| D2 | 2026-12-08 | Step 0.3 | 实测发现 Group-Pub 的 8 个 `exp_netqa:*` 镜像文档在产品 `document_chunks` 中为 0 行，现有 `run_retrieval_eval` 只查产品切片，直接执行得到空结果；与方案“主产品可直接复用公共课基线”的假设不符。 | Phase 0 同时固化 product_eval 与 experimental_baseline；Step 2.3 已增加按 mirror 文档作用域的 NetQA 检索桥接，公共课主产品检索现可用。 | 已处置 |
| D3 | 2026-12-08 | Step 0.3 | 全量 pytest 启动时的中断任务恢复逻辑误判了真库正在执行的课程建图任务，导致任务 failed、构建行 pending。 | 已停止等待脚本、修正构建行，串行重跑建图成功；后续真库任务与全量 pytest 串行执行。 | 已处置 |
| D4 | 2026-12-08 | Step 0.3 | 标准课首次 active C1 校验发现 2 条违例：种子 `NET_CON_BitError` 类型为 CONCEPT，而实验库同概念为 STATE。 | 修正种子为 STATE，补回归测试并重建标准图；active C1–C3 现为 0。 | 已处置 |
| D5 | 2026-12-08 | Step 1.1 | NetQA Profile 初版把约 7,500 个切片 ID 拉回 Python 拼 IN，真库概念读取约 5s。 | 改为 SQL 子查询 + active join；真库 concepts 51.69ms / relations 48.33ms / chunks 16.32ms。 | 已处置 |
| D6 | 2026-12-08 | Step 2.3 | 公共课 enrichment 冷启动约 242–296ms，热请求实测约 15–170ms（DB 抖动），尚未证明 P95 ≤ +120ms。 | 已加 60s 概念/关系/索引 TTL 缓存、失效清理、按概念代表切片窗口查询与列裁剪；A/B 最终轮 P95 增量满足 ≤120ms。 | 已处置 |
| D7 | 2026-12-08 | Step 2.4 | 原始 scaffold 命中/未命中组间 hit@5 差受题目难度混淆，公共课为负，不能直接解释为支架无效。 | 保留配对增益口径；复审后严格 Top-5 四模式一致、scaffold_gain_hit@k=0，机制收益改由 context Recall 报告（Pub Full +0.3612）。 | 已处置 |
| D8 | 2026-12-08 | Step 2.4 | 旧 40+20 题集只覆盖目标概念，加入先修/辨析金标后部分题缺少标注。 | 重新筛选全部金标可标注的 40+20 题并记录新 sha256；缺失标签仍非零退出，不补造。 | 已处置 |
| D9 | 2026-12-08 | Step 2.4 | 端到端 P95 受本机并发/DB 负载抖动影响，重复运行差值不稳定，不能直接代表 ontology 附加成本。 | 新增每题 `ontology_latency_ms` 与 `ontology_p95_latency_ms`，直接计时 `enrich_context`；复审后 Pub full 64.59ms、Std full 28.42ms。 | 已处置 |
| D10 | 2026-12-08 | 外部审阅修复 | 进程内 TTL 缓存无法在多 worker 间即时失效。 | 新增 `ontology_cache_state` 数据库 epoch；A1/A2/换图/推理重算均原子递增 epoch，Profile 缓存键包含 epoch，跨 worker 下一次读取自动换键。 | 已处置 |
| D11 | 2026-12-09 | Step 4.1 | 存量检索过滤原为手写 SQL/Python 条件，存在口径漂移风险。 | 已迁移到 `ir/filters.py`：pgvector 向量/词法通道、course_ontology_service、scaffold_engine、双 Profile 均复用 IR；raw SQL 编译加括号防止 OR 优先级绕过作用域。A/B 非延迟指标逐项一致。 | 已处置 |
| D12 | 2026-12-09 | Neo4j 真实演练 | 真实环境发现 scope 清理使用无向 MATCH 导致同一条边被计数两次。 | Cypher 增加 `WITH DISTINCT r`；真实演练确认 2 条边清理计数为 2，图库剩余关系数正确。 | 已处置 |
| D13 | 2026-12-09 | 最终代码审查 | OCR + 两轮独立审查发现 9 个 Medium：IR NULL/空布尔/HasRelation 语义、影响预览参数与大小写、Agent 课程作用域与鉴权、任务审计顺序、graph_acyclic 常量。 | 全部修复并补回归；后端 1379 passed/1 skipped/cov 79.23%，前端 523 passed，Ruff/mypy 0，A/B 非延迟指标一致。 | 已处置 |

### 外部审阅整改台账（2026-12-08）

| 编号 | 修复内容 | 验证证据 |
|---|---|---|
| P0-1 | 严格 Top-5 与完整 context 分离；核心切片始终优先；A/B 报告补齐双口径、pair@5/pair@context、ontology/total P95 | Pub/Std 严格 Top-5 四模式完全一致；Full context Recall 0.4733/0.2050 |
| P0-2 | 代表切片窗口查询先过滤文档/低文本/重复/被归并切片，再按概念取 rn=1 | 真库 A/B context Recall 显著提升；Profile 回归通过 |
| P0-3 | inferred 仅读 active；NetQA 逻辑 scope 固定 netqa_v2_ed8；产品概念补 active 过滤；R2/R3 不再强标 strong | stale 不进入支架；冻结计数 959/1001 不变 |
| P0-4 | 产品 approve 补 C1–C3；三审核路由真实鉴权；策略先于对象查询；A4 未配 Neo4j 不空转游标 | 11 个真实 JWT/FastAPI 权限用例通过 |
| P1-1 | weak_alerts 保留作答人次并单列 quiz_distinct_count；freshness 取数据时间；OverviewResponse 保留 metric_results | 20 人同题/freshness/响应字段测试通过 |
| P1-2 | 缓存失效漏口补齐；有界 LRU；数据库 epoch 支持跨 worker 失效 | epoch 递增与 flag-off 失效测试通过 |
| P1-3 | retrieval 三处 document_ids 绑定；NetQA 与产品检索分数量纲归一化 | 参数化 SQL 绑定与混合检索测试通过 |
| P1-4 | Outbox 原子递增、无事务 sleep、revision guard、Neo4j scope 替换/显式删边 | 并发/删边/空转游标测试通过 |
| P1-5 | latency 改为检索+enrichment 总耗时；报告列补齐；前端运行时开关 | 前端 523 passed；ontology P95 64.59/28.42ms |
| P1-6 | inferred 自然键唯一约束；alternate path 重算；依赖查询批量化 | 迁移可逆；增量重算与单次查询测试通过 |
| P2 | EntityURN 兼容旧 namespace/domain 别名与含冒号 local_id；文档/勾选项同步 | metamodel 回归与全量门禁通过 |

---

## 7. 执行更新日志（倒序追加）

> **模板**：`| YYYY-MM-DD | Step X.Y | 完成了什么（改动文件/迁移/测试数/实测指标），下一步是什么，是否请求审阅 |`

| 日期 | 阶段 / 步骤 | 执行摘要与实测证据 |
|---|---|---|
| 2026-12-09 | IR 存量替换 + Neo4j 真实演练 | 提交 `b395ba5`：pgvector/course ontology/scaffold/Profile 过滤全部 IR 化；A/B 非延迟指标与 12-08 完全一致；真实 Neo4j 完成首次同步、scope 替换、显式删边、断连 5 次重试失败（lag=1）、恢复后追平（revision 5/5，lag=0，959 节点/995 关系）。 |
| 2026-12-09 | 最终代码审查修复 | 提交 `fef848e`：9 项 Medium 全部修复（IR 三值逻辑/空布尔/HasRelation、影响预览层级/大小写/候选环、Agent 课程作用域/鉴权、任务审计顺序）；后端 1379 passed/1 skipped/cov 79.23%，前端 523 passed，ruff/mypy 0，A/B 非延迟指标一致。 |
| 2026-12-09 | PR #1 收尾 | CI 全绿（Backend / Frontend / All Tests Passed）；PR #1 已合并，merge commit `ac429f37cd76f825ec3e1e204c71cf5dc1d14a31`；远端 master 已更新，功能分支远端/本地均已删除。 |
| 2026-12-09 | 文档收尾 CI | 文档提交 `3cd7af7bb1150567ea0d7cd4eaa8cda67f385d73` 触发 CI Tests run `48277153347`；Backend Tests、Frontend Tests、All Tests Passed 全部 success，完成时间 `2026-12-09T10:06:51Z`。 |
| 2026-12-09 | Step 4.1–4.3 / Gate 4 | 完成 Wave 3（commit `71a413c`）：8 类薄 IR AST、Python/SQLAlchemy 双解释器、T-Box 影响预览端点、Kahn 静态防环、Outbox cascade_depth 熔断、第 7 个只读 OntologyLookupTool；真库影响预览冒烟通过。 |
| 2026-12-08 | 外部审阅修复 | 完成 P0–P2 整改并提交 `2a08f8d`：严格 Top-5 四模式一致，Pub Full context hit/Recall/MRR=0.850/0.4733/0.2827，Std Full context=0.550/0.2050/0.2850；ontology P95=64.59/28.42ms；前端 523 passed，ruff/mypy 0；冻结 959/1001 零漂移。 |
| 2026-12-08 | 原计划复核 | 补齐计划指定的 `test_ontology_dual_read_parity.py`（2 passed）；Wave 1/2 全部 Step 完成，Wave 3 按设计延后；后端全量更新为 1362 passed/1 skipped/cov 79.11%。 |
| 2026-12-08 | Step 2.3 | 完成管线/A/B API/前端/实体链接接线（commit `be03fae`）：标准课与公共课真库均产出支架上下文并保留 Top3；后端 1315 passed、前端 523 passed，静态门禁全绿。D2 镜像桥接已处置，D6 延迟待 Step 2.4 正式 A/B 验收。 |
| 2026-12-08 | Step 2.4 | 完成双组四模式 A/B 与 Gate 2（commit `5b75782`）：修复扁平 enrichment DTO 计分、完整先修/辨析金标、按概念最高 weight 代表切片、Top3 核心优先与配对 scaffold 增益口径。最终 full 指标与 B/D/C 子集均达 Gate 2；后端 1315 passed/1 skipped/cov 78.56%，前端 523 passed，ruff/mypy 0；冻结实验计数 959/1001 不变。 |
| 2026-12-08 | Step 3.1 / 3.2 | 完成指标语义层（commit `cd8adb2`，6 tests passed）与 A1 对象级权限试点（commit `23fba71`，8 tests passed）；6 指标 catalog 上线，Quiz 扇出去重，三审核入口权限一致。 |
| 2026-12-08 | Step 3.3 | 完成 M3 游标与 Outbox（commit `2092f56`）：迁移真库可逆且单头；A1/A2/A4 提交后递增 PG revision，Neo4j 失败自动入队，worker 最多 5 次退避补偿，metrics 暴露 lag；定向回归 42 passed。 |
| 2026-12-08 | Step 3.4 / Gate 3 | Wave 2 全量门禁通过：后端 1339 passed/1 skipped/cov 78.74%，前端 523 passed/vue-tsc 0/build OK，ruff/mypy 0；M3 单头可逆、6 开关默认 false。Wave 3 为远期可选，经评估本轮延后。 |
| 2026-12-08 | Step 2.2 | 完成支架引擎与增量失效（commit `faaa581`）：70/30 预算/Top3 保护、R1–R3 物化、A1/A2/A3 触发与审计指标接线；真库 std/pub 增量失效 29.88/30.04ms，均 <50ms。下一步 Step 2.3 管线与 A/B。 |
| 2026-12-08 | Step 2.1 | 完成 M2 迁移与 ORM/开关（commit `f3817db`）：推理边与实体链接分表，概念状态/章节路径及关系审核列补齐；真库 downgrade/upgrade 往返后基础图 503/569/6707 零变化，GIN 索引存在，schema tests 4 passed。下一步 Step 2.2 支架与增量失效。 |
| 2026-12-08 | Step 1.1 / 1.3 | 完成双 Profile 与 Gate 1（commit `aa834b1`）：标准课/公共课真库只读冒烟通过，NetQA 读取均 <80ms；`1285 passed / 1 skipped / cov 78.36%`，ruff/mypy 0。下一步 Phase 2 M2 + 支架/增量失效。 |
| 2026-12-08 | Step 1.2 | 完成 C1–C3 唯一真源收敛（commit `46ce4de`）：reasoning/actions 仅保留委托与 DB 编排，审计写入 constraint_versions；96 个相关回归通过，ruff/mypy 0。双 Profile 与 Gate 1 继续。 |
| 2026-12-08 | Step 0.3 | 完成双组基线采集与 Gate 0（commit `a2a725b`）：标准图 succeeded（503 概念 / 569 关系 / 覆盖率 96.83% / CQ 20/20 / active C1–C3=0）；40+20 题问题集与 JSON/MD 基线落盘；`1276 passed / 1 skipped / cov 78.32%`，ruff/mypy/前端门禁全绿。下一步 Phase 1 元模型与 C1–C3 收敛。 |
| 2026-12-08 | Step 0.2 | 完成主产品 QA 埋点、6 个本体计数器零值暴露与纠错插件开关门控（commit `1fc0204`）：定向 49+11 passed、ruff 0、mypy 0；真库非流式/流式 2/2 落库，真实 `/api/metrics` 返回 6 个 `ontology_*`。D1 记录遥测提交与 hit 口径权衡。下一步 Step 0.3 双组基线。 |
| 2026-12-08 | Step 0.1 | 完成 M1 可逆迁移 `d3e4f5a6b7c8`（commit `d0f379f`）：真库 downgrade/upgrade 往返后 105 行历史日志完整保留，升级后全部为 `entry_channel=netqa_ask`；新增 ORM 字段与迁移回归测试，`8 passed / ruff 0`。下一步 Step 0.2。 |
| 2026-12-08 | 准备期 | 完成 Prep-1～3：从 `6bcc252` 创建 `feat/unified-ontology-wave1`；PG 5432 在线；`alembic heads/current` 单头 `c2d3e4f5a6b7`；后端 8000 健康检查 `healthy / fts_config=zh / database=ok`。下一步 Step 0.1。 |
| 2026-12-08 | 初始化 | 方案定稿 `Approved v1.1`（锁定方案 A + 双组对照 `Group-Pub/Group-Std`），建立本实际进度跟踪表并录入 2026-12-08 本地 PG 起点快照，待开始 Prep-1 与 Step 0.1。 |

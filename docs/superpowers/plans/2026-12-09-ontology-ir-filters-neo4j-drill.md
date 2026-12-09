# 存量检索过滤 IR 化与真实 Neo4j 演练实施计划

> 目标：把 `pgvector_store`、`course_ontology_service`、`scaffold_engine` 及 Profile 读取中的存量过滤条件迁移到薄 IR，保持语义等价；随后用真实 Neo4j 验证同步、scope 替换、断连补偿与恢复追平。

## Global Constraints

- 过滤语义必须逐项等价，尤其 `is_parent IS NOT TRUE` 对 NULL 的兼容、向量通道 embedding 非空、词法通道不要求 embedding。
- 不修改论文冻结 `exp_netqa_*` 行；Neo4j 演练只写临时容器与 `ontology_sync_state`。
- 所有既有测试、A/B 指标与五红线不得退化。
- Neo4j 演练结束后保留容器供验收观察，并记录连接方式与清理命令。

---

### Task 1: IR 过滤谓词与原始 SQL 编译

**Files:** Create `backend/app/ontology/ir/filters.py`；Test `backend/tests/test_ontology_ir_filters.py`。

- 定义 `ACTIVE / COURSE_CHUNK / NON_PARENT_CHUNK / VECTOR_CHUNK / TEXT_CHUNK / PRODUCT_DOCUMENT / NETQA_CHUNK / SCAFFOLD_RELATION`。
- 提供 `sql(expr, **columns)` 与 `raw_sql(expr, table_name, column_names)`。
- 测试 Python 语义、NULL 兼容、向量/词法通道差异。

### Task 2: 替换三处存量过滤 + Profile 读取

**Files:** Modify `pgvector_store.py`、`course_ontology_service.py`、`scaffold_engine.py`、`profiles.py`。

- pgvector 向量/词法 CTE 分别使用 `VECTOR_CHUNK / TEXT_CHUNK` 编译结果。
- 课程切片使用 `COURSE_CHUNK`。
- 支架关系使用 `ACTIVE / SCAFFOLD_RELATION` Python 求值。
- Profile 的概念/关系/切片/文档过滤统一使用 IR SQL 编译。
- 跑 Profile、scaffold、retrieval、course ontology 定向回归。

### Task 3: A/B 与全量回归

- 重跑双组 A/B，确认严格/context 指标不退化。
- 后端全量、前端全量、Ruff/mypy。
- 提交 IR 过滤替换。

### Task 4: 真实 Neo4j 演练

- 临时容器：`study-copilot-neo4j-drill`，端口 7474/7687。
- 验证 `sync_ontology` 首次写入、scope 替换删旧边、显式删边。
- 使用真实 PG revision + Outbox compensate 同步 `netqa_v2_ed8`，验证 Neo4j 节点/边数量与 `lag=0`。
- 停止容器制造断连，触发新 revision，验证失败入队/重试与 lag>0；重启容器后验证追平 lag=0。
- 记录 `/api/metrics`、任务状态与 Cypher 计数。

### Task 5: 文档与交付

**执行结果（2026-12-09）**：代码提交 `b395ba5`；后端 `1373 passed / 1 skipped / cov 79.14%`；前端 `523 passed / vue-tsc 0 / build OK`；Ruff/mypy 0；A/B 非延迟指标逐项一致；真实 Neo4j 断连/恢复演练通过。

- 更新进度台账 D11（IR 存量替换完成）与 Neo4j 真实演练记录。
- 更新验收报告，提交最终结果。

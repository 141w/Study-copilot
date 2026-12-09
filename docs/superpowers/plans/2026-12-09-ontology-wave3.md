# Wave 3 薄 IR 与跨引擎防环实施计划

> **For agentic workers:** 本计划在当前会话按 Task 顺序执行；每项完成后跑定向测试、提交并回填进度台账。

**Goal:** 实现 Approved v1.1 Phase 4 的 8 类薄 IR 节点、Python/SQLAlchemy 双解释器、T-Box 影响预览、静态/运行时防环和第 7 个只读本体工具。

**Architecture:** 纯函数 AST 与解释器放在 `app/ontology/ir/`；影响分析复用 T-Box/实验本体表，不新增迁移；防环在依赖图注册边与 Outbox task worker 两层生效；Agent 工具复用现有 Profile 只读接口。

**Tech Stack:** Python 3.11、dataclasses、SQLAlchemy 2.0、FastAPI、pytest。

## Global Constraints

- `ONTOLOGY_IR_GUARD_ENABLED=false` 默认关闭；关闭时保留现有手写前置校验与任务行为。
- 不新增数据库表或迁移；T-Box AST 可序列化进现有 `exp_netqa_tbox_extensions.axioms` JSON。
- 不修改论文冻结 `exp_netqa_*` 既有行；新增测试数据仅使用测试库。
- 所有新写路径保留鉴权、审计与租户/课程作用域。
- 不引入新依赖。

---

### Task 1: 8 类不可变 AST 与双解释器

**Files:** Create `backend/app/ontology/ir/{__init__,ast,evaluator}.py`；Test `backend/tests/test_ontology_ir_and_cycles.py`。

**Interfaces:**
- `Eq(field, value)`、`In(field, values)`、`Gt(field, value)`、`Lt(field, value)`、`And(operands)`、`Or(operands)`、`Not(operand)`、`HasRelation(relation_type, symmetric=False)`、`StatusIs(status)`。
- `evaluate(expr, record, relations=()) -> bool`。
- `failure_paths(expr, record, relations=()) -> list[str]`。
- `to_sql(expr, columns) -> ColumnElement[bool]`。

- [x] 写失败测试：Python 求值、失败路径、SQLite 双后端结果一致。
- [x] 实现 AST 与解释器。
- [x] 跑 `pytest tests/test_ontology_ir_and_cycles.py -q -k ast`。

### Task 2: 依赖图、影响分析与防环

**Files:** Create `backend/app/ontology/ir/impact.py`；Modify `backend/app/ontology/outbox.py`、`backend/app/core/task_worker.py`。

**Interfaces:**
- `DependencyGraph.add_node(node_type, name)` / `add_edge(source, target)` / `dependents(node)`。
- `EngineCycleGuard.register_edge(source, target)` 与 `assert_cascade_depth(causation_id, depth)`。
- `analyze_impact(db, *, kind, code_name, parent_class=None, domain_class=None, range_class=None, axioms=None) -> dict`。

- [x] 写失败测试：Kahn 环检测、active 边计数、R1–R3/指标/Action 清单、depth>2 熔断审计。
- [x] 实现默认无环依赖图与影响分析。
- [x] Outbox payload 增加 `cascade_depth`；worker 在执行前熔断并写 `ExpNetqaActionLog`。
- [x] 跑定向测试。

### Task 3: T-Box 影响预览端点

**Files:** Modify `backend/app/api/teacher.py`、`backend/app/experimental/netqa/tbox_service.py`。

- [x] 增加 `POST /api/teacher/tbox-extensions/impact-preview`，复用教师鉴权。
- [x] 返回 `active_edge_count`、`inference_rules`、`metrics`、`actions`、`retrieval_modes`、`graph_acyclic`。
- [x] 增加教师/学生鉴权与只读性测试。

### Task 4: 第 7 个只读 Agent 工具

**Files:** Modify `backend/app/agent/tools/definitions.py`、`__init__.py`、`policy.py`、`backend/app/agent/engine.py`。

- [x] 实现 `OntologyLookupTool(course_space_id, concept_id)`，复用 `resolve_for_chat` 与 Profile。
- [x] 返回概念先修链与易混辨析对；缺用户/越权/未建图安全降级。
- [x] 注册到默认 registry 与并发安全白名单。
- [x] 跑 Agent 工具回归。

### Task 5: Gate 4 与文档

**执行结果（2026-12-09）**：代码提交 `71a413c`；后端 `1370 passed / 1 skipped / cov 79.10%`；前端 `523 passed / vue-tsc 0 / build OK`；Ruff/mypy 0；真库影响预览冒烟通过。

- [x] `ruff check app tests scripts`、`mypy app`。
- [x] 后端全量 `pytest tests/ --cov=app --cov-report=term-missing:skip-covered -q`。
- [x] 前端全量 `vitest run && vue-tsc --noEmit && npm run build`。
- [x] 更新原计划 Wave 3 checklist、进度台账与验收报告。
- [x] 提交 `feat(ontology): add thin IR impact preview and cycle guard`。

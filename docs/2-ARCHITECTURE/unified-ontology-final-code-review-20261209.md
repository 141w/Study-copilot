# 三类本体融合 · 最终代码审查报告

> 审查日期：2026-12-09  
> 审查范围：`c911abf..HEAD`（Wave 3、存量过滤 IR 化、Neo4j 修复）  
> 审查方式：OCR 18 文件 + 两轮独立 Agent 审查  
> 结论：**0 Critical / 0 High / 0 Medium（9 项已修复并回归）**

## 1. 审查范围

- `backend/app/ontology/ir/{ast,evaluator,filters,impact}.py`
- `backend/app/core/pgvector_store.py`
- `backend/app/ontology/{profiles,scaffold_engine,outbox}.py`
- `backend/app/services/course_ontology_service.py`
- `backend/app/api/teacher.py`
- `backend/app/experimental/netqa/{tbox_service,neo4j_store}.py`
- `backend/app/core/task_worker.py`
- `backend/app/agent/engine.py` 与 `backend/app/agent/tools/*`
- 相关新增测试

## 2. Medium 问题

### M1 · 影响预览忽略父类、domain 与 range

- 位置：`backend/app/ontology/ir/impact.py:188-203`、`backend/app/experimental/netqa/tbox_service.py:99-117`
- `parent_class`、`domain_class`、`range_class` 被接收并转发，但从未参与依赖图或影响计数。
- 影响：自定义 T-Box 扩展的预览结果与内置属性基本一致，无法反映父类/定义域/值域带来的额外影响。
- 建议：将这些参数作为依赖图种子，合并其下游节点后再计算受影响规则、指标与 Action。

### M2 · Python 与 SQL 解释器在 NULL 取反时不等价

- 位置：`backend/app/ontology/ir/evaluator.py:41-42`、`83-84`
- `evaluate(Not(Eq("status", "active")), {"status": None})` 返回 `True`，SQL `NOT status = active` 则为 `UNKNOWN`。
- `In(..., (None, ...))` 存在同类三值逻辑差异。
- 建议：明确 IR 采用 SQL 三值逻辑，或统一将 NULL 比较按不满足处理；补 NULL 对拍测试。

### M3 · 空 And/Or 可生成空或非法 SQL

- 位置：`backend/app/ontology/ir/ast.py:45-54`、`backend/app/ontology/ir/evaluator.py:79-82`
- `And()` / `Or()` 允许零操作数；Python 与 SQLAlchemy 的空集合语义不一致，`raw_sql(Or())` 可产生 `()`。
- 建议：在 AST 构造或 `from_dict` 阶段拒绝空布尔节点，或显式编译为 SQL `TRUE/FALSE`。

### M4 · 级联熔断审计先于授权

- 位置：`backend/app/core/task_worker.py:431-456`
- 任务创建接口允许认证用户提交任意 `task_type/payload`；worker 在 `require_sync_actor()` 前写入 system 审计。
- 影响：学生可构造 `cascade_depth=3` 的伪造任务，在鉴权失败前留下 system 审计记录。
- 建议：先完成 actor/scope 授权，再执行级联审计；或在任务创建层限制内部任务类型。

### M5 · 类影响计数混淆大小写不同的类名

- 位置：`backend/app/ontology/ir/impact.py:214-220`
- 当前使用 `lower(concept_type) == lower(code_name)`；T-Box 类名本身大小写敏感。
- 影响：合法扩展 `concept` 会与核心 `Concept` 混淆，错误统计核心类的影响边。
- 建议：仅对已知核心类做规范映射，扩展类使用精确匹配。

### M6 · Agent 本体工具拿不到所选课程作用域

- 位置：`backend/app/agent/engine.py:318-324`、`568-569`；`backend/app/agent/tools/definitions.py:434-437`
- `ontology_lookup` 强制要求 `course_space_id`，但 Agent 运行时没有课程参数，只绑定 `user_id/doc_ids`。
- 影响：正常调用时模型只能猜课程 UUID，工具大概率返回不存在。
- 建议：为 Agent 增加可信 `course_space_id` 上下文并在工具分发前绑定。

### M7 · Agent 课程鉴权与 canonical helper 不一致

- 位置：`backend/app/agent/tools/definitions.py:454-455`
- 工具允许 teacher 绕过私有课程检查，但 `resolve_for_chat` 内部再次按 owner/public 校验；同时 `forbidden` 泄露私有课程存在性。
- 建议：统一调用 `course_service.get_accessible_course`，不存在与越权统一返回通用 not-found。

### M8 · HasRelation 对无 id 记录 fail-open

- 位置：`backend/app/ontology/ir/evaluator.py:22-25`
- 记录没有 `id` 时，只要存在同类型关系就返回 `True`，即使该记录与关系无关。
- 建议：缺少主体 id 时返回 `False`，或显式提供独立的“关系存在性”语义。

### M9 · `graph_acyclic` 是常量结果

- 位置：`backend/app/ontology/ir/impact.py:266`
- 默认图通过 `EngineCycleGuard` 构建，候选变更只作为孤立节点加入，因此该字段永远为 `True`。
- 建议：将候选依赖边注册进 guard 后再计算，或删除该字段避免误导。

### 修复验证（2026-12-09）

| 编号 | 状态 | 修复与回归 |
|---|---|---|
| M1 | ✅ 已修复 | 父类/domain/range 纳入依赖种子；自定义扩展影响预览测试通过 |
| M2 | ✅ 已修复 | Python 求值改为 SQL 三值逻辑；NULL 取反 SQLite 对拍通过 |
| M3 | ✅ 已修复 | 空 And/Or 分别编译为 SQL true/false；边界测试通过 |
| M4 | ✅ 已修复 | worker 先授权再审计；学生越权无审计落库测试通过 |
| M5 | ✅ 已修复 | 核心类仅做规范映射，扩展类精确匹配；大小写分离测试通过 |
| M6 | ✅ 已修复 | Agent 增加可信 course_space_id 绑定并贯通 resume；绑定测试通过 |
| M7 | ✅ 已修复 | 工具复用 canonical 课程鉴权，越权统一 not-found；文档作用域回退测试通过 |
| M8 | ✅ 已修复 | HasRelation 缺少主体 id 返回 False；回归测试通过 |
| M9 | ✅ 已修复 | 候选依赖边经 EngineCycleGuard 注册；候选环返回 graph_acyclic=False |

## 3. Low 问题（已过滤）

- `raw_sql` 在检索热路径重复编译常量谓词。
- `failure_paths(Not(...))` 诊断文本固定为 `not([])`。
- 两个相同概念子查询可合并。
- `DependencyGraph.dependents` 当前无调用方。
- 未使用参数的重复 OCR 注释（已合并到 M1）。

## 4. 清理与回归状态

- Neo4j 演练容器已删除。
- 演练产生的 4 条任务与 1 条同步游标已删除。
- 后端已恢复普通模式，`/health=healthy`。
- 临时模型分片已清理。
- 后端：`1379 passed / 1 skipped / cov 79.23%`。
- 前端：`523 passed / vue-tsc 0 / build OK`。
- Ruff / mypy：0。
- A/B 非延迟指标与 IR 迁移前逐项一致。

## 5. 结论

上述 9 个 Medium 已全部修复。最终回归：后端 `1379 passed / 1 skipped / cov 79.23%`；前端 `523 passed / vue-tsc 0 / build OK`；Ruff/mypy 0；A/B 非延迟指标与修复前逐项一致。当前未发现 Critical / High / Medium 遗留。

PR #1 已合并，CI 全绿，merge commit：`ac429f37cd76f825ec3e1e204c71cf5dc1d14a31`。

文档收尾提交 `3cd7af7bb1150567ea0d7cd4eaa8cda67f385d73` 的 CI Tests run `48277153347` 全绿：Backend Tests、Frontend Tests、All Tests Passed 均 success，完成时间 `2026-12-09T10:06:51Z`。

# 三类本体融合与主链路闭环 · 验收报告

> 验收对象：Wave 1（Phase 0–2）+ Wave 2（Phase 3）+ Wave 3（Phase 4）+ 外部审阅 P0/P1/P2 整改  
> 报告日期：2026-12-09  
> 仓库：Study Copilot  
> 分支：`feat/unified-ontology-wave1`  
> 最终提交：`fef848e`  
> 结论：**提交验收；核心指标、回归门禁与五条红线均通过**

---

## 1. 验收范围

### 已交付

1. Wave 1：可观测基线、统一元模型、C1–C3 单一真源、双 Profile、先修支架/辨析矩阵、推理边持久化与增量失效、双组 A/B。
2. Wave 2：6 个版本化指标、A1 对象级权限试点、Neo4j Outbox 补偿。
3. 外部审阅整改：P0-1～P0-4、P1-1～P1-6、P2 文档与 EntityURN 兼容。
4. Wave 3：8 类薄 IR AST、Python/SQLAlchemy 双解释器、T-Box 影响预览、静态/运行时防环、第 7 个只读 Agent 工具。
5. 迁移、测试、前端开关、评测脚本与报告。

### 补充说明

- 真实 Neo4j 5 Community 演练已完成；临时容器、演练任务与同步游标均已清理。
- 存量检索过滤已全部 IR 化；双组 A/B 非延迟指标与迁移前逐项一致。

---

## 2. 最终成果概览

| 领域 | 结果 |
|---|---|
| 严格 Top-5 | Group-Pub / Group-Std 四模式完全一致，无退化 |
| Full Context Hit@5 | Pub `0.850` / Std `0.550` |
| Full Context Recall@5 | Pub `0.4733` / Std `0.2050` |
| Full Context MRR@5 | Pub `0.2827` / Std `0.2850` |
| B+D Context Recall | Pub `0.0825 → 0.3342`；Std `0.1517 → 0.1683` |
| C 辨析配对同框率 | Pub `pair@5=0%`、`pair@context=70%` |
| ontology P95（2026-12-09 最终产物） | Pub `68.96ms` / Std `9.31ms`，均 ≤120ms |
| 后端测试 | `1379 passed / 1 skipped`，覆盖率 `79.23%` |
| 前端测试 | `523 passed`，vue-tsc / build 通过 |
| 静态门禁 | Ruff 0 / mypy 0 |
| Alembic | 单头 `a6b7c8d9e0f1` |
| 冻结实验数据 | active concepts `959` / active relations `1001`，零漂移 |
| 开关状态 | 6 个 ontology 开关默认 `false` |

---

## 3. 双组 A/B 最终数据

### 3.1 Group-Pub（公共课《计算机网络（第8版）》）

| 模式 | 严格 hit@5 | 严格 Recall@5 | 严格 MRR@5 | context hit@5 | context Recall@5 | context MRR@5 | 平均上下文切片 | scaffold_hit_rate | ontology P95 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| off | 0.375 | 0.1121 | 0.2254 | 0.375 | 0.1121 | 0.2254 | 5.00 | 0% | 0 |
| scaffold | 0.375 | 0.1121 | 0.2254 | 0.450 | 0.1400 | 0.2373 | 7.20 | 50% | 30.61 |
| contrast | 0.375 | 0.1121 | 0.2254 | 0.825 | 0.4454 | 0.2942 | 7.38 | 0% | 40.76 |
| full | 0.375 | 0.1121 | 0.2254 | **0.850** | **0.4733** | **0.2827** | 9.57 | 50% | **68.96** |

Full 相对 Off：

- Context Hit@5：`+0.475`
- Context Recall@5：`+0.3612`
- Context MRR@5：`+0.0573`
- B+D Context Recall：`+0.2517`
- C pair@context：`0% → 70%`

### 3.2 Group-Std（标准课本体验真）

| 模式 | 严格 hit@5 | 严格 Recall@5 | 严格 MRR@5 | context hit@5 | context Recall@5 | context MRR@5 | 平均上下文切片 | scaffold_hit_rate | ontology P95 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| off | 0.500 | 0.1967 | 0.2767 | 0.500 | 0.1967 | 0.2767 | 5.00 | 0% | 0 |
| scaffold | 0.500 | 0.1967 | 0.2767 | 0.550 | 0.2050 | 0.2850 | 7.25 | 40% | 17.23 |
| contrast | 0.500 | 0.1967 | 0.2767 | 0.500 | 0.1967 | 0.2767 | 5.00 | 0% | 1.56 |
| full | 0.500 | 0.1967 | 0.2767 | **0.550** | **0.2050** | **0.2850** | 7.25 | 40% | **9.31** |

Full 相对 Off：

- Context Recall@5：`+0.0083`
- B+D Context Recall：`+0.0166`
- 严格 Top-5：四模式完全一致

### 3.3 指标口径说明

- **严格 @5**：只计前 5 个核心切片，用于验证“支架/辨析不得顶掉核心命中”。
- **@context**：计完整增强上下文，用于验证先修支架与概念辨析是否真正进入生成上下文。
- **pair@5 / pair@context**：C 子集辨析对是否同时出现在严格 Top-5 / 完整上下文。
- **ontology P95**：直接计时 `enrich_context`，避免本机负载抖动污染端到端 P95。
- 任一模式若全量检索为零切片，A/B 脚本非零退出，不再静默产出全 0 报告。

---

## 4. 外部审阅整改对照

| 编号 | 审阅问题 | 整改 | 验证 |
|---|---|---|---|
| P0-1 | 扁平 DTO 未计入指标、支架挤占 Top-5、报告口径不清 | 严格 Top-5 与 context 分离；核心切片优先；报告补齐 pair/P95 列 | 四模式严格指标一致；context 指标显著提升 |
| P0-2 | 代表切片窗口查询先排名后过滤 | 先过滤文档/低文本/重复/被归并切片，再按概念取 rn=1 | 真库 A/B 与 Profile 回归通过 |
| P0-3 | inferred 状态、scope、产品 active 过滤不严 | 仅读 active；NetQA 固定逻辑 scope；产品概念 active 过滤；R2/R3 不强标 strong | stale 不进入支架；冻结计数不变 |
| P0-4 | 产品审核缺 C1–C3、三入口鉴权不一致 | 产品 approve 补统一护栏；三入口真实 JWT 鉴权；策略先于对象查询 | 11 个权限/审计用例通过 |
| P1-1 | weak_alerts 计数矛盾、freshness 永真、响应字段被剥 | 保留作答人次并单列 distinct quiz；freshness 取数据时间；响应模型补字段 | 20 人同题/freshness/响应测试通过 |
| P1-2 | TTL 缓存失效漏口与多 worker 不一致 | 补失效入口；有界 LRU；新增数据库 epoch 跨 worker 失效 | epoch 递增、flag-off 失效测试通过 |
| P1-3 | retrieval 漏绑参数、混合分数量纲错配 | 三处 document_ids 绑定；NetQA 批内归一化到产品量纲 | SQL 绑定与混合检索测试通过 |
| P1-4 | Outbox 并发、删边盲区、A4 空转游标 | 原子 UPSERT、revision guard、无事务 sleep、scope 替换/显式删边、未配置不递增 | 并发/删边/空转测试通过 |
| P1-5 | latency 不含 enrichment、前端无开关 | 总耗时=检索+enrichment；报告列补齐；前端运行时能力开关 | 前端 523 passed；P95 达标 |
| P1-6 | 推理表缺唯一约束、alternate path 不重算、N+1 | 自然键唯一约束；邻域重算；依赖批量查询 | 迁移可逆；重算与单次查询测试通过 |
| P2 | 文档/勾选项未同步、EntityURN 兼容不足 | 更新台账与交付勾选；兼容旧 namespace/domain 和含冒号 local_id | 全量门禁通过 |

---

## 5. 质量门禁与红线

### 5.1 门禁结果

| 门禁 | 结果 |
|---|---|
| 后端全量 | `1379 passed / 1 skipped`，覆盖率 `79.23%` |
| 前端全量 | `523 passed` |
| vue-tsc | 0 errors |
| 前端 build | 成功 |
| Ruff | 0 |
| mypy | 0 |
| Alembic heads | `a6b7c8d9e0f1 (head)` |
| 迁移回滚 | M3 / 唯一约束 / 缓存 epoch 真库 downgrade/upgrade 可逆 |
| 后端健康 | `/health = healthy`，`fts_config=zh`，`database=ok` |

### 5.2 五条红线

| 红线 | 结果 |
|---|---|
| R1 来源引用与 SSE 协议 | 通过；source index 与事件顺序契约测试通过 |
| R2 单事务换图 | 通过；原子换图回归通过 |
| R3 构建失败不影响旧图 | 通过 |
| R4 冻结实验数据零漂移 | `959 / 1001`，通过 |
| R5 Pending 严隔离 | pending/rejected 不进入 active 读取，通过 |

---

## 6. 关键交付文件

| 文件 | 用途 |
|---|---|
| `docs/2-ARCHITECTURE/unified-ontology-optimization-plan.md` | Approved v1.1 实施方案 |
| `docs/2-ARCHITECTURE/unified-ontology-progress-tracker.md` | 实际进度、验收台账、外部审阅整改台账 |
| `backend/evaluation/results/ontology-ab-20261208.json` | 双组四模式完整 A/B 数据 |
| `backend/evaluation/results/ontology-ab-20261208.md` | 双组四模式 A/B 报告 |
| `backend/evaluation/results/ontology-ab-20261209.json` | IR 迁移后双组四模式 A/B 数据 |
| `backend/evaluation/results/ontology-ab-20261209.md` | IR 迁移后双组四模式 A/B 报告 |
| `backend/app/ontology/ir/filters.py` | 存量检索过滤统一 IR 谓词与 SQL 编译 |
| `backend/evaluation/results/ontology-baseline-20261208.json` | P-Base 快照 |
| `backend/evaluation/results/ontology-baseline-20261208.md` | P-Base 可读报告 |
| `backend/scripts/run_ontology_ab.py` | 可复现 A/B runner |
| `backend/scripts/snapshot_ontology_baseline.py` | 基线采集脚本 |
| `backend/app/ontology/` | 元模型、Profile、支架、失效、指标、权限、Outbox |
| `backend/alembic/versions/a6b7c8d9e0f1_inferred_relation_unique.py` | 唯一约束、active 状态归一化、缓存 epoch 迁移 |

---

## 7. 复现命令

### 7.1 后端全量门禁

```bash
cd backend
EMBEDDING_MODEL="/Users/wweiqi/Desktop/update plan/Study-copilot/.cache/text2vec-base-chinese" \
HF_HUB_OFFLINE=1 \
/Users/wweiqi/miniconda3/envs/study-c/bin/python -m pytest tests/ \
  --cov=app --cov-report=term-missing:skip-covered -q
```

### 7.2 A/B 复现

```bash
cd backend
EMBEDDING_MODEL="/Users/wweiqi/Desktop/update plan/Study-copilot/.cache/text2vec-base-chinese" \
ONTOLOGY_UNIFIED_READ_ENABLED=true \
ONTOLOGY_INFERRED_STORAGE_ENABLED=true \
HF_HUB_OFFLINE=1 \
conda run -n study-c python scripts/run_ontology_ab.py \
  --std-course-id 0acef422-7854-4917-9a21-96695002d8af \
  --pub-questions evaluation/datasets/ontology_pub_40.jsonl \
  --std-questions evaluation/datasets/ontology_std_20.jsonl \
  --overwrite
```

### 7.3 前端门禁

```bash
cd frontend
npx vitest run
npx vue-tsc --noEmit
npm run build
```

### 7.4 静态检查与迁移

```bash
cd backend
conda run -n study-c ruff check app tests scripts
conda run -n study-c mypy app
conda run -n study-c alembic heads
```

> 环境说明：本轮恢复了本地 text2vec 权重到 `.cache/text2vec-base-chinese`（768 维）。该目录不提交 Git；复现时需设置上述 `EMBEDDING_MODEL`。

---

## 8. 提交记录

| 提交 | 内容 |
|---|---|
| `2a08f8d` | 外部审阅 P0/P1/P2 核心修复 |
| `16d1946` | 审阅整改台账与复审证据 |
| `7482802` | 分离 strict/context pair 指标并刷新最终报告 |
| `6f58c8b` | Wave 2 仪表盘收尾 |
| `7ad4613` | Gate 3 与当时 Wave 3 延后决策 |
| `71a413c` | Wave 3 薄 IR、影响预览、防环与 OntologyLookupTool |
| `b395ba5` | 存量过滤 IR 化、A/B 复核与 Neo4j scope 清理计数修复 |
| `fef848e` | 最终代码审查 9 项 Medium 修复与回归 |
| `2092f56` | M3 Outbox 与直接延迟指标 |

---

## 9. 验收建议

建议按以下清单验收：

- [ ] 严格 Top-5 四模式一致，核心命中未被支架/辨析挤占。
- [ ] Full Context 指标达到报告值。
- [ ] B/D 机理子集 Context Recall 正增益。
- [ ] C 子集 pair@context 正增益，pair@5 不退化。
- [ ] ontology P95 ≤120ms。
- [ ] 后端/前端全量门禁通过。
- [ ] 五条红线通过，冻结计数 `959/1001` 零漂移。
- [ ] 6 个开关默认关闭，可一键回滚。
- [ ] Wave 3 薄 IR、影响预览、防环与只读工具验收。

**当前状态：已提交验收，等待审阅确认。**

---

## 10. 原计划逐项复核（2026-12-08）

| 原计划项 | 复核状态 | 证据 / 说明 |
|---|---|---|
| Step 0.1 M1 迁移 | ✅ 完成 | `d3e4f5a6b7c8`，真库升级/回滚验证 |
| Step 0.2 主路径埋点 + 止血 | ✅ 完成 | `qa_logs`、6 个本体计数器、纠错开关门控 |
| Step 0.3 双组基线 + Gate 0 | ✅ 完成 | 标准课 succeeded；40+20 题；基线 JSON/MD |
| Step 1.1 最小元模型内核 | ✅ 完成 | 双 Profile、EntityURN、RelationImplementationSpec、APPLICATION 域 |
| Step 1.2 C1–C3 唯一真源 | ✅ 完成 | reasoning/actions 委托；审计 constraint_versions |
| Step 1.3 Gate 1 | ✅ 完成 |  metamodel/reasoning/dual-role 回归通过 |
| Step 2.1 M2 迁移 | ✅ 完成 | inferred/entity links、状态/审核列、GIN |
| Step 2.2 支架 + 增量失效 | ✅ 完成 | 70/30、Top-3 保护、R1–R3、A1/A2/A3、2-hop 重算 |
| Step 2.3 管线 + 评测 + 前端 | ✅ 完成 | OntologyEnrichPlugin、A/B API、ChatView 开关、entity links |
| Step 2.4 Gate 2 + 双组 A/B | ✅ 完成 | 四模式 A/B、严格/context 双口径、五红线、回滚 |
| Step 3.1 指标语义层 | ✅ 完成 | 6 指标、catalog、三服务接入、freshness/fanout |
| Step 3.2 A1 对象级权限 | ✅ 完成 | 三入口一致、学生越权审计、owner/teacher 放行 |
| Step 3.3 Neo4j Outbox | ✅ 完成 | M3、worker、lag、原子游标、删边；真实 Neo4j 断连/恢复演练通过 |
| Step 3.4 Gate 3 | ✅ 完成 | `1362 passed / 1 skipped / 79.11%` |
| Step 4.1 薄 IR + 影响预览 + 防环 | ✅ 完成 | 8 类 AST、双解释器、教师影响预览、Kahn 防环、depth>2 熔断 |
| Step 4.2 OntologyLookupTool | ✅ 完成 | 第 7 个只读工具、注册与作用域校验 |
| Step 4.3 Gate 4 | ✅ 完成 | `1379 passed / 1 skipped / 79.23%` |

复核补充：原计划 §6.2 指定的 `test_ontology_dual_read_parity.py` 已补齐并通过 2 个同构/只读/开关契约用例；`test_ontology_ir_and_cycles.py` 已补齐并通过 8 个 IR/影响/防环/工具用例。

---

## 11. Wave 3 交付明细（2026-12-09）

| 能力 | 实现 | 验证 |
|---|---|---|
| 薄 IR AST | `Eq / In / Compare(Gt/Lt) / And / Or / Not / HasRelation / StatusIs`，支持 JSON 序列化 | Python 求值与失败路径测试 |
| SQLAlchemy 解释器 | 标量谓词编译为 WHERE；关系谓词明确要求 join | SQLite 与 Python 结果对拍 |
| T-Box 影响预览 | `POST /api/teacher/tbox-extensions/impact-preview` | 教师 200 / 学生 403 / 零写入；真库 ContrastsWith=149、PrerequisiteOf=219、Concept 类影响边=789 |
| 静态防环 | `DependencyGraph` + Kahn + `EngineCycleGuard` | 构造跨引擎环被拒绝；默认依赖图无环 |
| 运行时熔断 | Outbox payload 透传 `causation_id / cascade_depth`；worker 超深阻断并写审计 | depth=3 不执行 compensate，落 `validation_passed=False` |
| Agent 只读工具 | `ontology_lookup` 查询先修/解锁/辨析对 | 默认 registry 7 工具、并发安全、越权拒绝、无 DB 写入 |

**补充结论**：存量 `pgvector_store / course_ontology_service / scaffold_engine / profiles` 过滤已全部迁移到 IR；真实 Neo4j 演练已完成，详见 §12。

---

## 12. 存量过滤 IR 化与真实 Neo4j 演练（2026-12-09）

### 12.1 过滤迁移

| 路径 | 迁移前 | 迁移后 |
|---|---|---|
| `pgvector_store` 向量通道 | `embedding IS NOT NULL AND is_parent IS NOT TRUE` | `VECTOR_CHUNK` IR → 参数化 raw SQL |
| `pgvector_store` 词法通道 | `is_parent IS NOT TRUE` | `TEXT_CHUNK` IR → 参数化 raw SQL |
| `course_ontology_service` | `is_parent = false AND index_status = ready` | `COURSE_CHUNK` IR |
| `scaffold_engine` | 手写 active/relation_type 判断 | `ACTIVE / SCAFFOLD_RELATION` IR Python 求值 |
| 双 Profile | 手写 status/deleted/low_text/duplicate/subsumed/embedding 条件 | `ACTIVE / PRODUCT_DOCUMENT / NETQA_CHUNK / COURSE_CHUNK` IR |

- raw SQL 编译结果统一加括号，避免 OR 优先级绕过文档作用域；已加 SQLite 优先级回归测试。
- 新 A/B 报告：`backend/evaluation/results/ontology-ab-20261209.json` / `.md`。
- 与 12-08 报告逐项比较：8 个模式的所有非延迟指标完全一致。

### 12.2 真实 Neo4j 演练

| 场景 | 结果 |
|---|---|
| 临时容器 | `study-copilot-neo4j-drill`，Neo4j 5 Community，7474/7687 |
| 首次写入 | 3 概念 / 2 关系，先修路径查询返回 A→B |
| scope 替换 | 清理旧边计数 2，图库剩余 1 条关系 |
| 显式删边 | 删除指定关系，图库剩余 0 条关系 |
| 真实 PG 同步 | 959 概念 / 995 关系写入；6 条 active 边因源概念缺失被跳过并明确报告 |
| worker 成功 | task `e3c87d2e…` completed，revision 3/3，lag 0 |
| 断连 | 停止容器后 task `b711d007…` 5 次重试后 failed，`retry_exhausted`，lag 1 |
| 恢复 | 重启容器后 task `7b036f47…` completed，revision 5/5，lag 0 |
| metrics | 鉴权 `/api/metrics` 返回 `ontology_neo4j_lag=0` |

> 冻结数据说明：6 条跳过边均指向不存在的源概念，未修改任何 `exp_netqa_*` 冻结行。
> 容器清理：`docker rm -f study-copilot-neo4j-drill`（已执行）。

---

## 13. 最终代码审查 9 项 Medium 修复（2026-12-09）

| 编号 | 修复 |
|---|---|
| M1 | 影响预览纳入父类、domain、range 依赖种子 |
| M2 | Python 求值统一为 SQL 三值逻辑，NULL 取反不再 fail-open |
| M3 | 空 And/Or 显式编译为 SQL true/false |
| M4 | ontology task 先完成 actor/scope 授权，再写级联审计 |
| M5 | 核心类名规范映射，扩展类名精确匹配 |
| M6 | Agent 增加可信 course_space_id 绑定并贯通流式恢复 |
| M7 | ontology_lookup 复用 canonical 课程鉴权，越权统一 not-found |
| M8 | HasRelation 缺少主体 id 时返回 False |
| M9 | 候选依赖边经 EngineCycleGuard 注册，graph_acyclic 反映真实检查 |

**最终回归**：后端 1379 passed / 1 skipped / cov 79.23%；前端 523 passed / vue-tsc 0 / build OK；Ruff/mypy 0；A/B 非延迟指标与修复前逐项一致。

---

## 14. PR #1 收尾记录（2026-12-09）

- CI：Backend Tests、Frontend Tests、All Tests Passed 全部通过。
- PR #1：已合并到 master。
- Merge commit：`ac429f37cd76f825ec3e1e204c71cf5dc1d14a31`。
- 远端 master 已更新；功能分支远端与本地均已删除。
- 文档收尾提交 `3cd7af7bb1150567ea0d7cd4eaa8cda67f385d73` 的 CI Tests run `48277153347` 全绿：Backend Tests、Frontend Tests、All Tests Passed 均 success，完成时间 `2026-12-09T10:06:51Z`。


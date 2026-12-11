# 动作语义 / 状态语义 / 整题通过率 改造清单

| 属性 | 内容 |
|---|---|
| 依据 | 庾朝富等《本体增强行业智能体的关键技术及应用》(2026) 五类语义/四层架构/整题全通过率；本项目现状 |
| 目标 | 把本项目从“课程问答+检索评测”推进为“可执行、可校验、可追溯的教学智能体” |
| 原则 | 只补缺口，不重做架构；动作白名单、状态可回滚、评测可复算 |

---

## 一、现状差距（对照论文）

| 语义类 | 本项目已有 | 缺口 | 优先级 |
|---|---|---|---|
| 对象 | 概念/文档/切片/题目/课程/班级/学生 | 缺少 Action/State 的正式对象化 | P1 |
| 关系 | 先修/对比/PartOf/ImplementedBy/SolvesProblem | 缺对象—资源—工具跨层映射 | P2 |
| 约束 | C1–C3、CQ、权限 | 缺时效/版本/前置条件 | P1 |
| 动作 | `tbox_extend` 等 action 概念、action_logs | 缺动作语义卡、前置/后置、预期效果 | P1 |
| 状态 | pending/active、assigned/submitted | 缺 valid_from/valid_to/version、状态转移校验 | P1 |
| 评测 | R@k/PCR/DP/SC/HR | 缺“整题可接受率” | P1 |

---

## 二、动作语义（Action Semantics）改造

### 2.1 数据模型
新增三张表（或等价 ORM）：

| 表 | 关键字段 | 说明 |
|---|---|---|
| `ontology_action_specs` | id, action_type, name, target_type, input_schema, output_schema, preconditions_json, postconditions_json, effects_json, allowed_roles, status, version | 动作语义卡；status=active/draft/deprecated |
| `ontology_action_runs` | id, action_spec_id, actor_id, target_urn, input_json, result_json, status, started_at, finished_at, trace_id | 每次执行记录，复用 action_logs |
| `ontology_action_permissions` | action_type, role, course_scope, allowed | 与现有 PolicyEngine 对齐 |

### 2.2 动作卡（首批 5 个）
| action_type | 作用对象 | 前置条件 | 后置/效果 | 允许角色 |
|---|---|---|---|---|
| `publish_quiz` | 课程/班级/测验 | 教师/课程存在；quiz status=ready；题目 active | 设置 assigned_class；写入 action_logs；产生待办 | teacher |
| `submit_quiz` | 学生/测验 | 学生属于班级；quiz 已发布；未超时 | 写 quiz_results；更新学情；写 action_logs | student |
| `query_weak_points` | 班级/课程 | 教师/课程/班级存在；有答题或问答数据 | 返回预警；记录查询动作 | teacher |
| `tbox_extend` | 课程本体 | 教师；关系未存在；C1–C3 预检通过 | 新建 pending/active 关系；同步 Neo4j；审计 | teacher |
| `export_ontology` | 课程本体 | 课程存在；关系已稳定 | 生成 OWL/TTL；记录版本与操作者 | teacher |

### 2.3 API 与代码落点
- `GET /api/ontology/actions/catalog`：列出动作卡；
- `POST /api/ontology/actions/preview`：输入 action_type + target + input，返回前置条件检查结果（不执行）；
- `POST /api/ontology/actions/execute`：白名单动作执行；复用 `PolicyEngine` + `action_logs` + outbox；
- 代码：`app/ontology/metamodel.py` 增 `ActionSpec`/`StateAssertion` dataclass；`app/ontology/policy.py` 扩 action_type 白名单；`app/db/database.py` 增 ORM；`app/api/teacher.py` 或新 `app/api/ontology_actions.py` 接入。

---

## 三、状态语义（State Semantics）改造

### 3.1 状态断言表
`ontology_state_assertions`：
| 字段 | 含义 |
|---|---|
| subject_urn | `urn:study-copilot:course:<scope>:<type>:<id>` |
| state_type | `relation_status` / `quiz_status` / `course_version` |
| value | pending/active/deprecated；assigned/submitted/closed；v1/v2 |
| valid_from / valid_to | 生效/失效时间（可空=长期） |
| version | 状态版本号 |
| source / confidence | 来源与置信度 |
| recorded_by / recorded_at | 操作者与时间 |

### 3.2 现有数据补字段
- `exp_netqa_relations` 增 `valid_from/valid_to/version`（或 side table）；检索过滤：只取 `status=active AND (valid_to IS NULL OR valid_to > now())`；
- `quizzes` 增 `status`（draft/ready/assigned/closed）与 `version`；
- `course_spaces` 增 `version`；导出/同步记录版本；
- 所有状态变化写入 `action_logs`；不直接删旧状态。

---

## 四、整题通过率（Task Pass@1）

### 4.1 定义
对每题 q、系统 s，令：
- `A`：答案非空、格式可读；
- `C_target`：答案覆盖目标概念比例 ≥ 0.6；
- `C_prereq`：SC_det ≥ 0.5（或至少 1 个先修）；
- `C_cite`：引用标注存在且引用片段可在上下文中定位（CITE>0 或来源数>0）；
- `C_hard`：无 HARD 级专名/数字无出处；
- `C_hr`：HR_det ≤ 阈值（或人工/grounded HR 不高于基线）；
若全部适用项通过，`TaskPass@1=1`，否则 0。报告：
1. **语义组件命中率**（component hit）：各项通过率；
2. **整题全通过率**（all-pass）：`TaskPass@1` 均值；
3. **失败原因分布**（缺目标/缺先修/引用不足/幻觉/格式）。

### 4.2 评测集与对照
- 数据：`full_v3_g0p`、`full_v3_g3p` 各 100 题（已有答案/引用）；
- 对照：G0′ vs G3+；同时报告 G0′ 字段/本体条件差异（如果有）；
- 输出：`task_pass_G0p.json` / `task_pass_G3p.json` / `TASK-PASS-REPORT.md`；
- 代码：新增 `backend/scripts/task_pass_eval.py`，复用 `det_prereq.py`/`det_gen_eval.py` 的判据；

### 4.3 验收
- 100 题全部有 pass/fail 与原因；
- 报告 component hit 与 all-pass 两列，禁止只报 component；
- 与 34/35/42 号口径一致；若 G3+ all-pass 提升但 KR 权衡仍在，如实写。

---

## 五、实施顺序与工作量

| 阶段 | 工作 | 预计 | 验收 |
|---|---|---:|---|
| P0 | `ActionSpec`/`StateAssertion` dataclass + ORM 迁移 + 3 个单测 | 2 天 | 迁移/回滚通过 |
| P1 | 5 个动作卡 + catalog/preview/execute API + Policy 白名单 | 2 天 | 教师发布/学生提交/审计闭环 |
| P2 | 状态表/字段 + 检索/发布过滤 + 版本回写 | 1.5 天 | 过期关系不进检索 |
| P3 | task_pass_eval 脚本 + G0′/G3+ 100 题 | 1 天 | 报告落盘 |
| P4 | 论文/文档同步（34/35/42 附录） | 0.5 天 | 数据一致 |

---

## 六、风险与边界
- **不做通用动作执行器**：仅白名单 action_type；任何写操作走 PolicyEngine + action_logs；
- **不伪造状态**：valid_from/valid_to 缺失时标 unknown，不猜；
- **不把 TaskPass 当唯一指标**：与 SC_det/KR/HR 并列，失败原因必须可解释；
- **不把论文行业结果外推**：论文 50 题/单企业，本项目 100 题/单课程，仍属小样本。

---

## 七、与论文的对应
- 论文 §3 四层架构 → 本清单的 2/3 节；
- 论文 §4.3 工具语义 → 2.2 动作卡；
- 论文 §4.4 状态语义/动作规划 → 3 节；
- 论文 §5 整题全通过率 → 4 节；

> 本清单是“改造方案”，未直接改代码；建议按 P0→P4 分批实施。
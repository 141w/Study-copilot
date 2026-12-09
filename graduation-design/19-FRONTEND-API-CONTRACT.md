# 双端（教师 / 学生）后端接口契约 · 前端开发交接文档

> 配套计划：[18-PALANTIR-DUAL-ROLE-EXECUTION-PLAN.md](18-PALANTIR-DUAL-ROLE-EXECUTION-PLAN.md)
> 交付人：后端（lead）· 交付日期：2026-11-27
> 状态：**后端底座 Wave 1 + Wave 3（Kinetic Layer / 双端聚合路由）已完成并通过单测**。
> 前端可据此直接开发；本文件即前后端唯一契约（字段名、枚举、错误码以本文为准）。

---

## 0. 一页速览

| 维度 | 结论 |
|---|---|
| 数据库 Head | `c2d3e4f5a6b7`（单头，已挂 `b1c2d3e4f5a6` 之上） |
| 新增/变更表 | `users`(role/student_no/class_name)、`course_spaces`(ontology_engine/is_public_course)、`quizzes`(created_by/assigned_class/concept_ids)、新建 `exp_netqa_qa_logs` / `exp_netqa_tbox_extensions` / `exp_netqa_action_logs` |
| 新增路由 | `/api/teacher/*`（18 条，全 require_teacher）、`/api/student/*`（4 条，require_student） |
| 变更路由 | `/api/auth/login|me|register`（带 role）、`/api/experimental/netqa/ask`（course_space_id + 落日志 + 回退链）、netqa 写操作加教师守卫 |
| 鉴权 | JWT 新增 `role` claim；返回体带 role；`require_teacher`/`require_student` 失败统一 **403** |
| 前端工程量 | 升级 5 个既有页 + 新建 1 个 `TeacherStudentsView.vue`（`/teacher/students`） |

### 前端落地顺序建议
1. 登录态接入 `role`（`authStore.user.role`）+ 侧栏动态导航 + 路由守卫（`meta.roles`）。
2. `/chat` 新增「课程本体增强」与「对比纯大模型」、绑定 `course_space_id`。
3. `/courses/:id/kg` 教师 4-Tab 治理台（复用 `/api/teacher/*` 与既有 netqa 路由）。
4. `/analysis` 教师班级学情看板 / 学生提问档案。
5. `/quiz` 教师发布统计 / 学生班级待办。
6. 新建 `/teacher/students` 学生管理页。

---

## 1. 鉴权与角色（所有页面共用）

### 1.1 角色枚举
```ts
export type UserRole = 'teacher' | 'student';
```
- 默认注册 `student`；教师由运维脚本提权（见 §8），注册接口不接受 teacher。
- JWT access/refresh token 均内嵌 `role`；前端 `authStore` 从 `/auth/login` 与 `/auth/me` 读取。

### 1.2 登录 / 刷新 / 当前用户
`POST /api/auth/login`（form: username/password）→
```ts
interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: 'bearer';
  role: UserRole;          // ★ 新增
}

interface UserProfile {
  id: string;
  username: string;
  email: string;
  created_at: string;
  role: UserRole;          // ★ 新增
  student_no: string | null;   // ★ 新增
  class_name: string | null;   // ★ 新增
}
```
- `GET /api/auth/me` → `UserProfile`
- `PUT /api/auth/me` → `UserProfile`
- `POST /api/auth/register` 请求体新增可选 `student_no?`、`class_name?`；响应为 `UserProfile`。

### 1.3 越权约定
- 访问 `/api/teacher/*` 时若非教师：**403** `{"detail": "该操作仅教师账号可用"}`
- 访问 `/api/student/*` 时若非学生：**403** `{"detail": "该操作仅学生账号可用"}`
- 前端路由守卫应在进入前拦截，但仍需处理 403（防 JS 被绕过 / 直接调用）。

### 1.4 侧栏与路由守卫建议
```ts
// router meta 示例
{ path: '/teacher/students', meta: { requiresAuth: true, roles: ['teacher'] } }
// 侧栏：teacher → 课程与本体治理 / 班级学情 / 学生管理 / 测验管理 / AI 问答调试
//       student → 首页 / 课程空间 / AI 问答 / 我的资料 / 做题作业 / 学习分析 / 笔记
```

---

## 2. 仪表盘统一响应包

教师/学生路由的所有查询接口统一形如：
```ts
interface OkList<T> { ok: true; count: number; items: T[]; }
interface OkObj { ok: true; [k: string]: unknown }
```
错误统一走 `{"detail": string}`（AppError 体系），HTTP 状态码有意义（400/403/404/422）。

---

## 3. 教学实验问答 /ask（ChatView 衔接）

`POST /api/experimental/netqa/ask`（登录即可，学生/教师均可）

请求体（在原有基础上**新增 course_space_id**）：
```ts
interface NetQAAskRequest {
  query: string;
  mode?: 'dense'|'hybrid'|'graph'|'contrast'|'scaffold'|'full'; // 默认 full(M5)
  top_k?: number;              // 1..20
  max_context_tokens?: number; // 200..4000
  source_type?: 'slides'|'exam'|null;
  corpus_version?: string | null;   // e.g. 'netqa_v2_ed8' | 'netqa_v3,netqa_exam_v1'
  concept_index_source?: 'file'|'db';
  llm_only?: boolean;          // G0 纯大模型对比
  stream?: boolean;
  course_space_id?: string | null;  // ★ 新增：绑定课程（用于回退链 + 日志落课程）
}
```

非流式响应（`stream=false`）：
```ts
interface NetQAAskResponse {
  query: string;
  mode: string;
  query_concepts: string[];
  scaffold_concepts: string[];
  graph_concepts: string[];
  concept_names: Record<string, string>;
  contrast_pairs: any[];
  has_scaffold: boolean;
  has_contrast: boolean;
  tokens: number;
  sources: SourceCard[];       // 证据卡（含 section_path / locator / unit_type）
  answer: string;
  error: string | null;
  llm_config_source?: 'user'|'teacher'|'system'|'none'; // ★ 新增：本次用了谁的配置
}
```

流式（`stream=true`，SSE）：
- 首包 `{"type":"meta", ...NetQAAskResponse 去掉 answer/error}`
- 之后 `{"type":"token","content":"..."}` 逐字
- 异常 `{"type":"error","error":"..."}`
- 结束 `data: [DONE]`
- **无论成功/失败/断开，服务端都会落 `exp_netqa_qa_logs`**（学生端提问档案、教师端热力图的数据源）。

**学生端无需自配 Key**：回退链「自有 → 课程教师默认 → 系统默认」，`llm_only` 对比亦然。前端「对比纯大模型」按钮即发起 `llm_only:true` 的同题请求。

---

## 4. 教师端接口（全部 require_teacher）

### 4.1 学生管理 T2（`TeacherStudentsView.vue`）

`GET /api/teacher/students?class_name=&search=&limit=100&offset=0`
```ts
interface TeacherStudentRow {
  id: string; username: string; email: string; role: UserRole;
  student_no: string | null; class_name: string | null;
  is_active: boolean; created_at: string | null;
  quiz_total: number; quiz_wrong: number; qa_count: number;
}
// → { ok: true; count: number; items: TeacherStudentRow[] }
```

`PATCH /api/teacher/students/{student_id}` body `{ is_active?: boolean; class_name?: string }`
→ `{ ok: true; id: string; is_active: boolean; class_name: string | null }`（学生不存在 404）

`GET /api/teacher/students/{student_id}/profile`
```ts
interface StudentProfileResp {
  ok: true;
  student: { id: string; username: string; email: string; student_no: string|null;
             class_name: string|null; is_active: boolean };
  stats: { quiz_total: number; quiz_wrong: number; accuracy: number; qa_count: number };
  recent_question_concepts: { id: string; name: string; section_path: string|null }[];
  recent_questions: { query: string; mode: string; created_at: string|null }[];
}
```
> 隐私红线：单生画像**不含个人笔记**，只含答题/提问聚合。

### 4.2 班级学情看板 T3（`AnalysisView.vue` 教师视角）

`GET /api/teacher/analytics/question-concepts?class_name=&days=30`
```ts
interface QuestionConceptsResp {
  ok: true; class_name: string|null; days: number; total_questions: number;
  by_concept: { concept_id: string; name: string; section_path: string|null;
                chapter: string; count: number }[];
  by_chapter: { chapter: string; count: number }[];
}
```

`GET /api/teacher/analytics/wrong-questions?class_name=&days=30`
```ts
interface WrongRankResp {
  ok: true; class_name: string|null; days: number;
  items: { quiz_id: string; question: string; question_type: string;
           concept_ids: string[]; wrong_count: number }[];
}
```

`GET /api/teacher/analytics/weak-alerts?class_name=&days=30`
```ts
interface WeakAlertsResp {
  ok: true; class_name: string|null; days: number;
  items: {
    concept_id: string; name: string; section_path: string|null; chapter: string;
    error_rate: number;    // 百分比 0-100（quiz 错误率）
    wrong_count: number; total_count: number;
    ask_count: number;     // 提问频次
    alert_score: number;   // 0-100 双维加权预警分
  }[];
}
```
> 热力图用 `by_chapter`/章节×概念；薄弱点清单用 `weak-alerts`，点击概念可跳 `/courses/:id/kg`。

### 4.3 本体治理 T1（`CourseKgView.vue` 教师 4-Tab）

**T-Box 受控扩展（Tab ③）**
- `GET /api/teacher/tbox-extensions?status=pending|approved|rejected&kind=class|relation`
```ts
interface TboxExt {
  id: string; kind: 'class'|'relation'; code_name: string; display_name: string;
  parent_class: string|null; domain_class: string|null; range_class: string|null;
  axioms: { axioms?: string[] }; reason: string|null;
  status: 'pending'|'approved'|'rejected';
  proposed_by: string|null; reviewed_by: string|null;
  reviewed_at: string|null; created_at: string|null;
}
// → { ok: true; count: number; items: TboxExt[];
//     core_classes: string[]; core_relations: string[]; top_class: string }
```
- `POST /api/teacher/tbox-extensions` body:
```ts
interface TboxProposeReq {
  kind: 'class'|'relation';
  code_name: string;       // 合法 OWL NCName：/^[A-Za-z][A-Za-z0-9_]{1,40}$/
  display_name: string;
  reason?: string;
  parent_class?: string;   // class 用；缺省 TeachingEntity
  domain_class?: string;   // relation 用
  range_class?: string;    // relation 用
  axioms?: string[];       // 白名单见下
  auto_approve?: boolean;  // 提议即批准
}
// → { ok: true; id: string; status: 'pending'|'approved' }
```
> 校验失败 422，`detail` 为中文原因（重名核心类 / 非法 NCName / 父类不存在 / 公理冲突）。
> `axioms` 白名单：SymmetricProperty, AsymmetricProperty, TransitiveProperty, IrreflexiveProperty, ReflexiveProperty, FunctionalProperty, InverseFunctionalProperty（对称与反对称、自反与非自反互斥）。

- `PATCH /api/teacher/tbox-extensions/{ext_id}/review` body `{ action: 'approve'|'reject'|'defer' }`
→ `{ ok: true; id: string; status: string }`

**概念治理（A2）**
- `PATCH /api/teacher/concepts/{concept_id}` body
```ts
interface ConceptCurateReq {
  concept_type?: 'CONCEPT'|'ALGORITHM'|'HARDWARE'|'DATASTRUCTURE'|'STATE';
  aliases?: string[];
  status?: 'active'|'pending'|'rejected';
}
// → { ok: true; id: string; curated: Record<string, unknown> }
```
> 改类型时会复检 C1（被 active SolvesProblem 指向者必须为 STATE），违例 422。

**Action 审计时间线（Tab ④）**
- `GET /api/teacher/actions?action_type=&limit=100&offset=0`
```ts
interface ActionLogRow {
  id: string; actor_id: string|null; actor_role: UserRole|null;
  action_type: string;  // ReviewRelationAction/CurateConceptAction/ProposeAndApproveTBoxAction/
                        // PublishOntologyAction/AskAndLogQAAction/SubmitQuizAndTrackAction
  target_type: string|null; target_id: string|null;
  payload: Record<string, unknown>;
  validation_passed: boolean; error_msg: string|null; created_at: string|null;
}
// → { ok: true; count: number; items: ActionLogRow[] }
```

**发布本体（A4）**
- `POST /api/teacher/ontology/publish` → `{ ok: true; export: {...}; neo4j: {...}; report: {...} }`
  存在 C1-C3/CQ 违例时 **422** 且不发版（detail 给出前 3 条）。

> 其余 Tab ①②（图谱总览 / pending 关系审核队列）沿用既有 netqa 路由：
> `GET /api/experimental/netqa/ontology/subgraph`、`GET /api/experimental/netqa/relations/pending` 读取；
> **终审写操作请改用 `PATCH /api/teacher/...` 体系或已加教师守卫的
> `PATCH /api/experimental/netqa/relations/{id}/review`**（见 §6）。

### 4.4 测验管理 T5（`QuizView.vue` 教师视角）

- `POST /api/teacher/quizzes/assign` body `{ quiz_ids: string[]; assigned_class: string }`
→ `{ ok: true; assigned_class: string; assigned: string[]; missing: string[] }`
- `GET /api/teacher/quizzes/stats?class_name=`
```ts
interface QuizStatsResp {
  ok: true; class_name: string|null; total_quizzes: number;
  items: { quiz_id: string; assigned_class: string|null;
           submissions: number; correct: number; accuracy: number }[];
}
```

### 4.5 课程桥接
- `GET /api/teacher/courses/{course_id}/ontology-engine`
→ `{ ok: true; course_id; name; owner_id; ontology_engine: 'standard'|'netqa_v2_ed8'; is_public_course: boolean }`

---

## 5. 学生端接口（require_student）

### 5.1 班级待办测验 S3（`QuizView.vue` 学生视角）
- `GET /api/student/assignments`
```ts
interface AssignmentResp {
  ok: true; class_name: string|null;
  items: { quiz_id: string; question: string; question_type: string; options: string|null;
           concept_ids: string[]; done: boolean; created_at: string|null }[];
  note?: string;   // 未设置班级时的提示
}
```
- `POST /api/student/quizzes/submit` body `{ quiz_id: string; user_answer: string }`
→ `{ quiz_id; user_answer; correct_answer; is_correct: boolean; explanation: string|null }`（A6 带审计）

### 5.2 个人提问知识点档案 S4（`AnalysisView.vue` 学生视角）
- `GET /api/student/qa-archive`
```ts
interface QaArchiveResp {
  ok: true; total: number;
  by_chapter: { chapter: string; count: number;
                questions: { query: string; created_at: string|null }[] }[];
}
```

### 5.3 公共课程（只读权威资源）
- `GET /api/student/public-courses`
→ `{ ok: true; items: { id; name; description; color; ontology_engine; is_public_course: true; owner_id }[] }`

---

## 6. 既有 netqa 路由的权限变化（前端需知）

以下写操作**现在要求教师**（学生调用 403）：
| 方法 | 路径 |
|---|---|
| DELETE | `/api/experimental/netqa/documents/{doc_id}` |
| PATCH | `/api/experimental/netqa/relations/{relation_id}/review` |
| GET | `/api/experimental/netqa/ontology/export` |
| POST | `/api/experimental/netqa/ontology/sync-neo4j` |

只读接口（status/subgraph/search/documents 列表/relations 列表/report/neo4j-stats）学生/教师均可。

---

## 7. 数据类型映射（前端常量）

```ts
export const CONCEPT_TYPES = ['CONCEPT','ALGORITHM','HARDWARE','DATASTRUCTURE','STATE'] as const;
export const RELATION_TYPES = ['PrerequisiteOf','ContrastsWith','PartOf','ImplementedBy','SolvesProblem'] as const;
export const ACTION_TYPES = [
  'ReviewRelationAction','CurateConceptAction','ProposeAndApproveTBoxAction',
  'PublishOntologyAction','AskAndLogQAAction','SubmitQuizAndTrackAction',
] as const;
export const ONTOLOGY_ENGINES = ['standard','netqa_v2_ed8'] as const;
```

---

## 8. 环境准备（后端已就绪，前端联调需要）

```bash
# 1) 应用迁移到单头 c2d3e4f5a6b7（新建 3 表 + 扩列）
cd backend && alembic upgrade head

# 2) 提权教师账号（先注册，再提权）
python scripts/dual_role_admin.py promote-teacher --username teacher01

# 3) 初始化公共《计算机网络（第8版）》课程空间（幂等）
python scripts/dual_role_admin.py seed-course \
  --teacher-username teacher01 --name "计算机网络（第8版）" --class-name "23计科1班"
```

学生注册时填 `class_name`（与课程班级一致）即可被教师端按班级聚合。

---

## 9. 质量门禁现状

- `pytest` 全量通过（新增 `tests/test_dual_role_backend.py` 14 例）
- `mypy app` 0 error（139 files）
- `ruff check app tests` All checks passed
- Alembic `heads` 单头 `c2d3e4f5a6b7`

---

## 10. 待前端开发清单（对应 18 号计划 §3.2）

| 页面 | 路由 | 教师视角 | 学生视角 |
|---|---|---|---|
| ChatView | `/chat` | 课程本体增强模式 + 调试先修回溯 + 同题对比 | 本体引导问答 + 一键对比纯大模型 |
| CourseKgView | `/courses/:id/kg` | 4-Tab 治理台（图谱/审核/T-Box/审计） | 只读知识地图 |
| CourseDetail / Document | `/courses/:id`、`/documents` | 五源资源管理 + 上传入库 | 只读权威资源 + 私有资料 |
| AnalysisView | `/analysis` | 班级学情看板（热力图+错题+薄弱预警） | 个人提问档案 |
| QuizView | `/quiz` | 按薄弱点出题 + 班级发布统计 | 班级待办 + 刷题错题 |
| **TeacherStudentsView（新建）** | `/teacher/students` | 学生名单/启禁用/单生画像 | 无权限（403/回跳） |

> 前端完成后请回传「页面对接问题清单」，我（后端）据此联调收口。

---

## 附录 A · 前端联调三问的后端确认（2026-11-28 追补）

> 回执来源：`pastes/20261128-003420695.txt` 页面对接问题清单（3 项）。以下为最终实现与契约。

### A.1 学生直接访问公共课程 `GET /api/courses/{id}`（已支持，无需 engine 路由参数）

**行为变更（新增，向后兼容）**：
- `GET /api/courses`（列表）与 `GET /api/courses/{id}`（详情）现在对**学生也返回公共课程**（`is_public_course=true`），私有他人课程仍 404（不泄露存在性）。
- `CourseResponse` 新增 4 个字段：
```ts
{
  ...原有 id/name/description/color/created_at/updated_at/document_count/note_count,
  ontology_engine: 'standard' | 'netqa_v2_ed8';  // 课程走哪套本体底座
  is_public_course: boolean;                       // 是否公共课程
  owner_id: string;                                // 课程归属教师 id
  is_owner: boolean;                               // 当前登录者是否课程所有者
}
```
- `GET /api/courses/{id}/documents` 对公共课程**返回 200 + 空数组**（不 404）；但**不会泄露教师私有标准 documents**。学生浏览公共课程的权威五源内容请走 `GET /api/experimental/netqa/documents`（只读 netqa 语料）。
- 前端可据此：学生刷新 /courses/:id 不再 404/403；用 `is_owner=false && is_public_course=true` 判定「只读公共课程视图」；`ontology_engine==='netqa_v2_ed8'` 时显示「课程本体增强」入口。**不再依赖 URL 上的 ?engine= 参数**。
- 学生端的 `GET /api/teacher/courses/{id}/ontology-engine` 仍为教师专属（403）；学生请直接用上面 `CourseResponse.ontology_engine` 字段。

### A.2 教师五源上传与增量入库（新增 `POST /api/teacher/ingest`）

- `GET /api/teacher/ingest/meta` → `{ ok:true, source_types:['syllabus','textbook','online','slides'], extensions:['docx','md','markdown','pdf','pptx','txt'], note }`
- `POST /api/teacher/ingest`（multipart/form-data，require_teacher）
  - form 字段：`file`（必填）
  - query 参数：`source_type`（必填，枚举 `syllabus|textbook|online|slides`）、`corpus_version`（默认 `netqa_v2_ed8`）、`profile`（可选，仅 `ed8`：第8版页过滤+QA隔离+版本升级）、`page_offset`（int，默认 0：书页=PDF物理页-offset，ed8 用）、`qa_isolation`（bool，默认 false：题干入 content、解答隔离入 answer）
  - 响应：
```ts
{
  ok: true; filename: string; source_type: string; corpus_version: string;
  documents: number; units: number; chunks: number;
  document_ids: string[]; char_count: number;
  profile: string | null; page_offset: number; qa_isolation: boolean;
}
```
  - 采用与 CLI 完全一致的解析→切块→embedding→落库管线，**幂等**（同内容 doc_id 稳定，重复上传覆盖）；单文件同步执行（数秒）。失败：422（类型/扩展名非法）或 502（解析/向量化异常）。
  - 落库后写一条 `IngestCorpusAction` 审计（可在 `GET /api/teacher/actions` 时间线看到）。
  - 上传成功后前端刷新 `GET /api/experimental/netqa/documents` 即可看到新文档与五源统计变化。
  - exam(真题) 不入本接口，走既有真题脚本。
  - **ed8 专用上传**：传 `profile=ed8`（可配 `page_offset`、`qa_isolation=true`）→ 后端按《第8版》跳过前置页/附录A答案/附录B/尾页并自动把 `corpus_version` 升为 `netqa_v2_ed8`；释疑类上传建议同时 `qa_isolation=true`。非法 profile 返回 422。

### A.3 本体报告字段 & 子图 query 参数（均满足，附字段映射表）

**报表 `GET /api/experimental/netqa/ontology/report`**：在 canonical 字段之上**补充了前端已兼容的扁平别名**（canonical 保留，向后兼容）：

| 前端 KPI 读取 | 后端新增扁平字段 | canonical 原字段 |
|---|---|---|
| `cq.passed` / `cq_passed` | `cq_passed` | `cq_summary.pass` |
| （总数/部分/失败） | `cq_total` / `cq_partial` / `cq_fail` | `cq_summary.total/partial/fail` |
| `constraints.total_violations` / `violations_count` | `violations_count`（+ `constraints` = validation 别名） | `validation.total_violations` |
| `reasoning.inferred_count` / `total_inferred` | `reasoning.inferred_count`（+ 顶层 `inferred_count`） | `inferred_total` |

> 真机实测：`cq_total=20, cq_passed=11, violations_count=0, inferred_count=77`，四个字段全部有值。

**子图 `GET /api/experimental/netqa/ontology/subgraph`**：**已原生支持 `query` 参数**，无需前端做「概念名→ID」查表：
- 参数：`concepts`（逗号分隔概念 id，可选）**或** `query`（自然语言/概念关键词，未给 concepts 时用本体词表链接出种子）、`hops`（1–3，默认 2）、`limit`（5–200，默认 60）、`include_pending`（默认 false）。
- 前端 `?query=<概念关键词>&hops=2` 可直接用；若关键词无法链接到任何本体概念，返回 **400** `detail: "需要 concepts 或能链接到本体概念的 query"`——请据此提示用户换个更具体的概念词，而不是空白图。
- 响应 `{ seeds, nodes[{id,name,type,section_path,chunk_count,hop,role}], edges[{source,target,type,confidence}], truncated }`。

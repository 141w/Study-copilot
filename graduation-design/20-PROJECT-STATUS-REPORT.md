# 项目推进状态报告

| 项 | 内容 |
|---|---|
| 项目 | 基于本体与大模型的课程智能问答系统（Study Copilot · NetQA 双端） |
| 报告日期 | 2026-11-29 |
| 代码分支 / HEAD | `master` @ `73f8f01`（feat(dual-role): 双端教师/学生架构落地） |
| 数据库版本 | Alembic 单头 `c2d3e4f5a6b7` |
| 总体进度 | **约 76%**（Stage 任务完成 31/41 口径，见 16-PROGRESS-TRACKER.md） |
| 一句话结论 | **双端工程（后端 + 前端）已整体落地并通过实测；剩下的关键路径卡在「素材」与「模型冻结」两项外部资源上。** |

---

## 一、当前状态总览

```
Wave 0 开题+阻塞清零 (11.28-12.02)  ▓▓▓▓▓▓░░░░  外部阻塞待清零（素材/模型）
Wave 1 双端鉴权+桥接+落库 (12.03-12.14) ▓▓▓▓▓▓▓▓▓▓ 100% 已提前完成
Wave 2 第8版语料+本体v2+评测 (01.11-01.25) ░░░░░░░░░░ 0%  等 B4/B5
Wave 3 动能层+原生融入 (01.26-02.15)   ▓▓▓▓▓▓▓▓▓▓ 100% 已提前完成
Wave 4 应用层验证+中期 (02.16-03.21)   ░░░░░░░░░░ 0%
Wave 5 论文三稿+答辩 (03.22-05.03+)   ░░░░░░░░░░ 0%
```

| 阶段 | 进度 | 状态 |
|---|---|---|
| 准备期 | 100% | ✅ |
| Stage 0 开题门禁 | 100% | ✅（开题报告已定稿送导师，等签字） |
| Stage 1 语料+构建 | 67% | 🔶 代码就绪，**卡 v2 五源素材** |
| Stage 2 OWL+Neo4j | 100% | ✅ 代码 + 真机链路 + C1-C3 零违例 |
| Stage 3 工作台+评测 | 71% | 🔶 **双端前后端完成**，待 G0–G3 生成评测 |
| Stage 4 论文+答辩 | 0% | ⏸️ |

---

## 二、本次已交付（提交 `73f8f01`，45 文件 / +8155 行）

### 后端（Wave 1 + Wave 3）
- **数据层**：迁移 `c2d3e4f5a6b7`（单头）——`users` 加 `role/student_no/class_name`；`course_spaces` 加 `ontology_engine/is_public_course`；`quizzes` 加 `created_by/assigned_class/concept_ids`；新建 `exp_netqa_qa_logs` / `exp_netqa_tbox_extensions` / `exp_netqa_action_logs`。
- **双端鉴权**：`require_teacher` / `require_student`（越权 403）；登录/注册/me 返回 role；`scripts/dual_role_admin.py` 教师提权 + 公共课程初始化。
- **课程桥接**：`GET /courses` 与 `/{id}` 对学生返回公共课程（`is_owner/is_public_course`），私有课 404 不泄露。
- **问答**：`/netqa/ask` 落 `exp_netqa_qa_logs` + BYOK 回退链（自有→课程教师→系统→无），学生免自配 Key。
- **Palantir 动能层**：6 个 Action（C1-C3 / Kahn 无环护栏 + 统一审计）+ T-Box 受控扩展（NCName/重名/公理冲突校验）。
- **聚合路由**：`api/teacher.py` 17 条、`api/student.py` 4 条、五源上传入库 `POST /teacher/ingest`。

### 前端（原生融入：升级 5 页 + 新建 1 页）
- 角色侧栏动态导航 + 路由守卫（`/teacher/students` 仅教师）。
- 升级 `ChatView / CourseKgView / CourseDetailView / AnalysisView / QuizView` + 新建 `TeacherStudentsView`。
- 五源上传弹窗（教师且课程所有者）、报表 KPI 扁平别名、子图 `query` 400 友好提示。

### 文档
- `16-PROGRESS-TRACKER.md` 更新至 74%、新增「双端扩展」整节；`18-PALANTIR-DUAL-ROLE-EXECUTION-PLAN.md`、`19-FRONTEND-API-CONTRACT.md`（含附录 A 三问回执）。

### 门禁（实测）
| 项 | 结果 |
|---|---|
| 后端 pytest | **1156 passed / cov 76.40%**（4 例仅 SQLite 缺 `pg_ts_config`，连真实 PG 13 passed） |
| mypy | 0 error（140 文件） |
| ruff | All checks passed |
| 前端 vue-tsc | 0 error |
| 前端 vitest | **516 passed（69 files）** |
| 前端 build | 成功 |
| Alembic | 单头 `c2d3e4f5a6b7` |

---

## 三、真机端到端实测结论（2026-11-28，本地 PostgreSQL）

- 后端 `/health` = healthy（`fts_config=zh`、database ok）。
- 注册/登录角色分流、`/auth/me` 带班级、越权 403 —— 通过。
- `/ontology/report` 扁平别名：`cq_total=20, cq_passed=11, violations=0, inferred=77`。
- `/ontology/subgraph?query=TCP拥塞控制` 200（54 节点）；无法匹配 query → 400。
- 教师 `/teacher/*`（学生/学情/审计/T-Box/ingest/meta）全 200；五源上传入库 `docs=1/units=1/chunks=1`。
- `/netqa/ask`（无 Key 学生）优雅提示「尚未配置模型服务」且 `qa_logs +1` 落库正确。
- 前端 Vite（代理→后端）全链路：SPA 200、注册→登录→课程→学生待办→越权 403 全通。
- 测试数据已清理，语料复原：20 文档 / 2820 切片 / 523 概念 / 582 关系。

---

## 四、下一步（按时间与依赖排序）

### ① 本周（2026-11-29 ~ 12-02，Wave 0 收口 · P0）
1. **补齐 v2 五源素材**（见资源 B4）：`00-教学大纲/`、`04-在线资源/` 目录目前**仍不存在**；`01-教材/` 已有第 8 版正书与释疑 PDF（仅缺大纲与在线资源）。到位后即可跑入库脚本。
2. **冻结主力评测模型**（见资源 B5）：确认余额/RPM/TPM/连通性，冻结 Model ID（候选 `step-3.7-flash`）。
3. **开题报告签字定稿**：拿到导师签字，凑齐齐齐五源素材目录。
4. 顺手处理工程债：真机跑一次 `/ask` 大模型流式端到端（发一次真实 token 流）、收口剩余文档漂移（见待办 #18/#19）。

> 验收门禁：开题 3 页零溢出获签；五源目录非空；模型连通性留档；`pytest/mypy/ruff/vue-tsc` 全绿（当前已满足）。

### ② 寒假（2027-01-11 ~ 02-15，Wave 2 + Wave 3 收官 · 论文最硬实证）
5. 第 8 版语料入库（`netqa_v2_ed8`）：3 页小样抽检 → 第 1–9 章核心原理 + 本章重要概念（跳过 p.456–471 附录答案），释疑与习题严格分离。
6. `llm_extractor` 增量抽取 + `llm_judge` 复判 → `ontology_v2`，B-Rule/B-LLM/B-Hybrid 内在评测 + 双人盲审 Cohen κ；重导 OWL/TTL 并同步 Neo4j。
7. `netqa_gen_eval.py`：30 题校准 → 100 题跑 **G0/G1/G2/G3** 四维指标（KR/SC/CA/HR）+ 30 题人工 κ。
8. 工程侧：跑批 357 条 pending 弱关系的 LLM 证据锚定复判（待办 #20）。

> 验收门禁：`v1` 复跑 M0–M5 与 13 号报告分毫不差；`v2_ed8` 五源全可查；C1-C3 零违例、强先修 0 环、20 CQ 全 PASS。

### ③ 中期与收尾（2027-02-16 起，Wave 4 / Wave 5）
9. 组织 15–30 组（真实/分层模拟）学生使用数据 → `/analysis` 产出「提问知识点分布 + 错题交叉薄弱预警」应用层实证图；提交《中期报告》。
10. 论文三稿（第 2 章 Palantir 方法论对照、第 3–6 章核心数据）→ 查重 ≤20% + AIGC ≤20% → 答辩。

---

## 五、还需要什么资源（按优先级）

| # | 优先级 | 资源 | 卡住什么 | 交付形式 / 放置 |
|---|---|---|---|---|
| **B4** | **P0** | v2 五源课程素材：① 本校第 8 版教学大纲（DOCX/PDF）；② 谢希仁第 8 版核心章干净文本（先 3 页小样抽检，拒劣质扫描全书）；③ 3–5 篇在线资源快照（RFC/Wireshark） | Stage 1 后半段 + Wave 2 全部实验 + G0–G3 评测 | 放 `graduation-design/netqa_corpus/00-教学大纲/`、`01-教材/`、`04-在线资源/` |
| **B5** | **P0** | 主力评测模型冻结：API 余额、RPM/TPM、连通性验证，冻结 Model ID | `llm_extractor`/`llm_judge` 跑批、G0–G3 生成评测、/ask 真实流式验收 | 用户本机确认；Agent 无法代验（`.env` 安全策略拦截，取不到 ENCRYPTION_KEY 解密库内 Key） |
| **B6** | P1 | 金标子图 + 双人独立盲审（网络层/传输层代表章节） | S1-9 构建期内在评测（Cohen κ） | 人工抽取 + 安排两位评审；工程脚本 Agent 可代做 |
| — | P1 | 导师签字（开题报告定稿） | Stage 0 正式收尾 | 纸质/电子签 |
| — | P2 | 15–30 组分层学生使用数据 | Wave 4 应用层验证 / 中期报告 | 真实或分层模拟均可 |
| — | P2 | 查重 + AIGC 检测工具额度 | 论文红线双控（≤20%） | 学校/第三方平台 |

> 说明：B4/B5 已登记为全局待办 **#36 / #37（截止 2026-12-02）**，到期会提醒。

---

## 六、当前风险与工程债

| # | 事项 | 影响 | 建议 |
|---|---|---|---|
| R1 | B4 素材持续缺失 | Wave 2 全部实验无法启动，论文核心数据无来源 | 12-02 前务必拿到大纲与教材核心章 |
| R2 | B5 模型未冻结 | 抽取/复判/评测全链停摆；`/ask` 真实流式未验收 | 本周内确认余额并冻结 |
| R3 | 本机 `:8000` 被其他项目（semantica）占用 | 直接 `start.sh` 起后端会撞端口 | 正式演示前腾出 8000，或改代理端口 |
| R4 | 前端 `/ask` 依赖用户自配 Key（BYOK） | 演示机若无 Key 会提示「尚未配置」 | 演示前在「模型设置」配好，或用回退链的教师/系统默认 |
| T1 | 仓库存在 19 个文档漂移 + 工具产物未提交（待办 #19，12-05） | 影响整洁度与可复现 | 单独收口一次提交 |
| T2 | 357 条 pending 弱关系未 LLM 复判（待办 #20） | 本体质量与 CQ 通过率 | 模型冻结后批量跑 |

---

## 七、快速自检命令

```bash
# 后端
cd backend && alembic heads                 # 应为 c2d3e4f5a6b7（单头）
DATABASE_URL=... pytest tests/ -q           # 1156 passed（4 例仅 SQLite 缺 pg_ts_config）
mypy app && ruff check app tests            # 0 / 全过
# 前端
cd frontend && npx vue-tsc --noEmit && npx vitest run && npm run build
# 双端初始化（首次）
cd backend && python scripts/dual_role_admin.py promote-teacher --username <教师账号>
python scripts/dual_role_admin.py seed-course --teacher-username <教师账号> --name "计算机网络（第8版）" --class-name "23计科1班"
```

---

*本报告基于 2026-11-29 仓库真实状态（HEAD `73f8f01`）与真机实测生成，随进度滚动更新。*

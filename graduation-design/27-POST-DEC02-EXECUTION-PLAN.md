# 2026-12-02 起全链路推进与实验执行总计划

| 属性 | 内容 |
|---|---|
| **课题名称** | 基于本体与大模型的课程智能问答系统设计与实现（实证课程：《计算机网络（第 8 版）》） |
| **制定日期** | 2026-12-02 |
| **基准状态** | 代码 `master @ 860fc0c`（工作区干净）；PG 单头 `c2d3e4f5a6b7`；纯净 v1 基线（20 文档 / 2820 切片 / 523 概念 / 582 关系） |
| **前置依据** | [15-NEW-TASKBOOK-IMPLEMENTATION-PLAN.md](15-NEW-TASKBOOK-IMPLEMENTATION-PLAN.md)、[16-PROGRESS-TRACKER.md](16-PROGRESS-TRACKER.md)、[18-PALANTIR-DUAL-ROLE-EXECUTION-PLAN.md](18-PALANTIR-DUAL-ROLE-EXECUTION-PLAN.md)、[25-PHASE-C-ONESHOT.md](25-PHASE-C-ONESHOT.md)、[26-WORK-SUMMARY-AND-PROGRESS-20261202.md](26-WORK-SUMMARY-AND-PROGRESS-20261202.md) |
| **核心策略** | **暂停增量功能开发，全面转向「清零外部阻塞 → 跑出论文核心实证数据 → 产出应用验证与三稿论文」** |

---

## 一、当前基线与三维真实进度定位

截止 2026-12-02，项目已完成全部双端架构与实验工具链施工（pytest `1185 passed` / mypy `0` / ruff `0` / vue-tsc `0` / vitest `518` / build 通过），并彻底解决了 pgvector HNSW 近似索引导致的评测非确定性问题（`--exact-search` 实测 42/42 指标逐位一致）。

为避免被单一口径（16 号表的“约 76%”）误导，本计划按**毕设交付三维口径**校准当前起点：

| 维度 | 当前真实进度 | 已落地的硬资产 | 尚未产出的核心空缺 |
|---|---:|---|---|
| **1. 系统工程与工具链** | **90%–95%** | 双端鉴权与 17+4+15 路由、Palantir 动能层 6 Action + T-Box 扩展、前端 6 页原生融入、OWL/Neo4j 双轨、ed8 入库校准（`page_offset=0`）、`gen_eval.py`、`phase_c.py`、`--preflight` | 仅缺 1 个 `ontology_v2` 批量跑批 CLI 脚手架（把已有 `llm_extractor`/`llm_judge`/`owl_exporter`/`neo4j_store` 串起）与真库初始化 |
| **2. 论文核心实证数据** | **15%–20%** | v1 确定性基线（M0–M5）、v1 本体 C1–C3 零违例校验、v1 Neo4j 同步留证 | **v2 五源入库数据、`ontology_v2` 抽取与 357 边复判、B-Rule/B-LLM/B-Hybrid 内在评测 + κ、G0–G3 百题生成评测 + κ、15–30 组学生应用实证均为 0** |
| **3. 论文撰写与流程节点** | **15%** | 外文翻译（[8] Oyewale）、4 篇新增外文归档、开题报告定稿 | 开题导师签字、中期报告、论文三稿、查重/AIGC 双控（≤20%）、答辩 |
| **综合毕设完成度** | **~55%–60%** | **“台子”基本搭完** | **“戏”尚未开演：剩余工作几乎全部围绕数据、实验与论文** |

### 当前必须直面的 4 个真实缺口

1. **P0 · B4 素材缺最后两块**：`graduation-design/netqa_corpus/` 下仍缺少 `00-教学大纲/` 与 `04-在线资源/`（第 8 版正书 485 页 + 释疑 298 页带文字层 PDF 已在 `01-教材/` 盘上），导致 `--preflight` 报 2 FAIL。
2. **P0 · B5 主力模型未冻结**：尚未确认 API 余额、RPM/TPM 与最终 Model ID（候选 `step-3.7-flash`），卡死所有 LLM 跑批与真实流式验收。
3. **P1 · 真库双端运行态为空白**：PG 中 `users` 仍是 `student=28, teacher=0`，`course_spaces` 中公共课程 `0` 条，`qa_logs / action_logs / tbox_extensions` 均为 `0`，尚未跑过真实大模型流式问答与双栏 G0 对比。
4. **P1 · 实验编排顺序风险（防重复花 API 费）**：现有 `netqa_phase_c.py --with-gen-eval` 会直接串联「五源入库 → 检索评测 → G0–G3 生成评测」，中间**不包含 `ontology_v2` 构建与 357 边复判**。若直接开跑 `--with-gen-eval`，G3 实际使用的是 v1 本体，后续建完 `ontology_v2` 必须重跑。**必须严格按「五源入库与检索评测 → `ontology_v2` 构建与发布 → G0–G3 生成评测」三段顺序执行。**

---

## 二、总体推进路线图（2026-12-02 → 2027-05）

```mermaid
flowchart TD
    P0["Phase 0 · 阻塞清零与真机首通<br/>2026-12-03 ~ 12-07 (P0)<br/>补大纲/在线资源 · 冻结模型<br/>初始化真库 · 真流式验收 · 开题签字"]
    P1["Phase 1 · 跑批脚手架与盲审准备<br/>2026-12-08 ~ 2027-01-10 (P1)<br/>补 ontology_v2 批处理 CLI<br/>定金标子图与盲审分工 · 备应用测验题"]
    P2["Phase 2 · 核心论文实证跑批 (Wave 2)<br/>2027-01-11 ~ 01-31 (P0)<br/>五源入库+零漂移 -> ontology_v2+内在评测<br/>-> G0-G3 百题生成评测+盲评 κ"]
    P3["Phase 3 · 应用实证与中期检查 (Wave 4)<br/>2027-02-16 ~ 03-21 (P1)<br/>15-30 组学生问答/测验实证<br/>6步双端彩排截图 · 提交中期报告"]
    P4["Phase 4 · 论文三稿与答辩 (Wave 5)<br/>2027-03-22 ~ 05-03+ (P1)<br/>04-11 初稿 -> 04-18 二稿 -> 04-25 归档<br/>查重<=20% & AIGC<=20% -> 答辩"]

    P0 --> P1 --> P2 --> P3 --> P4
```

### 里程碑总表

| 阶段 | 时间窗 | 核心目标 | 必须产出的硬交付 | 门禁判定 |
|---|---|---|---|---|
| **Phase 0** | 12-03 ~ 12-07 | 清零全部 P0 阻塞 + 真机首通 | 五源齐备、Model ID 冻结记录、开题签字件、真流式验收截图 | `--preflight --with-gen-eval` **全绿**；真库有教师+公共课+真实 `qa_log` |
| **Phase 1** | 12-08 ~ 01-10 | 补齐唯一剩余跑批脚本 + 备齐盲审/应用题集 | `netqa_ontology_v2_run.py`（+单测）、`gold_subgraph.jsonl` 范围、15–20 道带概念标签测验题 | 脚本 `--mock/--dry-run` 全通；盲审人选锁定 |
| **Phase 2** | 01-11 ~ 01-31 | **锁定论文全部核心实验数据** | `v2_results.json`、`ontology_v2.owl/.ttl`、内在评测+κ 表、`netqa_gen_eval_v1` 100 题表+κ | v1 exact **42/42 零漂移**；C1–C3 0 违例、0 环、20 CQ 全 PASS；κ ≥ 0.6 |
| **Phase 3** | 02-16 ~ 03-21 | 应用层双端实证 + 中期检查 | 15–30 组学生实证图表、6 步闭环高清截图、《中期报告》 | 中期检查通过；答辩演示链路在标准端口全通 |
| **Phase 4** | 03-22 ~ 05-03+ | 论文定稿、双控红线与答辩 | 论文正稿 + 9 项档案袋 + 查重/AIGC 报告 + 答辩 PPT/录屏 | 复制比 ≤ 20%、AIGC ≤ 20%、顺利答辩 |

---

## 三、分阶段详细施工与验收清单

### Phase 0｜阻塞清零与真机首通（2026-12-03 ~ 12-07，P0）

> **原则**：不写新业务功能，集中 3–5 小时把阻塞全局的外部条件与运行态一次清零。

#### 0.1 补齐 B4 最后两类素材（预计 1–2 小时）
1. **`graduation-design/netqa_corpus/00-教学大纲/`**
   - 放入本校《计算机网络（第 8 版）》课程教学大纲（`.docx` / `.pdf` / `.md` / `.txt` 均可，建议纯文本/文字版 DOCX 优先，避免扫描图片）。
   - 检查要点：包含课程目标、章节学时分配、重点难点与考核要求。
2. **`graduation-design/netqa_corpus/04-在线资源/`**
   - 放入 **3–5 篇**精选技术规范/抓包实践的干净 Markdown/TXT 快照，严格聚焦第 8 版核心原理与新增考点，推荐清单：
     - `01_RFC793_9293_TCP核心状态机与拥塞控制要点.md`（覆盖三次握手/四次挥手/滑动窗口/慢开始）
     - `02_RFC5681_TCP拥塞控制四算法详解.md`（慢开始/拥塞避免/快重传/快恢复）
     - `03_RFC9114_HTTP3与QUIC核心特性.md`（对应第 8 版应用层与运输层演进知识点）
     - `04_RFC826_ARP地址解析与跨网段转发实验.md`（对应易混辨析：IP/MAC/ARP）
     - `05_Wireshark_TCP与DNS抓包分析实验指南.md`（补足工程实践视角语料）
   - 命名统一英文/中文无特殊字符，单篇控制在 2,000–6,000 字，避免掺入大段无关页脚/广告噪声。

#### 0.2 冻结主力评测模型 B5（预计 0.5 小时）
- 预估整个毕设实证阶段的总调用规模：

| 用途 | 预估调用量 | 说明 |
|---|---:|---|
| `llm_extractor`（第 8 版代表章增量抽取） | ~150–250 次 | 聚焦第 8 版新增/核心原理章节 |
| `llm_judge`（357 条 pending 边复判） | ~360 次 | 含少量重试，带本地 JSONL 断点缓存 |
| `netqa_gen_eval` 校准（30 题 × 4 系统 + Judge） | ~240 次 | 先跑 30 题校准 Judge Prompt，确认无异常再全量 |
| `netqa_gen_eval` 全量（100 题 × 4 系统 + Judge） | ~560 次（续跑剩余 70 题） | 支持 JSONL 断点续跑，不重跑已完成的 30 题 |
| 演示与调试余量 | ~150 次 | 真流式验收、学生模拟与答辩预演 |
| **总计** | **约 1,460–1,560 次** | 建议预留 **≥ 2,000 次调用余额**，确认 RPM ≥ 30 |

- 本机确认候选模型（如 StepFun `step-3.7-flash` 或其他已备好额度的兼容 OpenAI 模型）余额、RPM/TPM 与直连延迟，在 [16-PROGRESS-TRACKER.md](16-PROGRESS-TRACKER.md) 中写死最终冻结的 `provider / base_url / model_name` 与确认日期，后续评测全程不换模型。

#### 0.3 真库双端初始化 + `--preflight` 全绿 + `/netqa/ask` 真流式首通（预计 0.5–1 小时）
1. **清理端口并确认本地环境**：检查 `:8000` 是否被其他服务占用（如 `semantica`），腾出 8000 或在本地测试明确指定端口。
2. **初始化真库教师账号与公共课程**（确保教师账号已通过注册页或既有账号存在）：
   ```bash
   cd backend
   PYTHONPATH=. python scripts/dual_role_admin.py promote-teacher --username <教师账号> --class-name "23计科1班"
   PYTHONPATH=. python scripts/dual_role_admin.py seed-course \
     --teacher-username <教师账号> \
     --name "计算机网络（第8版）" \
     --class-name "23计科1班"
   ```
3. **教师登录前端 →「模型设置」配好冻结的主力模型 Key** 并点击连通性测试通过。
4. **运行正式自检门禁（必须全绿）**：
   ```bash
   cd backend
   PYTHONPATH=. python scripts/netqa_phase_c.py --preflight --with-gen-eval --user <教师账号>
   ```
   验收标准：所有项 `PASS`（退出码 `0`），无任何 `FAIL`。
5. **完成 `/netqa/ask` 真实大模型流式端到端验收（关闭工程债 #18）**：
   - 使用一个**未配置任何个人 API Key 的学生账号**（`class_name="23计科1班"`）登录前端；
   - 进入「课程空间」确认看到《计算机网络（第8版）》「公共课程 · 只读」卡片，直接刷新 `/courses/:id` 无 403/404；
   - 点击「本体问答」进入 `/chat?mode=ontology`，开启「同题对比纯大模型 (G0)」，提问「请结合前置机理讲解 TCP 拥塞控制的慢开始与拥塞避免机制」；
   - 核验 4 点：① 两侧均正常逐字流式输出真实 token；② 顶部徽章显示 `课程教师共享`（验证 `llm_config_source` 修复与 BYOK 回退链生效）；③ 右侧/下方正常渲染局部本体子图与参考溯源；④ `psql` 查 `exp_netqa_qa_logs` 新增 2 条真实记录（`llm_only=false` 与 `true`），且 `latency_ms > 500`、`matched_concept_ids` 非空。

#### 0.4 开题定稿与文档小瑕疵顺手收口
- **开题报告签字**：拿回黄老师签字版，正式关闭 Stage 0。
- **文档纠偏（10 分钟）**：顺手清理 [16-PROGRESS-TRACKER.md](16-PROGRESS-TRACKER.md) 残留的 4 处旧字段（第 10 行旧 worktree 分支名、第 190/277 行“第 7 版”残留、门禁基线表更新至 `1185 passed / vitest 518`、SQLite 4 例归因改为 `pgvector <=> / PG ANY()`），并同步更新 [README.md](README.md) 索引补齐 19–27 号文档。

---

### Phase 1｜补齐唯一剩余跑批脚本与盲审准备（2026-12-08 ~ 2027-01-10，P1）

> **原则**：利用期末碎片时间把寒假开跑前的最后两项前置物做好，保证 1 月 11 日一放假就能直接跑批，不临时写代码。

#### 1.1 补齐 `ontology_v2` 批量跑批脚本（工程侧最后一块拼图）
当前 `llm_extractor.py`、`llm_judge.py`、`reasoning.py`、`owl_exporter.py`、`neo4j_store.py` 均已具备完善核心逻辑与单测，但 `scripts/netqa_ontology_build.py` 仍是 v1 0-LLM 版本。需新增一个薄编排 CLI `backend/scripts/netqa_ontology_v2_run.py`（CWD 无关、支持 JSONL 断点缓存与 `--mock` 冒烟）：
- `--step extract`：按章节抽样/全量读取 `corpus_version='netqa_v2_ed8'` 切片，调 `llm_extractor` 抽取第 8 版新增概念与候选关系，带本地 `extract_cache.jsonl` 断点续跑，落库 `status='pending'`；
- `--step judge-pending`：批量读取 `exp_netqa_relations WHERE status='pending'`（含现有 357 条 + 新增候选），调 `llm_judge` 做原文连续子串证据锚定复判，带 `judge_cache.jsonl` 断点续跑，写回 `llm_verdict / llm_reason / evidence_quote`；
- `--step export-sync`：运行 `reasoning.py`（C1–C3 约束检查 + R1–R3 推理 + 20 CQ 验证）→ 导出 `_derived/netqa_owl_v2/ontology_v2.{owl,ttl}` → 同步 Neo4j 图库并输出统计报告；
- `--step intrinsic-eval`：读取 `gold_subgraph.jsonl`，计算 **B-Rule / B-LLM / B-Hybrid** 三方案的 Precision / Recall / F1 及分层盲审抽样 CSV。
- 配套补齐 Mock 单测，保持 `mypy 0 / ruff 0 / pytest 全绿`。

#### 1.2 启动 B6 人工盲审与金标子图准备
- 严格参照 [23-BLIND-REVIEW-TEMPLATE.md](23-BLIND-REVIEW-TEMPLATE.md)：
  1. 锁定金标章节范围：**第 4 章 网络层（IP / 路由 / NAT / ARP / SDN）+ 第 5 章 运输层（TCP / UDP / 拥塞控制 / 流量控制 / QUIC）**；
  2. 提前联系 1 位计算机专业同学作为第二评审人（自己 + 同学独立盲审，分歧项按教材第 8 版原文页码仲裁）；
  3. 提前准备好 `gold_subgraph.jsonl` 初版骨架，避免寒假临时手标赶工。

#### 1.3 准备应用层测验题集（供 Wave 4 班级发布）
- 基于《计算机网络（第 8 版）》高频易混/先修概念（如 TCP vs UDP、拥塞控制 vs 流量控制、虚电路 vs 数据报、ARP/IP/MAC 协作、CSMA/CD vs CSMA/CA、HTTP/2 vs HTTP/3），准备 **15–20 道**带精确 `concept_ids` 标注的选择/简答题，供 Phase 3 在教师端 `/quiz` 发布给班级并触发薄弱知识点交叉预警。

---

### Phase 2（Wave 2）｜第 8 版语料与核心论文实证跑批（2027-01-11 ~ 01-31，P0）

> **核心纪律**：**严格按 4 步先后顺序跑批，严禁跳过 `ontology_v2` 直接跑 `--with-gen-eval`**；每步先跑 `--dry-run` / 小样本校准再跑全量；动库前先做一次 `pg_dump` 冷备留底。

#### Step 2.1：五源入库 + 确定性零漂移复核 + v2 检索层评测（Day 1–2）
1. 动库前对当前纯净 v1 库留一份快照（`pg_dump -h 127.0.0.1 -Fc study_copilot > _derived/phase_c/pre_v2_backup.dump`）。
2. 运行 Phase C 编排脚本（**不带 `--with-gen-eval`**，加 `--strict` 确保五源齐全）：
   ```bash
   cd backend
   PYTHONPATH=. python scripts/netqa_phase_c.py --strict
   ```
3. **本步验收门禁**：
   - `phase_c_manifest.json` 状态为 `ok`；
   - `exp_netqa_documents` 中 `corpus_version='netqa_v2_ed8'` 覆盖 `syllabus / textbook / online`（连同 v1 的 `slides / exam` 五源全可查）；
   - `v1` 确定性复核（`--exact-search`）与 `deterministic_baseline.json` **42/42 指标 0 漂移**；
   - 产出 `_derived/phase_c/v2_results.json`（第 8 版五源语料下 M0–M5 检索层消融数据）。

#### Step 2.2：`ontology_v2` 构建、复判、人工终审与双轨发布（Day 3–7）
1. 运行增量抽取与 pending 边证据复判：
   ```bash
   cd backend
   PYTHONPATH=. python scripts/netqa_ontology_v2_run.py --step extract --user <教师账号>
   PYTHONPATH=. python scripts/netqa_ontology_v2_run.py --step judge-pending --user <教师账号>
   ```
2. **通过前端教师治理台完成人机协同终审（真实留痕）**：
   - 登录教师账号进入 `/courses/:id/kg`（4-Tab 本体治理台）：
     - 在「Tab 2 候选关系审核」结合 LLM 复判结论与原文证据切片完成批量/关键边终审（沉淀真实 `ReviewRelationAction` 审计）；
     - 在「Tab 3 T-Box 受控扩展」演示至少 1 个受控扩展提议（如新增关系类型或子类，同时验证非法命名/公理冲突护栏拦截，沉淀 `ProposeAndApproveTBoxAction` 审计）；
     - 点击顶部「一键发布本体」（`PublishOntologyAction`），自动执行 C1–C3 零违例校验、导出 OWL/TTL 并同步 Neo4j。
3. **本步验收门禁**：
   - **C1–C3 逻辑约束违例数 = 0**；
   - **强先修图 0 环**（Kahn 拓扑检验通过）；
   - **20 项 CQ 全部 PASS**；
   - `_derived/netqa_owl_v2/ontology_v2.owl` 可被 Protégé 正常打开（roundtrip 校验一致）；
   - Neo4j 容器同步节点与关系数与 PG `active` 子图完全对齐（幂等复跑数不变）。

#### Step 2.3：构建期内在评测 + 双人盲审 Cohen's κ（Day 8–10）
1. 在锁定好的金标章节（网络层 + 传输层）上对比 **B-Rule（纯规则） / B-LLM（纯大模型） / B-Hybrid（本文双驱动+证据锚定）** 三组方案的 Precision / Recall / F1 与幻觉率；
2. 导出分层抽样盲审表（每类关系 ≥ 30 条），两位评审独立盲审并计算 Cohen's κ（目标 **κ ≥ 0.6**，分歧项记录仲裁依据）；
3. 所有 CSV 评分表与 κ 计算脚本结果归档至 `_derived/phase_c/blind_review/`。

#### Step 2.4：G0–G3 生成层百题评测 + 30 题人工双盲校验（Day 11–16）
1. **30 题校准先行**（防 Judge Prompt 偏置或大面积词法回退）：
   ```bash
   cd backend
   PYTHONPATH=. python scripts/netqa_gen_eval.py \
     --user <教师账号> --corpus-version netqa_v2_ed8 --calibrate 30
   ```
   检查 `calibration.json/md`：确认 LLM Judge 成功率 ≥ 95%、四维分数（KR / SC / CA / HR）分布有区分度、无明显模板漂移后再放行全量。
2. **全量 100 题断点续跑**：
   ```bash
   cd backend
   PYTHONPATH=. python scripts/netqa_gen_eval.py \
     --user <教师账号> --corpus-version netqa_v2_ed8
   ```
   产出 `_derived/netqa_gen_eval_v1/{generations.jsonl,scores.jsonl,summary.json,summary.md}`。
3. **30 题匿名双盲人工复核**：随机抽 30 题隐藏 G0–G3 系统身份，双人按 KR/SC/CA/HR 盲评，计算人-人 κ 与人-机（LLM Judge）一致率，确保生成层评测具备学术信度。

#### 本阶段锁定的 6 组论文核心实证资产（直接入稿）

| # | 实证图表/数据表 | 对应论文章节 | 产物来源 |
|---|---|---|---|
| E1 | 第 8 版五源语料规模、页过滤与切片分布表 | 第 3 章 | `phase_c_manifest.json` + `24-ED8-PAGE-OFFSET-CALIBRATION.md` |
| E2 | 构建期内在评测表（B-Rule vs B-LLM vs B-Hybrid + Cohen's κ） | 第 3 章 | `_derived/phase_c/blind_review/` |
| E3 | 动态本体 v2 统计 + C1–C3 约束纠错零违例 + R1–R3 推理边 + Neo4j 同步表 | 第 3 / 5 章 | `ontology_v2` 报告 + `exp_netqa_action_logs` |
| E4 | 检索层 M0–M5 确定性消融表（v1 确定性基线 + v2 五源增益，含 HNSW vs Exact 方法说明） | 第 6 章 | `deterministic_baseline.json` + `v2_results.json` |
| E5 | 生成层 G0–G3 百题四维评测表（KR / SC / CA / HR + 30 题盲审 κ） | 第 6 章 | `_derived/netqa_gen_eval_v1/summary.json` |
| E6 | 典型案例对比表（同一问题 G0 纯 LLM vs G3 本体引导：先修支架 + 对比矩阵 + 第 8 版页码溯源） | 第 4 / 6 章 | `generations.jsonl` + 前端实机截图 |

---

### Phase 3（Wave 4）｜应用层实证、全栈彩排与中期检查（2027-02-16 ~ 03-21，P1）

#### 3.1 应用层双端数据采集（02-16 ~ 02-28）
- 组织 **15–30 组**（优先邀请同班同学真实试用；不足部分采用分层模拟：高/中/低基础三档学生画像）账号注册进 `23计科1班`；
- 每组账号完成：① 3–5 次课程本体问答（沉淀 60–150 条 `exp_netqa_qa_logs`）；② 完成教师发布的 15–20 道班级测验题（沉淀 `quiz_attempts`）；
- 登录教师账号打开 `/analysis`（班级学情看板）与 `/teacher/students`（单生画像抽屉），导出并截取：
  - **班级高频提问概念分布图（按概念 & 按章节）**；
  - **高频错题榜 & 提问-错题双维薄弱知识点预警表**；
  - **单生隐私安全画像（仅显示高频提问概念与错题统计，不含私人笔记）**。

#### 3.2 6 步原生产品闭环全栈彩排（03-01 ~ 03-07）
- 拉起标准四栈（PostgreSQL + FastAPI `:8000` + Vite `:3000` + Neo4j `:7474/:7687`），完整走通一遍答辩演示剧本并同步截高清亮/暗色 UI 图：
  1. 教师登录 `/courses/:id`「权威五源库」→ 用内嵌弹窗（含 ed8 开关）演示增量入库；
  2. 进入 `/courses/:id/kg` 4-Tab 治理台 → 展示局部子图探查、候选边终审（`ReviewRelationAction`）、T-Box 受控扩展与护栏拦截、审计时间线；
  3. 点击「一键发布本体」→ 展示 C1–C3 零违例、OWL 导出与 Neo4j 图库实时节点；
  4. 切换**无 Key 学生账号**登录 `/chat` → 选择《计算机网络（第 8 版）》开启「同题对比纯大模型 (G0)」，直观对比先修支架、对比矩阵、页码溯源与认知子图；
  5. 学生在 `/quiz` 完成「班级待办测验」提交，在 `/analysis` 查看个人「提问档案」；
  6. 切回教师端 `/analysis` 与 `/teacher/students` → 展示班级薄弱预警一键跳回图谱定位，形成完整教学闭环。

#### 3.3 中期检查与答辩文档更新（03-08 ~ 03-21）
- 在 03-15 ~ 03-21 学校窗口提交《中期报告》与《中期检查记录表》（回填 Phase 2/3 全部已锁定的真实数据与系统截图）；
- 更新严重过时的 [03-DEFENSE-AND-QA-STRATEGY.md](03-DEFENSE-AND-QA-STRATEGY.md)（从 10-18 v1 口径升级为“第 8 版 + Palantir 三层方法论 + 双端原生融入 + 确定性/G0–G3 双层评测”口径）。

---

### Phase 4（Wave 5）｜论文三稿、质量双控与答辩（2027-03-22 ~ 05-03+，P1）

#### 4.1 论文七章骨架与数据落位
| 章节 | 核心内容 | 直接引用的实证资产 |
|---|---|---|
| 第 1 章 绪论 | 课程问答认知断层/概念混淆/静默漂移痛点、任务书目标、贡献总结 | 01 / 15 / 18 号 |
| 第 2 章 相关工作与理论基础 | ZPD 认知支架、GraphRAG、**Palantir Ontology 三层抽象方法论对照**、动态本体演进（含 [7]–[10] 外文核验文献） | 06 / 12 / 18 号 + 外文精读档案 |
| 第 3 章 双驱动受控动态本体构建 | 第 8 版五源语料与页校准、5+5 Schema + T-Box 受控扩展、Action Type 护栏与审计、OWL 2 DL + C1–C3/R1–R3 + Neo4j | **E1 / E2 / E3** |
| 第 4 章 本体引导的 GraphRAG 问答机制 | 动态概念索引、有向先修 DAG 认知支架、同位对比矩阵、`--exact-search` 确定性评测设计、BYOK 回退链 | **E6** + `13 / 25` 号 |
| 第 5 章 教师/学生双端系统设计与实现 | 原生融入架构（升级 5 页 + 新建 1 页）、权限隔离与课程桥接、核心模块与实机截图 | Phase 3 高清截图 + 19 号契约 |
| 第 6 章 多维消融实验与应用验证 | 检索层 M0–M5（确定性基线 + v2 增益）、生成层 G0–G3（四维指标 + 盲审 κ）、应用层 15–30 组班级学情实证 | **E4 / E5** + Phase 3 学情图表 |
| 第 7 章 总结与展望 | 工作总结、局限性（领域迁移/人工成本/多模态）与未来工作 | 全文收束 |

#### 4.2 三稿与双控节点
- **2027-04-11 前**：完成**论文初稿**（所有数据严格遵守 [06-FACTCHECK-AND-LITERATURE-REVIEW.md](06-FACTCHECK-AND-LITERATURE-REVIEW.md) 与 [04-TRACEABILITY-AUDIT.md](04-TRACEABILITY-AUDIT.md)，零虚构数字）；
- **2027-04-18 前**：按导师批注完成**论文二稿**，自测查重与 AIGC 检测；
- **2027-04-25 前**：完成**论文正稿定稿**与档案袋 9 项材料归档；确保**查重复制比 ≤ 20% 且疑似 AIGC 率 ≤ 20%**；
- **2027-05-03 后**：制作答辩 PPT（控制在 15–18 页，重点突出“问题→三层方法论→双层实验数字→应用闭环”），提前录制 3–5 分钟高清无卡顿演示视频作为现场实机演示的双保险，完成答辩。

---

## 四、风险登记簿与止损预案

| # | 风险 | 触发信号 | 影响 | 预案 / 止损动作 |
|---|---|---|---|---|
| **R1** | B4 教学大纲迟迟拿不到官方版 | 12-07 前仍未取得教务处原版 | 卡住 Phase 2 启动 | 先用本校培养方案/公开的谢希仁第 8 版标准教学大纲模板整理成 Markdown 放入 `00-教学大纲/` 跑通流程，后续拿到原版通过幂等入库一键替换 |
| **R2** | B5 模型限流/额度不足或 Judge 复判退化 | 30 题校准时词法回退率 > 10% 或频繁 429 | G0–G3 评测信度下降或跑批中断 | 脚本已内置 JSONL 断点续跑与并发节流；若某模型 Judge 遵循度差，允许「生成模型固定 + 更强模型做统一 Judge」，并在第 6 章如实披露 |
| **R3** | 盲审 Cohen's κ < 0.6 | 两位评审对弱先修/相关边界理解不一致 | 内在评测/人工校验信度不达标 | 先在 10 条样本上对齐判定细则（特别是 `PrerequisiteOf` 强/弱边界），记录仲裁规则后再重评 |
| **R4** | 真实学生试用人数不足 15 人 | 寒假后同学配合度有限 | Wave 4 应用层数据偏少 | 采用“5–10 名真实同学 + 10–20 组分层模拟（明确标注来源与分布）”的混合实证，在论文第 6 章如实说明样本构成 |
| **R5** | 答辩现场网络/API/端口故障 | 8000 端口冲突或外网 LLM 波动 | 演示中断 | 提前固定演示机环境、配置本地 Neo4j、准备 3–5 分钟高清实机录屏作为备用方案 |

---

## 五、立刻可执行的 72 小时行动检查表（2026-12-03 ~ 12-05）

- [ ] **1.（用户）** 创建并放入 `graduation-design/netqa_corpus/00-教学大纲/`（1 份第 8 版课程大纲）
- [ ] **2.（用户 / Agent 协作）** 创建并放入 `graduation-design/netqa_corpus/04-在线资源/`（3–5 篇 RFC/Wireshark Markdown 快照）
- [ ] **3.（用户）** 本机确认主力评测模型余额与限流，正式冻结 Model ID
- [ ] **4.（用户）** 跑 `dual_role_admin.py` 初始化真库教师账号 + 《计算机网络（第8版）》公共课，并在「模型设置」填入教师 Key
- [ ] **5.（用户）** 跑 `netqa_phase_c.py --preflight --with-gen-eval --user <教师账号>`，确认全项 `PASS`
- [ ] **6.（用户）** 用无 Key 学生账号实测 1 次 `/chat` 本体问答 + G0 双栏流式对比，截图留证并确认 `exp_netqa_qa_logs` 落库
- [ ] **7.（用户）** 跟进黄老师完成开题报告签字归档
- [ ] **8.（Agent）** 补齐 `backend/scripts/netqa_ontology_v2_run.py`（Phase 1 唯一剩余跑批脚本）并顺手清理 `16-PROGRESS-TRACKER.md` 与 `README.md` 的少量过期字段

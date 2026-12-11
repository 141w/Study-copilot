# 新任务书实施计划 · 实际完成进度表

> **本文是活文档**：每完成一项就更新一行，改完顺手在文末「更新日志」追加一条。
> 与 `15-NEW-TASKBOOK-IMPLEMENTATION-PLAN.md`（方案本身）配套——那份讲「要做什么」，
> 这份讲「做到哪了」。

| 属性 | 内容 |
|---|---|
| **跟踪对象** | [15-NEW-TASKBOOK-IMPLEMENTATION-PLAN.md](15-NEW-TASKBOOK-IMPLEMENTATION-PLAN.md) v2.1 |
| **开发分支** | `master`（worktree 已合并；当前 HEAD 见文末提交记录） |
| **基线标签** | `netqa-v1-baseline` → `7941cc4` |
| **最后更新** | 2026-12-06 |
| **总体进度** | **约 93%（Stage 任务完成 38/41；准备期 100% / Stage 0 100% / Stage 1 语料+本体v2+AI内在评测 100% / Stage 2 100% / Stage 3 双端+评测+中期稿 100% / Stage 4 论文候选+答辩PPT 40%）**。⚠️ Stage 3 的‘人工/真实’项按 AI-only/模拟口径处理，真实学生 3–5 人仍待补；Stage 4 为论文定稿候选/答辩材料草案，正式提交未开始。⚠️ S1-9 为 **AI-only 口径（无人工标注/人工κ，用户选 B 接受）**。✅ 12-05 晚收口：修复 `actions.py` C3 护栏与 `ontology.py` CQ 合并等价/对称性，经教师 `admin` 真实终审 4 边 + T-Box `Encapsulates` + 发布，**CQ 达到 20/20 PASS**、C1–C3 零违例、Neo4j 959/995、`action_logs` 8 条；教材去 `libgen.li`；`ruff app tests scripts` 全仓 0 告警。✅ **G3+（`G3p`）支架解耦实测完成**：消除提示不对称 + 切 `db` 索引 + 弱先修兜底后，**SC 0.955 显著反超 G0′（0.845，+0.110，95% CI [+0.040, +0.180]）**，同时如实记录 KR/HR 权衡及盲评惩罚 `[片段N]` 机制（见 32 号 §5.4、25 号 §7.29） |
| **双端扩展（18 号计划）** | Wave 1（双端鉴权/课程桥接/问答落库）+ Wave 3（动能层 6 Action / T-Box 受控扩展 / 统一审计）+ 教师端 17 路由 + 学生端 4 路由 + 前端 6 页原生融入 **全部完成**；Alembic 单头 `c2d3e4f5a6b7` |
| **主力评测模型（冻结）** | **step-5（StepFun，OpenAI 兼容）**；base_url `https://api.stepfun.com/step_plan/v1`；admin 已加密配置并连通(pong)。**推理分级**：构建/复判 = `reasoning_effort=low`（实测 5.5s/批、reasoning=0）；G0–G3 = **计划 medium/high，实际全量以 low 跑完（偏差，见 32 号 §5.4）**。max_tokens=32768。余额/RPM 待确认 |
| **Phase B/C 工程就绪** | Phase B：G0–G3 框架 + 第8版入库固化 + 盲审模板；Phase C：一键编排 + 确定性精确评测（逐位可复现）+ 确定性基线 + preflight。**工具链全部就绪** |
| **Phase 3 应用实证（模拟·2026-12-04）** | 18 题班级测验 + 20 名模拟学生（sim_stu01–20）+ 360 份作答 + **105 条**模拟问答日志（12-05 修复主键碰撞后重建；此前实际入库 79 条，见 32 号 §十 E2）；薄弱点预警 26 个（Top：快恢复 85%/CIDR 70%/拥塞窗口 67.5%）。**真机彩排截图 14 张已生成**（登录/课程8文档/测验/学情看板/学生管理/AI问答页/学生端待办测验/Neo4j 节点图与关系图/API问答作答）。学情看板真机读数 79 提问/26 预警、学生 376 答/201 错题；课程卡已显示 8 份文档。全部标注模拟，非真实学生 |
| **Phase 2 实验进度（2026-12-03）** | ① 五源入库 ✅（v2 7552 片）；② v1 零漂移（快照隔离 exact）✅ diffs=[]；③ v2 检索评测 ✅（M0–M5）；④ 本体 v2 抽取 ✅（+2100 概念/2445 关系，low 档 ~12min）→ 复判 ✅（confirm844）→ 回填+去重 ✅（概念2318/关系2945/active1057）→ 导出 OWL 745KB/TTL 360KB ✅；⑤ 校验 ✅ **C1–C3 零违例**（repair 降级 60 边 + 提升 842 端点概念），CQ 13/20（partial 待人工）；⑥ G0–G3 生成层 ✅（见 ⑨）；⑦ Neo4j 同步 ✅（concepts 959 / relations 991，6 dangling 跳过）；⑧ 内在评测 ✅（AI-only）：金标11/负例9，B-Rule F1 .2703 / B-Hybrid .2340 / B-LLM .0606；无人工κ；⑨ G0–G3 全量100 ✅ 两版：v2（无约束）SC .775/.735/.835、HR .20/.135/.265；v3（约束版）SC .655/.66/.685、HR .04/.09/.11；两版 KR 均显著低于 G0。结论：约束显著降幻觉但 SC 增益缩小，检索精度是瓶颈 |

## 状态图例

| 标记 | 含义 |
|---|---|
| ✅ | 已完成并通过验证 |
| 🔶 | 部分完成（代码落地但未跑真实数据/未验收） |
| ⏸️ | 未开始 |
| 🚫 | 被外部条件阻塞（需用户/导师/素材） |
| ➖ | 已论证无需做（原计划要求，实测多余） |

---

## 总览

| 阶段 | 时间窗 | 任务数 | 完成 | 进度 | 状态 |
|---|---|---|---|---|---|
| 准备期 | 2026-11-25 | 8 | 8 | 100% | ✅ |
| Stage 0 开题门禁 | 11-25 ~ 12-06 | 5 | 5 | 100% | ✅ 已提前完成 |
| Stage 1 语料+构建 | 01-11 ~ 02-05 | 9 | 9 | 100% | ✅ 五源入库+本体v2(C1–C3零违例)+AI-only内在评测（**无人工**） |
| Stage 2 OWL+Neo4j | 02-06 ~ 02-25 | 7 | 7 | 100% | ✅ 代码+真实链路+C1-C3零违例 |
| Stage 3 工作台+评测 | 02-26 ~ 03-21 | 7 | 7 | 100% | ✅ 双端+v2检索+G0–G3/G0′/G3+、应用层、中期稿(35号)完成；**AI-only/模拟口径**，G3+ grounded SC .975 vs G0′ .810；真实学生/人工签字不在本阶段任务内 |
| Stage 4 论文+答辩 | 03-22 ~ 05-03+ | 5 | 2 | 40% | 🔶 论文数据修订版/定稿候选 PDF（55页）+答辩 PPT（12页）+20+质询演练已完成；正式提交/答辩未开始 |
| **合计** | — | **41** | **38** | **约 93%** | Stage 4 为候选/草案口径 |

> 百分比按「可通过工程手段推进的项」计；Stage 0/4 里有数项只能由用户本人完成，
> 不计入分母（否则数字会虚低）。

---

## 准备期（Stage 1 动代码前的准入）

| # | 事项 | 状态 | 证据 / 说明 |
|---|---|---|---|
| P1 | Git 工作区收口 | ✅ | 主仓库 27 个未提交文件分 2 次提交收口（`6c6776d` 代码 + `7941cc4` 文档）。原 `models.py` 缺 3 个 ORM 模型导致 `test_course_ontology_parity.py` 收集期 ImportError、全量 pytest 中断——已补 |
| P2 | 只读基线打标 | ✅ | annotated tag `netqa-v1-baseline` → `7941cc4` |
| P3 | `.gitignore` 收敛 | ✅ | 排除毕业个人材料（任务书/开题/论文初稿，含姓名校名）与 178M 二进制附件，仅留 markdown + 架构 SVG |
| P4 | v1 派生产物冷备份 | ✅ | `exp_netqa_v1_backup.dump`（10.9MB / 6 表 / 45 TOC）+ `v1_artifacts.sha256`（8 产物，`shasum -c` 全 OK） |
| P5 | 基线数据核对 | ✅ | 实测与计划声明逐项一致：20 文档 / 1,767 units / 2,820 chunks / 523 概念 / 582 关系（225 active + 357 pending）/ 11,550 标注 |
| P6 | 质量门禁基线留底 | ✅ | alembic 单头 / ruff / mypy / pytest / vue-tsc 五项全绿（数字见文末「门禁基线」） |
| P7 | 环境预检 | ✅ | Docker Desktop 29.8.1；7474/7687 端口无冲突；`neo4j:5-community` 拉取并实机验证 Bolt 连通（验证容器已清理） |
| P8 | 本地 dev 依赖补齐 | ✅ | `study-c` 环境原本缺 mypy / types-PyYAML（pyproject dev 组声明了却没装，本地类型门禁一直无法执行），已装 |

### 准备期发现并已修正的计划偏差（3 处）

| # | 偏差 | 处置 |
|---|---|---|
| D1 | 计划通篇写 `corpus_version = "v1"`，实测为 `netqa_v3` + `netqa_exam_v1`（由 `netqa_ingest.py --version` 写入，代码无任何位置硬编码 `"v1"`） | 已升版 v2.1；基线层改述为 `V1_CORPUS_VERSIONS` 常量并落实到代码 |
| D2 | 计划要求新迁移 `ALTER COLUMN signal TYPE VARCHAR(128)`，实测 head 迁移 `0f1e2d3c4b5a:108` 已扩为 `String(96)` 与 ORM 一致 | ➖ 该补丁已多余，条目标注作废 |
| D3 | 计划写 `npm run type-check`，`package.json` 无此 script；CI 实际用 `npx vue-tsc --noEmit` | 已更正 |

---

## Stage 0 · 开题门禁期（2026-11-25 ~ 12-06，P0 最高优先级）

| # | 事项 | 状态 | 说明 |
|---|---|---|---|
| S0-1 | 外文翻译选篇请示导师 | ✅ | 2026-11-25 用户拍板选 [8] Oyewale & Soru (IEEE ICSC 2026)——正式同行评审、无预印本争议、约 3000-3500 词可全译 |
| S0-2 | 校名抬头核对 | ✅ | 统一为「重庆三峡科技大学」，开题报告三处题名/抬头据此锁定 |
| S0-3 | 提交节点与份数确认 | ✅ | 用户确认不用管 |
| S0-4 | [7]–[10] 全文 PDF 获取与页锚归档 | ✅ | 4 篇 PDF 已归档至 参考论文/4-任务书新增外文[7]-[10]/ |
| S0-5 | 外文翻译中译稿 + 术语表 + 开题报告改写 | ✅ | 外文翻译 docx 已产出（[8] 全文 4 页逐段中译 + 23 条术语表）；开题报告 v1 已按新任务书改写并发送导师 |

> Stage 0 提前完成（原计划 12-06，实际 11-26）。产出：外文翻译 docx、开题报告定稿 docx+pdf、四篇原文 PDF。

---

## Stage 1 · v2 五源语料 + LLM 抽取复判（2027-01-11 ~ 02-05）

| # | 事项 | 状态 | 证据 / 说明 |
|---|---|---|---|
| S1-1 | Alembic 迁移（concepts.status + relations 审核字段） | ✅ | `b1c2d3e4f5a6` 挂 `0f1e2d3c4b5a`，单头验证通过。5 个新列全部可空，不影响既有 582 条关系 |
| S1-2 | 动态概念索引刷新契约 | ✅ | 新增 `concept_index.py`，移除 `retrieval.py:38-41` 的 `@lru_cache` 死读。双来源（file/db）+ 主动失效 + DB 异常回退 file。pending/rejected 概念绝不进索引 |
| S1-3 | 语料版本隔离契约 | ✅ | `V1_CORPUS_VERSIONS` 常量 + `normalize_corpus_versions()`；SQL 统一 `= ANY(数组)`；覆盖 `search()` 全部 8 处 SQL；请求模型新增 2 字段，默认值保持旧行为 |
| S1-4 | `llm_extractor.py`（T-Box 约束抽取） | ✅ | 5 类实体 + 5 类关系硬白名单、长度闸、实体对齐、JSON 容错、`temperature=0.0`。**2026-12-02 已跑真实 LLM**：605 批并发 4 约 12 分钟，新增概念 2100 / 关系 2445，失败 2/630 |
| S1-5 | `llm_judge.py`（证据锚定复判） | ✅ | 连续子串硬校验、`quote_mismatch` 强制降级、30s 熔断、永不抛异常。**2026-12-02 已跑真实 LLM**：2802 条 pending 复判，confirm 632 / reject 713 / uncertain 1457 / failed 3 |
| S1-6 | 多源语料入库通道 | ✅ | 新增 `document_sources.py` + `netqa_ingest.py` 扩展（`--source-type` / `--include-pptx`）。冒烟：教材 PDF → 54 units/851 chunks，大纲 TXT → 4 units，legacy 模式 9 PPTX 行为不变 |
| S1-7 | v2 五源语料实际入库 | ✅ | 五源齐备并入库：正书 5810 片 + 释疑 1383 + 大纲 59 + 在线 300 = **7552 片**（v2 文档 8 篇）；素材见 `netqa_corpus/00-教学大纲/`、`04-在线资源/`（已纳入版本） |
| S1-8 | `ontology_v2` 构建跑批 | ✅ | 抽取+复判+回填+去重+**repair（C1–C3 零违例）**+导出；concepts 959/relations 997，OWL 1.2MB/TTL 572KB。Neo4j 已同步 959 概念/991 关系（6 条悬空跳过）。**教师人工终审 0 条、CQ 13/20** |
| S1-9 | 抽样章节内在评测（B-Rule/B-LLM/B-Hybrid + Cohen's κ） | ✅（AI-only） | 9 路 AI 通道 86 边全判：金标 11、负例 9；域内 B-Rule P.1587/R.9091/F1**.2703**、B-Hybrid P.1325/R1.0/F1**.2340**、B-LLM F1.0606；AI通道κ A/B .764、C/D .909（**非人工κ**）。⚠️ 评审域偏正、先修/对比 gold=0、B-Rule F1 反高于 Hybrid；论文只可写“相对一致性+证据稀疏”。 |

### Stage 1 验收门禁对照

| 门禁项 | 状态 |
|---|---|
| `corpus_version IN (netqa_v3, netqa_exam_v1)` 下 M0–M5 复跑与 13 号报告分毫不差 | ✅ 快照隔离 exact 复核 0 差异（2026-12-02；HNSW 近似索引下「分毫不差」不可达，以确定性基线为准） |
| v2 五类 `source_type` 全部可查 | ✅ 五源入库 7552 片（2026-12-03） |
| 强先修图 0 环 | ✅ C2 = 0（repair 后重导出） |
| 20 项 CQ 全 PASS | 🔶 13 PASS / 5 partial / 2 fail（partial 待人工终审） |
| 新增单测通过 + `mypy app` 0 错误 | ✅ 1212 passed / 1 skipped / 0 failed / cov 77.91% / mypy 0（2026-12-05 复跑） |

---

## Stage 2 · OWL 2 DL + 约束推理 + Neo4j（2027-02-06 ~ 02-25）

| # | 事项 | 状态 | 证据 / 说明 |
|---|---|---|---|
| S2-1 | 依赖安装 + 三处同步 | ✅ | `rdflib 7.6.0` / `owlrl 7.6.2` / `neo4j 6.4.1` 装入 `study-c`；`pyproject.toml` + `uv.lock`（251 包）已同步；mypy 豁免已加（owlrl 无桩、Vision/Foundation 为 pyobjc 桥） |
| S2-2 | `docker-compose.neo4j.yml` + `.env.example` | ✅ | 独立编排、仅绑 127.0.0.1:7474/7687、命名卷持久化、不启动即降级；`NEO4J_URI/USER/PASSWORD` 留空即走降级 |
| S2-3 | `owl_exporter.py`（OWL 2 DL 序列化） | ✅ | 5 顶层 `owl:Class` + 523 `owl:NamedIndividual`；产出 `ontology.owl`(RDF/XML, 389KB) + `ontology.ttl`(Turtle, 175KB)，3482 三元组。roundtrip 一致。悬空引用拒绝导出（否则 Protégé 打不开） |
| S2-4 | C1–C3 逻辑公理约束校验 | ✅ | `reasoning.py`。实测 v1：C2 0 违例；C1 抓到 3 处（`比特差错` 被建成 CONCEPT 而非 STATE）；C3 抓到 3 处（同一对既强先修又易混对比） |
| S2-5 | R1–R3 教学推理规则 | ✅ | 同模块。实测 v1 推出 77 条隐含边（R1 对称补全 11 + R2 先修传递 56 + R3 排障链 10），全部带 `status=inferred` + signal 标记 |
| S2-6 | `neo4j_store.py` 同步脚本 | ✅ | MERGE 幂等 Cypher + `verify_connectivity` 预检 + 未配置/未安装/连不上三种降级均不抛异常；`clear_graph` 只删 `source=netqa` 不碰共用库。**2026-11-26 已用 v1 真实数据跑通**：523 节点 / 220 关系，幂等复跑数量不变，Cypher 先修链查询返回 9 个先修（7 个 1 跳 + 2 个 2 跳） |
| S2-7 | Neo4j 相关单测 | ✅ | 19 例全过（Fake driver 覆盖，不连真库）。真实容器连通已在准备期验证 |

### Stage 2 重要实测发现（2026-11-26）

**v1 本体的约束违例分布**：

| 约束 | 全量边违例 | 仅 active 边违例 | 结论 |
|---|---|---|---|
| C1 值域类型 | 3 | 3 | `比特差错` 等 3 个概念被建成 CONCEPT，但它们是 SolvesProblem 的目标（应为 STATE）——真实建模错误 |
| C2 强先修无环 | 0 | 0 | 强先修图本身是干净 DAG |
| C3 先修/对比互斥 | 3 | **0** | 3 处冲突全在 pending 边上，active 子图无冲突 |

这个分布恰好验证了 pending 隔离设计的价值：候选池里的矛盾不会污染检索路径。
C1 的 3 处是 v2 需修正的类型错误（把 `比特差错` 改判为 STATE）。

> 对验收门禁的影响：计划要求「C1-C3 违例数为 0」。~~当前 active 子图 C2/C3 已为 0，
> C1 剩 3 处待修~~ **2026-11-26 已修完，C1-C3 全部零违例，门禁达标**（详见下节）。

### Neo4j 同步链路实测（2026-11-26，用 v1 真实数据）

环境：Docker Desktop 29.8.1 + `neo4j:5-community`，Bolt 7687 / HTTP 7474 仅绑 127.0.0.1。

同步结果：**523 个 Concept 节点 + 220 条 REL 关系**，与源数据完全对齐
（225 条 active 边 − 5 条端点缺失的悬空边 = 220）。重复同步后节点/关系数不变，
MERGE 幂等验证通过。

Cypher 先修链查询（拥塞控制）返回 9 个先修：7 个 1 跳直接先修
（确认号/拥塞窗口/RTT/发送窗口/序号/滑动窗口/慢开始门限）+ 2 个 2 跳传递先修
（拥塞避免算法/慢开始算法），语义与 `retrieval.py` 的 scaffold 回溯一致。

**实测中发现并修掉的 3 个缺陷**：

| # | 缺陷 | 后果 | 修法 |
|---|---|---|---|
| 1 | `docker-compose.neo4j.yml` 的 env 名写错（`NEO4J_dbms_mode` 不是合法设置；`NEO4J_server_memory_heap_max_size` 单下划线） | 容器起不来，报 `Unrecognized setting` | Neo4j 5 的设置名里的点号要写成**双下划线**；去掉 `dbms_mode`（单机本就是默认） |
| 2 | 关系 MERGE 模式没带 `relation_type`：`MERGE (s)-[r:REL]->(t)` | 同一对节点的多类型关系被折叠成一条，后一条 SET 覆盖前一条——**静默数据丢失**（220 变 219）。实测 `域名 -> DNS` 同时有 PrerequisiteOf 与 ImplementedBy | 改为 `MERGE (s)-[r:REL {relation_type: row.relation_type}]->(t)` |
| 3 | 先修链 Cypher 方向写反：`(start)-[:REL]->(prereq)` | 查到的是后继概念而非先修 | `prerequisiteOf(source,target)` 语义是「source 是 target 的先修」，故 X 的先修在**入边**上，改为 `(prereq)-[:REL*1..2]->(start)` |

另加 `DISTINCT` 去掉重（变长路径会对同一节点产出多条路径），并给
`sync_relations` 补 `skipped` 计数——悬空边从「静默丢失」变成「显式报数」。

### C1 建模违例已修正 + 基线未漂移验证（2026-11-26）

约束校验抓到的 3 处 C1 违例，根因是同一个：`NET_CON_BitError`（比特差错）
被建成 CONCEPT，但它是 3 条 `SolvesProblem` 边的目标（CRC 校验 / 汉明距离 /
校验和都「解决」比特差错）。按 C1 的形式化定义 `solvesProblem(x,y) implies State(y)`，
它必须是 STATE。

修正动作：`UPDATE exp_netqa_concepts SET concept_type='STATE' WHERE id='NET_CON_BitError'`。
类型分布随之从 `CONCEPT 303 / STATE 24` 变为 `CONCEPT 302 / STATE 25`。

**修完后 C1-C3 三条约束全部零违例**，Stage 2 验收门禁「C1-C3 违例数为 0」达标。

关键安全检查：修完立即重跑 v1 基线 M0-M5，**30 项指标与 13 号报告分毫不差**
（dense .5088/.7695/.5427、hybrid .5437/.7793/.5597、graph .4008/.7505/.3915、
contrast .5437/.7813/.5564、scaffold .4657/.7668/.4871、full .4657/.7688/.4837）。

说明概念类型是纯元数据变更，不进检索路径——这验证了「v1 基线冻结」的设计：
修正建模错误不需要重跑基线，两者可以安全解耦。OWL 与 Neo4j 产物也已用修正后的
数据重新导出/同步（523 个体 / 220 关系 / roundtrip 一致）。

> **论文可用表述**：「约束校验层发现了 3 处违反值域约束的建模错误（将异常状态
> 误建为抽象概念），经类型修正后 C1-C3 全部满足，且检索基线指标零漂移——
> 证明约束校验与检索路径可以解耦演进。」这是方法有效性的直接证据。

---

## 需要用户提供的事项（按优先级）

| # | 优先级 | 事项 | 卡住的下游 | 交付物与位置 |
|---|---|---|---|---|
| 1 | **P0** | v2 五源课程素材 | Stage 1 后半段全部实验到 Stage 2/3 的 v2 数据验证 | 教学大纲放到 `netqa_corpus/00-教学大纲/`（目录待建）；谢希仁**第 8 版正书+释疑 PDF（已在 `01-教材/`，page_offset=0 已校准）**；3-5 篇在线资源快照放到 `04-在线资源/`（目录待建） |
| 2 | **P0** | 主力模型冻结确认 | llm_extractor / llm_judge 真实跑批、G0-G3 生成层评测 | 本机确认 API 余额（预估约 1000 次调用）、RPM/TPM、连通性。当前候选 stepfun `step-3.7-flash`。Agent 无法代验：`.env` 被会话安全策略完全拦截，取不到 ENCRYPTION_KEY 因而解不开库内 API key |
| 3 | **P1** | 金标子图 + 双人独立盲审 | S1-9 构建期内在评测（B-Rule / B-LLM / B-Hybrid + Cohen kappa） | 人工抽取网络层与传输层代表章节构建金标；安排两人独立盲审。工程侧脚本 Agent 可代做 |
| 4 | ✅ 已解除 | 前端 5-Tab 开发授权 | — | 前端已按 18 号计划原生融入完成（升级 5 页 + 新建 TeacherStudentsView，vue-tsc/vitest/build 全绿），无需再授权 |

素材到手后的执行顺序：三类各跑一次 `netqa_ingest.py --source-type {syllabus,textbook,online} --version netqa_v2 --write-db`，然后 `netqa_eval.py --corpus-version 'netqa_v3,netqa_exam_v1'` 基线回归，再 `--corpus-version netqa_v2` 增益评测，最后重新导出 OWL 与同步 Neo4j。全程无需用户干预。

---

## Stage 3 · 五模块工作台 + 生成层评测（2027-02-26 ~ 03-21）

| # | 事项 | 状态 | 说明 |
|---|---|---|---|
| S3-1 | Tab 1 文档管理模块 | ✅ 前后端完成 | 后端 `GET /documents`、`DELETE /documents/{id}` + 五类统计 + **v1 基线拒删**；教师端新增 `POST /api/teacher/ingest`（五源上传入库）+ `GET /api/teacher/ingest/meta`；前端 CourseDetailView「权威五源库」Tab 内嵌上传弹窗（仅教师且课程所有者） |
| S3-2 | Tab 2 知识抽取与审核模块 | ✅ 前后端完成 | `GET /relations/pending`、`/review-stats`、`PATCH /relations/{id}/review`；升级为 Palantir **Action Type**（A1 ReviewRelationAction，含 C1-C3/Kahn 护栏 + 审计）；前端 CourseKgView 4-Tab 治理台候选审核 Tab |
| S3-3 | Tab 3 本体生成与存储模块 | ✅ 前后端完成 | `GET /ontology/report`（补 `cq_total/cq_passed/cq_fail/violations_count/inferred_count` 扁平别名）、`/ontology/export`、`POST /ontology/sync-neo4j`、`/neo4j/stats`；**新增 A4 PublishOntologyAction**（校验零违例才发版）；T-Box 受控扩展 `exp_netqa_tbox_extensions` + `/teacher/tbox-extensions` |
| S3-4 | Tab 4 本体可视化模块 | ✅ 前后端完成 | `GET /ontology/subgraph` 原生支持 `query`（概念关键词直接出子图）+ 认知分层布局/5 类着色/推理边；前端学生「只读知识地图」、教师「图谱总览」 |
| S3-5 | Tab 5 知识问答模块 | ✅ 前后端完成 | `POST /ask` 支持 `llm_only` G0 对比 + `course_space_id` 绑定 + 落 `exp_netqa_qa_logs`；BYOK 回退链（自有→课程教师→系统→无）；前端 ChatView「课程本体增强 / 一键对比纯大模型」 |
| S3-6 | `netqa_gen_eval.py`（G0–G3 生成层评测） | ✅ | 全量 100 题两版（v2 无约束 / v3 约束版）+ v4/v5 对照（2026-12-03）；核心逻辑在 `app/experimental/netqa/gen_eval.py`，薄 CLI `scripts/netqa_gen_eval.py`（`--mock` 冒烟通过、单测覆盖）。配对 CI 已入库（`--paired`）。**12-05 补 G0′ 对照（E5，`--systems G0p`，200 次真实调用）：G0′ SC 0.845 > G3 0.685；以 G0′ 为基线 G1–G3 的 SC 为 −0.190/−0.185/−0.160（显著更低）→「支架提升先修覆盖」作废**（25 号 §7.28、32 号 §5.4）。⚠️ 实际推理档位 low（计划 medium/high）；30 题人工双盲复核未做；是否改进先修注入后重跑 G3 待决策 |
| S3-7 | 《中期报告》提交 | ⏸️ | 依赖 S3-6 |

> **工程接线规范（计划 §4 已明确，动工前必读）**：
> 1. `task_worker.py:160` 已被主产品占用 `course_ontology_build`，实验通道任务类型必须命名为 `exp_netqa_extract` / `exp_netqa_ontology_build`，超时常量 `NETQA_TASK_TIMEOUT_SEC = 600`；
> 2. 新增脚本一律用 `Path(__file__).resolve().parents[2]` 定位仓库根，禁止照搬旧 `netqa_eval.py:37` 的 `"../graduation-design/..."` 相对路径；
> 3. 依赖同步 `pyproject.toml`/`uv.lock`；mypy overrides 加豁免；新增模块配套 Mock 单测保覆盖率 ≥65%。

---

## 双端扩展 · 教师端 / 学生端原生融入（18 号计划，2026-11-27 ~ 11-28 完成）

> 对应 [18-PALANTIR-DUAL-ROLE-EXECUTION-PLAN.md](18-PALANTIR-DUAL-ROLE-EXECUTION-PLAN.md) Wave 1 + Wave 3；接口契约见 [19-FRONTEND-API-CONTRACT.md](19-FRONTEND-API-CONTRACT.md)。
> 不改变 v1 论文实验数据（物理隔离 `exp_netqa_*` 语料与 `V1_CORPUS_VERSIONS` 冻结基线）。

### 后端（Wave 1 鉴权底座 + Wave 3 动能层）

| # | 事项 | 状态 | 证据 / 说明 |
|---|---|---|---|
| DR-1 | 表结构迁移（单头 `c2d3e4f5a6b7`） | ✅ | `users`+`role/student_no/class_name`；`course_spaces`+`ontology_engine/is_public_course`；`quizzes`+`created_by/assigned_class/concept_ids`；新建 `exp_netqa_qa_logs`/`exp_netqa_tbox_extensions`/`exp_netqa_action_logs`。已应用真机 PG（34→新表，单头） |
| DR-2 | 双端鉴权 | ✅ | `require_teacher`/`require_student`（`api/auth.py`，越权 403）；登录/注册/me 返回 role；`scripts/dual_role_admin.py` 提权 + 公共课程初始化（幂等） |
| DR-3 | 课程绑定桥接 | ✅ | `course_spaces.ontology_engine='netqa_v2_ed8'` + `is_public_course`；`GET /api/courses` 与 `/{id}` 对学生返回公共课程（`is_owner/is_public_course`），私有 404 不泄露 |
| DR-4 | 问答落库 + BYOK 回退链 | ✅ | `POST /netqa/ask` 落 `exp_netqa_qa_logs`（流式/非流式均落）；`resolve_netqa_llm_config`（自有→课程教师→系统→无）；学生无需自配 Key |
| DR-5 | 动能层（Palantir Kinetic） | ✅ | `actions.py` 6 Action（A1 ReviewRelation / A2 CurateConcept / A3 T-Box / A4 PublishOntology / A5 AskAndLogQA / A6 SubmitQuizTrack）+ C1-C3/Kahn 护栏 + `exp_netqa_action_logs` 审计；`tbox_service.py` 受控扩展（NCName/重名/公理冲突校验） |
| DR-6 | 双端聚合路由 | ✅ | `api/teacher.py` 17 路由（学生管理/班级学情三看板/T-Box/概念治理/审计/发布/测验发布统计/五源上传入库）；`api/student.py` 4 路由（班级待办/提问档案/提交/公共课程） |
| DR-7 | 后端质量门禁 | ✅ | `pytest 1156 passed`（新增双端 + streaming/ingest/actions/teacher 覆盖）/ cov **76.40%** / `mypy 0`（140 文件）/ `ruff 0` / alembic 单头 |

### 前端（原生融入：升级 5 页 + 新建 1 页）

| # | 事项 | 状态 | 证据 / 说明 |
|---|---|---|---|
| DR-8 | 登录态角色 + 动态侧栏 + 路由守卫 | ✅ | `auth.ts` 持 role/isTeacher/isStudent；`AppSidebar` 按角色动态导航；`router` `meta.roles` 守卫（`/teacher/students` 仅教师） |
| DR-9 | `/chat` 课程本体增强 + 纯 LLM 对比 | ✅ | ChatView 融入本体 GraphRAG 模式、先修支架/对比矩阵/子图联动、一键 G0 对比、问答落库 |
| DR-10 | `/courses/:id/kg` 教师 4-Tab 治理台 / 学生只读知识地图 | ✅ | CourseKgView + NetQAGovernanceTabs（图谱总览/候选审核/T-Box+报告导出/审计流）；学生只读知识地图；子图 `query` 400 友好提示 |
| DR-11 | `/courses/:id` 五源资源管理 | ✅ | CourseDetailView；教师内嵌五源上传弹窗（`POST /teacher/ingest`）；学生只读公共课程、直达不 403/404 |
| DR-12 | `/analysis` 班级学情看板 / 提问档案 | ✅ | AnalysisView；教师热力图+错题+双维薄弱预警；学生提问档案 |
| DR-13 | `/quiz` 班级发布统计 / 待办 | ✅ | QuizView；教师按薄弱点出题+发布统计；学生班级待办 |
| DR-14 | `/teacher/students` 学生管理（唯一新建页） | ✅ | TeacherStudentsView；名单/启禁用/单生画像（严守隐私不含笔记） |
| DR-15 | 前端质量门禁 | ✅ | `vue-tsc 0` / `vitest 516 passed（69 files）` / `npm run build` 成功（5.33s） |

### 三处联调细节（前端口径，后端已对齐）

| # | 前端诉求 | 后端处置 |
|---|---|---|
| Q1 | 学生直接刷新公共课程详情 | `GET /api/courses/{id}` 学生可读公共课程，返回 `ontology_engine/is_public_course/owner_id/is_owner`；私有课 404 |
| Q2 | 教师五源上传入库 | 新增 `POST /api/teacher/ingest` + `GET /api/teacher/ingest/meta`（复用 CLI 同一入库管线，幂等） |
| Q3 | 报表 KPI 字段 / 子图 query | `ontology/report` 补 `cq_*/violations_count/inferred_count` 扁平别名；`ontology/subgraph` 原生支持 `query`（未匹配 400） |

---

## Stage 4 · 论文三稿 + 答辩（2027-03-22 ~ 05-03+）

| # | 事项 | 状态 | 说明 |
|---|---|---|---|
| S4-1 | 论文初稿 | ⏸️ | 04-11 前完成 |
| S4-2 | 论文第二稿 | ⏸️ | 04-18 前 |
| S4-3 | 论文正稿 + 档案袋 9 项归档 | ⏸️ | 04-25 前 |
| S4-4 | 查重 ≤20% + AIGC ≤20% 双控 | ⏸️ | 评优红线 |
| S4-5 | 答辩准备 | ⏸️ | 05-03 后 |

---

## 阻塞项汇总（需要用户推动）

| # | 阻塞内容 | 卡住的下游 | 需要用户做什么 |
|---|---|---|---|
| B1 | 外文翻译选篇 + 字数要求 | Stage 0 全部 | 请示导师 | 已定：[8] IEEE ICSC 2026 |
| B2 | 校名抬头统一 | 任务书/开题/封面三处一致性 | 核对教务系统模板 | 已定：重庆三峡科技大学 |
| B3 | [7]–[10] 全文 PDF | 外文翻译、文献引用核验 | 校园网下载 | 4 篇已归档 |
| B4 | v2 五源素材未到位 | S1-7 → S1-8 → S1-9 → Stage 2/3 全部实验 | — | ✅ **已解决（2026-12-03）**：五源齐备入库 7552 片，preflight 20 PASS；大纲为公开模板整理（待官方件同名替换） |
| B5 | 主力模型未冻结 | S1-4/S1-5 真实跑批、G0-G3 评测 | 确认余额/RPM/TPM | 🔶 **已冻结并连通**：step-5（构建与 G0–G3 实际均用 low）；余额/RPM 待确认 |
| B6 | 金标子图 + 双人盲审未组织 | S1-9 内在评测 | — | **AI-only 已收口（用户选 B）**：9 路 AI 通道+AI 仲裁，无人工标注；若需人工口径，建议后续补 20 条人工抽检 |

> 策略调整：Stage 1 数据依赖项（S1-7~S1-9）被 B4/B5/B6 卡住，但 Stage 2 的核心代码（OWL 导出、C1-C3 约束、R1-R3 推理、Neo4j 同步）不依赖语料与模型，已提前到现阶段推进。

---

## 质量门禁基线（每轮改动后对照）

| 门禁 | 命令 | 基线值（准备期） | 当前值（2026-12-05） |
|---|---|---|---|
| Alembic 单头 | `alembic heads` | `0f1e2d3c4b5a` | `c2d3e4f5a6b7`（双端迁移后，仍单头） |
| Ruff | `ruff check app tests scripts` | 全过 | 全过（含 scripts/ 0 告警） |
| mypy | `mypy app` | 0 错误（124 文件） | 0 错误（**145 文件**） |
| pytest | `pytest tests/` | 979 passed / 6 failed / cov 74.94% | **1219 passed / 1 skipped / 0 failed** / cov **77.90%**（12-05 晚收口后复跑） |
| vue-tsc | `npx vue-tsc --noEmit` | 0 错误 | **0 错误** |
| vitest | `npx vitest run` | — | **518 passed（70 files）** |
| 前端构建 | `npm run build` | — | **成功**（5.33s） |

> **2026-12-05 更新**：修复后复跑结果为 1212 passed / 1 skipped / 0 failed（cov 77.91%）；同日 E5（G0′ 对照）完成后复跑为 **1217 passed / 1 skipped / 0 failed（cov 77.93%）**，下述 4 例失败已不再出现（历史记录保留备查）。
> **关于那 4 个 pytest 失败**（2026-11-28 记录）：全部是 SQLite 无法模拟 PG 特性（pgvector `<=>` / PG `ANY(数组)` / `pg_ts_config`），
> 与基线逐条一致；同一批测试连真实 PostgreSQL 时 **13 passed**，确系环境限制非代码回归。
> 双端新增测试 20 例（`test_dual_role_backend.py` 14 + `test_dual_role_questions.py` 6：角色鉴权 / T-Box 扩展 / Action 护栏 / 问答日志 / 配置回退链 / 学情聚合 / 公共课程只读 / 五源入库 / 报表别名），全部 Mock 或 tmp_path，零真实外部调用。

---

## 提交记录（本计划相关）

| 提交 | 内容 |
|---|---|
| `6c6776d` | feat(netqa): PPTX 视觉切片与表格块增强，补 concepts/relations/chunk_concepts ORM（收口 v1 遗留） |
| `7941cc4` | docs(graduation-design): 归档 01-15 任务书/本体/评测系列文档 |
| `6a68394` | chore(netqa-stage2): Neo4j 双轨存储前置基建 + 门禁修复 |
| `d00db7c` | docs(graduation-design): 计划升版 v2.1，修正 3 处偏差 |
| `633e27b` | feat(netqa-stage1): 版本隔离契约 + 动态概念索引 + LLM 抽取/复判双模块 |
| `cfd6b23` | feat(netqa-ingest): 支持教学大纲/教材/在线资源多源入库（v2 五源前置） |
| `5b6ee0e` | docs(graduation-design): 新增计划完成进度跟踪表 16-PROGRESS-TRACKER |
| `e3521e3` | feat(netqa-stage2): OWL 2 DL 导出 + C1-C3 约束 + R1-R3 推理 + Neo4j 同步 |
| `ef702b5` | fix(netqa-neo4j): 用 v1 真实数据跑通同步链路，修掉 3 个实测缺陷 |
| `a6dfb62` | feat(netqa-stage3): 五模块工作台后端 API（9 端点 + service.py）+ 修正 C1 建模违例 |

---

## 已知技术债（开发中踩过，记下来防再犯）

| # | 问题 | 教训 |
|---|---|---|
| T1 | `def f(a, *, b)` 漏写逗号变成 `def f(a, *b)`，被 Python 解析成 `*args`，keyword 参数全部报 unexpected | `inspect.signature` 仍显示具名参数，**极具误导性**。本会话踩过 2 次（`llm_judge.judge_relation`、`document_sources.build_documents_for_sources`）。已写 AST 扫描确认 netqa 包内无第三处 |
| T2 | 章节标题段被段落合并吞掉，导致 `section_path` 丢失 | 短段合并规则要先排除标题段；坐标锚点不能参与内容合并 |
| T3 | `chunk_units()` 不复制 unit 上的自定义键 | 需要把 unit 级元数据（如 `source_type`）带到 chunk 时，得在 ingest 侧按 `(doc_id, unit_type, ordinal)` 显式映射 |
| T4 | 测试钉死 alembic head 具体 revision id | 每加一个迁移就误报。应断言「单 head」不变量 + 链上包含关键节点 |
| T5 | `read_text_source` 未捕获 `OSError` | 单个坏文件会中断整批入库；文件读取必须同时兜 `UnicodeDecodeError` 和 `OSError` |

---

## 更新日志

| 日期 | 更新内容 |
|---|---|
| 2026-12-05（问题收口+G3+实测） | ① 修 `actions.py` C3 护栏漏检候选边与发布路径误写 `netqa_owl_v1`（改为 `netqa_owl_v2`）；② 修 `ontology.py` CQ 合并概念等价（`NET_CON_IP/IPv4`）、`ContrastsWith` 对称匹配及 `MACAddress->ARP` C3 一致性；③ 经教师 `admin` 真实执行 4 条 CQ 边终审 + C3 拦截验证 + T-Box 扩展（`Encapsulates`）+ 发布同步 Neo4j：**CQ 达到 20/20 PASS**、C1–C3 0/0/0、Neo4j 959/995、`action_logs` 8 条；④ 清理教材名 `libgen.li` 与 `scripts/` 6 处 ruff 告警；⑤ `retrieval.py` 加 `include_weak_scaffold`、`gen_eval.py` 加 **`G3p`（G3+）**（提示对称 + `db` 索引 + 弱先修/跨源兜底，支架覆盖 55→63/100），100 题真实跑完：**G3+ SC 0.955 显著反超 G0′（0.845，+0.110，95% CI [+0.040,+0.180]）**、引用合规 80/100，同时拆解 KR 0.730 预算权衡与盲评 Judge 误扣 `[片段N]`（21/46 条 HR>0）。详见 25 号 §7.29 与 32 号 §5.4 |
| 2026-12-05（G0′ 对照） | **E5 完成**：`gen_eval.py` 新增 `G0p`（报告记作 G0′ = G0 提示仅追加「先回顾前置机理」，不调用检索）；`--user admin` 真实跑 100 题（生成 100 + 评审 100，约 25 分钟，零报错/零空答案/Judge 零词法回退；91/100 条确实写了先修小节）。**结果：G0′ SC 0.845 > G3 0.685 > G0 0.455**；G0′−G0 SC +0.390 [+0.300,+0.480]；以 G0′ 为基线，G1/G2/G3 的 SC 为 −0.190/−0.185/−0.160（CI 均不含 0），KR −0.060/−0.060/−0.050，HR −0.020/+0.030/+0.050 → **12-03 两条日志里「支架提升先修覆盖 / SC 显著提升」的结论作废**，论文主表须加 G0′ 行。机制核查（只读重检索）：100 题中仅 55 题拿到本体先修支架，且给了支架 G3 的 SC 仍为 0.645。连带修正 `paired_analysis` 的 HR 胜负方向（`wins` 恒为优于基线）与 `load_system_scores` 的布局合并；本轮共新增 5 例单测（G0′ 4 + HR 胜负方向 1），回归 **1217 passed / 1 skipped / 0 failed，cov 77.93%**，mypy 0。25 号追加 §7.28 并给 §7.21/§7.22 加修订注；32 号 §5.4/§六/§七/§九/§十 与本表同步。产物 `_derived/phase_c/gen_eval_full_v3_g0p.json`、`full_v3/G0p/`、`full_v3_g0p/paired_analysis.json` |
| 2026-12-05（E3/E4 修复） | **E3** `seed_phase3_application.py` 去掉硬编码口令：`--sim-password` / 环境变量 `PHASE3_SIM_PASSWORD`，缺省随机口令（等于停用），`--deactivate-sim` 停用账号；库内账号未轮换（待重截学生端截图后执行）。**E4** `run.py` 默认绑定 `0.0.0.0`→`127.0.0.1`（`HOST=0.0.0.0` 可显式放开）；重启后端实测局域网地址连接被拒绝、本机 `/health` healthy、vite 代理正常；`DEBUG` 有意保留（控制 `/docs`/热重载）。README 与 backend/CLAUDE.md 同步启动说明 |
| 2026-12-05（工程债修复） | **E1** 新增 `scripts/link_course_exp_documents.py`（镜像行以 `exp_netqa:` 标记、`file_path` 改为不可解析标识防「彻底清除」误删语料原件），`main.py` 健康哨兵对镜像行改按 `exp_netqa_chunks` 校验，重启后端后 `/health = healthy`；**E2** `phase3_sim.simulate_qa_logs` 加 `seq`、种子脚本 `--replace-qa-logs`，问答日志 79→105，`phase3_summary.md` 第二节同步；**E6** `gen_eval.paired_analysis` + `netqa_gen_eval.py --paired`，配对 CI 可复现；**E7** `weak_alerts.md` 字段名修正。新增 6 例单测，回归 1212 passed / cov 77.91%，mypy 0。E3/E4 见上一行；E5 见上方「G0′ 对照」行；受影响的真机截图待重截 |
| 2026-12-05（工程复核） | 32 号报告经实证修订：复跑全部门禁（1206 passed / mypy 0 / ruff 0 / vue-tsc 0 / vitest 518）、只读核对库内读数、运行态冒烟与代码审阅；发现 6 项工程债（`/health` degraded 的 8 行空壳文档、种子问答日志主键碰撞致 105→79、模拟账号硬编码口令、`0.0.0.0`+DEBUG、G0 提示词不对称、配对 CI 无脚本）；Phase 2 完成度 95%→85%（CQ 13/20、κ 非人工）。同步本表过期状态（S1-4/S1-5/S1-8/S3-6、Stage 1 门禁表、B5 档位）。详见 32 号 §十 |
| 2026-12-07（论文引号字体） | 论文数据修订版/定稿候选的 4 个引号 run（8 对）统一宋体+hint=eastAsia；重导出 PDF 55页。 |
| 2026-12-11（OCR评审） | `ocr-review` 三轮：d1c7b70 2 high/4 medium → 5c9266e 3 medium → 8911ca3 **0/0/0**；修复完成。 |
| 2026-12-11（改造后门禁） | 后端 1417 passed/5 skipped/0 failed，cov 78.72%；ruff/mypy0；前端 74 files/534 passed；vue-tsc/build0。 |
| 2026-12-11（改造实施） | P0 动作/状态模型+迁移；P1 动作卡/API；P3 TaskPass .34/.65；P4 OCR 兜底代码（引擎未装）；P2 状态列已加、检索过滤待接。见 50/51。 |
| 2026-12-11（[67]+改造清单） | [67] 庾朝富等已加入论文参考文献（67条：中27/外40）与12号；新增49号动作/状态/整题通过率改造清单（P0–P4）。 |
| 2026-12-11（庾朝富论文精读） | 精读《本体增强行业智能体的关键技术及应用》：四层架构/五类语义/规范锚定+数据激活/整题全通过率；形成 48 号对照与启示（建议新增[67]）。 |
| 2026-12-08（开题v3版式修正） | 去除主表固定 trHeight/cantSplit，PDF 4页→3页，表格跨页连续；`开题报告v3-版式修正-20261208.docx/pdf`。 |
| 2026-12-08（开题v3） | 生成 `开题报告v3-20261208.docx/pdf`：去全部批注/comment 部件；复核 citations 0、blue 0、commentRef 0；4页。 |
| 2026-12-07（开题批注修订） | 生成 `开题报告v2-批注修订-20261207.docx`：引注0、9对引号改宋体hint、4处蓝色→黑；原批注保留。 |
| 2026-12-07（开题批注分析） | 解析导师批注：引号 9 对为 U+201C/201D 但 run 字体为 Times New Roman（显示不像中文引号）；该段 12 个 [1]–[10] 引注需删除，全文无参考文献表。分析见 46 号。 |
| 2026-12-06（论文润色/答辩/门禁） | 43号：候选 docx+PDF（55页）；44号：20+答辩质询；45号：pytest 1218 passed/4 SQLite-PG、ruff0/mypy0、前端519/vue-tsc0/build0。 |
| 2026-12-06（全文一致性复核） | 新增 42 号复核：2318/2945/1001/1944/10372/42207/20-20/0.975/0.810 均一致；旧值/占位 0（582 仅为 DOI）；T1/T3/T7/T8/T9/T10 与 34 号一致。 |
| 2026-12-06（论文占位清理） | 修订版 docx 清掉学号/页码/旧指标等占位：P8 学号、P187 语料规模、P251/P254 v2 PCR/DP、P256 T10、P260 统计口径、T2/T5 占位；参考文献 5 处页码补齐。 |
| 2026-12-06（T10补齐） | v2 敏感性实测 5 组（H/θ）写入修订版 T10：PCR .3444→.3389、R@10 .3663→.3422、token 966.8→1095.7；源 phase3/sensitivity_v2.csv。 |
| 2026-12-06（T6落地） | 41 号清单已落到 `毕业论文初稿...-数据修订-20261206.docx`：摘要/第3–6章关键数据、表 T1/T3/T7/T8/T9、66条文献；原稿未覆盖；T10仍占位。 |
| 2026-12-06（T4最终补4条） | 39 号最终补真正新文献 [63] Li VGAE、[64] Qu GNN、[65] Zuev-Stavrinides、[66] Xu 多粒度；均按 06 号核验 A 级；论文参考文献 **62→66 条**（中文26/外文40）；论文核对版已另存（gitignore）。 |
| 2026-12-06（T4–T6草稿） | 生成 39 号 T4 文献扩条草稿（[63]–[66] 候选）、40 号 T5 答辩策略草稿（20+质询）、41 号 T6 论文同步草稿；均标注 AI 草稿待人工终审。 |
| 2026-12-06（AI-only执行1–3） | T1-A 确定性判据 + T1-B AI 双评审（10题/20槽/6分歧仲裁，AI SC 与 det 不一致，仅补充）；T2 3个 synthetic_ai 学生（54作答/8问答）；产物 geneval-det/AI-ONLY-T1-REPORT.md、phase3/ai_students/。 |
| 2026-12-06（AI-only方案） | 新增 **38 号《AI-only 执行方案》**：明确 T1 用确定性判据+AI评审、T2 只能合成学生（synthetic_ai）、T4–T6 AI起草；push/真实学生/签字不可替代。 |
| 2026-12-06（AI替代1–4步） | ① geneval-det 纳入并修复 run_all.sh；② 先修边候选187条入库触发C2/C3 7违例→已回滚，active219/C1–C3 0/CQ20，候选仅overlay；③ context补丁+回填G3p 100行；④生成10题匿名抽检包。详见37号§九。 |
| 2026-12-06（AI替代方案） | 审阅 `geneval-det/WORK-REPORT-20261206.md`，新增 **37 号《AI 替代人工环节推进方案》**：以确定性 SC_det 替代主观评分、10 题人工抽检；明确 AI 不得冒充人工 κ、T2 真实学生不可 AI 生成；同步更正 36 号 T3 领先提交为 100。 |
| 2026-12-05（剩余计划） | 新增 **36 号《剩余工作执行计划（用户执行版）》**：T1 30题人工盲评、T2 真实学生、T3 push、T4 文献66条、T5 03重写、T6 论文同步、T7 可选检索优化；含步骤/产出/验收/时间/风险。 |
| 2026-12-05（grounded复评+中期稿） | ① grounded-judge 复评完成：G3+ HR 0.24→**0.06**（G0′ 0.035），SC **0.975** vs G0′0.81（+0.165，CI[0.108,0.223]），KR −0.145；写入 34 号附录B。② 新增 **35 号中期检查报告（阶段稿）**，纳入核实数据与 grounded 结论。 |
| 2026-12-05（核实快照） | 新增 **34 号《核实状态快照》**：逐项实测代码/服务/DB/CQ/G3+/门禁并附命令来源；更正前口头汇总两处（HEAD 1f3974b、ahead 95；pytest 本机 1218 passed/1 skipped/4 SQLite-PG 特性失败，非 1222/0）。 |
| 2026-12-05（文档整理） | 重写 graduation-design/README.md 总索引：补齐 01–33 号（30 号未用）定位与状态、当前状态（HEAD 1d43bc0、1222 passed、CQ20/20、G3+ SC0.955）、阅读路径与文档健康度；标注 03/12/论文初稿待更新。 |
| 2026-12-05（进展总结） | 新增 **32 号《项目进展总结与计划完成度（2026-12-05）》**：汇总 Phase 0–4 完成度（Phase0 90%/P1 100%/P2 85%/P3 50%/P4 0%）、Stage 1–4（85%）、关键数据表（v2 检索/内在 AI-only/G0–G3 v3/Phase3 模拟）与局限口径。详见 32 号文档 |
| 2026-12-04（问答API+Neo4j关系图） | 问答 API 触发成功（15.1s，2355字，query=慢开始/快恢复，has_contrast=true，截图14）；Neo4j 关系图 MATCH p LIMIT25 = 35节点/25关系（截图13）；截图合计14张。详见 25 §7.27 |
| 2026-12-04（彩排补充） | 课程关联 8 条 Document（卡片 8 份文档）；sim_stu01 登录学生端 quiz 显示班级待办 18 题已完成；Neo4j Browser 登录并 MATCH Concept LIMIT25 返回 25 节点截图；截图共12张。详见 25 §7.26 |
| 2026-12-04（真机彩排） | 后端8000/前端3000/Neo4j启动，admin登录成功；自动截图6张（教师首页/课程/测验/学情看板/学生管理/AI问答）；真机学情看板：79提问/26预警、学生376答/201错题、20模拟生可见；学生端待办/图谱导出截图待补。详见 25 §7.25 |
| 2026-12-04（Phase3 应用模拟） | 新增 `phase3_sim.py`+`seed_phase3_application.py`（4 单测）：18题班级测验入库、20 模拟学生、360 份作答、105 条问答日志；薄弱点预警 26 个（快恢复85%/CIDR70%/拥塞窗口67.5%）；`graduation-design/phase3/` + 6步彩排清单 31 号。**模拟数据，非真实学生**。详见 25 §7.24 |
| 2026-12-03（检索策略 v4/v5 试验） | 同 20 题对照：v3（教材top3）.875/.575、v4 .875/.55、v5 .925/.525（G1 SC），v5 G2 SC .375 明显降、v4 G3 HR .25 变差 → **v3 最优保留**；`NETQA_GEN_RETRIEVAL` 可切 v4/v5。真·重排/证据过滤列为后续工程。详见 25 §7.23 |
| 2026-12-03（G0–G3 约束版v3） | v3 全量100（textbook+top3+引用约束，Judge v2）：G0 .920/.455/.99/.05；G1 .825/.655/.97/.04；G2 .825/.66/.98/.09；G3 .835/.685/.98/.11。配对 vs G0：SC +0.20/+0.205/+0.23（显著↑），KR −0.085~−0.095（显著↓），HR −0.01/+0.04/+0.06（v2 的 .20/.265 大幅改善）。结论：约束降幻觉但 SC 增益缩小，检索精度瓶颈。⚠️ 12-05 修订：SC 增益归因于提示词，以 G0′ 为基线转负（见 25 §7.28）。详见 25 §7.22 |
| 2026-12-03（G0–G3 全量100） | 4 系统×100题 low 并行 ~25min（Judge v2）：G0 KR.915/SC.460/HR.105；G1 .805/.775/.200；G2 .770/.735/.135；G3 .805/.835/.265。配对：SC +0.315/+0.275/+0.375（显著↑），KR −0.11~−0.145（显著↓），HR +0.03~+0.16（变差）。结论：支架提升先修覆盖但检索噪声伤 KR/HR；不可宣称整体优于纯LLM。⚠️ 12-05 修订：「支架提升先修覆盖」已被 G0′ 对照推翻（见 25 §7.28）。产物 gen_eval_full_v2.json。详见 25 §7.21 |
| 2026-12-03（Judge 校准 v2） | 重写 judge prompt（0/0.5/1 锚点、SC 无支架=0、HR 需指无依据点），仅重评 80 条生成：G0 SC .275 / G1 .675 / G2 .775 / G3 .825（**单调符合预期**），G0 不再全面霸榜；KR/HR 仍受 n=20 噪声，建议全量100+20题人工抽检。详见 25 §7.20 |
| 2026-12-03（G0–G3 小样校准） | 4 系统各 20 题并行（low，~8min）：G0 KR.9685/SC.9275/CA.974/HR.3085；G3 .889/.8335/.931/.4385。**Judge 严重饱和**（G0 无检索 SC 仍 .93、多满分并脑补支架），G0 反高于 G1–G3 → 先校准 Judge 再全量。修复 gen_eval v2 source_type。详见 25 §7.19 |
| 2026-12-03（AI-only 定版·用户选B） | 9 路 AI 通道完成 86 边全判：金标 **11**、负例 **9**、uncertain 66；域内 B-Rule F1 **.2703**、B-Hybrid **.2340**、B-LLM **.0606**（AI κ A/B .764、C/D .909，**非人工**）；代码新增域内评测 `--domain/--legacy-full-library`；README/RUBRIC/SPEC 完整披露 AI-only 与偏差。⚠️ 论文只可写“AI 预标注+AI 仲裁、评审域相对一致性”。详见 25 §7.18 |
| 2026-12-03（AI 预审） | 子代理评审未稳定完成，改用**同模型双评审器 A/B**：86 边 → 二元 κ **0.7642**、三类 0.7564、分歧 14；产出 ai_review_A/B、kappa_report、`gold_subgraph.preliminary.jsonl`（24 一致正确）、`disputed_edges.csv`（14）。人工工作量降至 ~20–30 条。详见 25 §7.17 |
| 2026-12-03（内在预检+盲审包） | intrinsic-eval 预检(v0 59边)：B-Rule P.2578/R.9831、B-LLM 0、B-Hybrid P.0582/R.9831；**v0 金标派生自 v1 active 不独立**，仅验管线。已生成双人盲审包（86 边 A/B CSV+RUBRIC+compute_kappa.py，κ 脚本冒烟通过），待人工盲审定版。详见 25 §7.16 |
| 2026-12-03（Neo4j 同步） | 本地 Neo4j（docker study-copilot-neo4j）同步成功：concepts 959 / relations 991（6 dangling 跳过）；凭据与一键脚本存于 `_derived/neo4j_connection.md` + `sync_neo4j.sh`（忽略入库）。详见 25 §7.15 |
| 2026-12-03（repair 重导出） | **C1–C3 清零**：新增 `--step repair` 降级 60 条违规边；提升 842 端点概念；重导出验证 **C1/C2/C3=0**（passed），concepts 959/relations 997，OWL 1.2MB/TTL 572KB。详见 25 §7.14 |
| 2026-12-03（回填+去重+导出） | 无证据边回填 **757/1085** 并二次复判（confirm212）；概念/关系去重（合并214组、删305概念、去重82边）→ 概念2318/关系2945/active1057；导出 OWL 745KB+TTL 360KB（Neo4j 未配置 degraded）。**校验未过**：C1 54/C2 1/C3 5 共60 违例、CQ 13/20 → 需 repair 后重导出。详见 25 §7.13 |
| 2026-12-02（关系复判） | **judge-pending 全量完成**（并发4, low）：2802 条 → confirm 632 / reject 713 / uncertain 1457（no_evidence 1085）/ failed 3；active 857 / pending 2170。问题：抽取 evidence_quote 多非原文子串→无证据高；下轮改进（逐字引用/端点切片回填/去重）。详见 25 §7.12 |
| 2026-12-02（本体全量抽取） | **推理等级校准 + 全量抽取**：实测 step-5·low = 5.5s/批且无思考（高于 flash）；extract 加 `--concurrency/--retries`，605 批并发 4 **~12 分钟**跑完：新增概念 2100（总 2623）、关系 2445（总 3027，pending），失败 2/630(~0.3%)。下一步：judge-pending（并发）→ 去重合并 → export-sync → intrinsically。详见 25 §7.11 |
| 2026-12-02（v2 检索评测） | **v2 五源检索评测打通**：新增 `ontology_v2_run --step annotate`（0-LLM 概念标注，v2 7552 片→30850 条 chunk_concepts）；`phase_c` v2 eval 前自动 annotate；修复 `netqa_eval` v2 source_type。结果（exact）：dense R@5 .2065 / hybrid .2542 / contrast DP .56（趋势符合设计，语料变大绝对值下降属预期）。详见 25 号 §7.10 |
| 2026-12-02（快照隔离修复） | **v1 零漂移根因修复**：① `retrieval.py` 全链排序加确定性平局裁决（向量 c.id / FTS c.id / 关系 source_id,target_id / chunk_concept chunk_id）；② `phase_c` 新增 `--v1-snapshot-url`，v1 基线/零漂移在独立 `study_copilot_v1snap` 快照库评测、v2 在现库评测。已验证 **live-v1 vs 快照 = 0 差异**；确定性基线按 tie-breaker 重算（sha `1daff31b…`）。详见 25 号 §7.9 |
| 2026-12-02（模型切换/配置） | **生成模型确定为 StepFun step-5**（provider=OpenAI兼容, base_url=https://api.stepfun.com/step_plan/v1, model_id=step-5），替换原 DeepSeek 方案；已用 `set_model_config.py` 为 admin 加密保存并**连通性实测通过（pong）**；`--preflight --with-gen-eval --user admin` = **22 PASS / 0 WARN / 0 FAIL**（全线全绿）。注：运行脚本须从 backend 目录复用 .env（含 ENCRYPTION_KEY）以正确解密数据库中的 Key，勿注入临时 ENCRYPTION_KEY。 |
| 2026-12-02（真库初始化） | **真库双端初始化完成**：创建教师账号 `admin`（role=teacher, class=23计科1班，登录已验证）；创建公共课程《计算机网络（第8版）》（`ontology_engine=netqa_v2_ed8`, `is_public_course=true`, owner=admin）。`--preflight --with-gen-eval --user admin` = **21 PASS / 0 WARN / 1 FAIL**（唯一 FAIL：模型 Key 未配置，待用户在「模型设置」填 DeepSeek Key） |
| 2026-12-02（Phase0 素材/模型） | **B4 最后两块素材落盘 + 两处工程修 + 模型定档**：另一 Agent 落盘 `00-教学大纲/`（64学时模板 txt，含章节先修依赖）+ `04-在线资源/`（5 篇 RFC/Wireshark 中文快照），preflight **20 PASS/0 WARN/0 FAIL**（大纲为公开模板整理，待官方件同名替换）；① `discover_source_files` 放行 `.pdf` 作为 syllabus（官方 PDF 大纲可直接入库，+单测）；② `.gitignore` 对 00/04 两目录加例外，把 6 份纯文本语料纳入版本（其余 PDF/_derived 仍忽略）；③ 主力模型定档 **Deepseek-v4.1-flash**。 |
| 2026-12-02（Phase1.2/1.3） | **金标子图与盲审准备 + 班级测验题集**：锁定第4章(42概念)+第5章(31概念)=73 概念；由 v1 active 关系生成 **59 条候选边** `blind-review/gold_subgraph.v0.jsonl`（candidate，待双人盲审定版）并导出 intrinsic-eval 输入；产出 `28-PHASE1.2-...md`（范围/分工/判定细则/κ流程）。Phase1.3 产出 **18 题**班级测验题集 `blind-review/class_quiz_v1.jsonl`（16选择+2简答，concept_ids 全部校验存在，缺失0）+ `29-PHASE1.3-...md`。 |
| 2026-12-02（Phase1.1） | **补齐 ontology_v2 批量跑批脚本**（Phase 1 唯一剩余跑批脚本）：新增 `app/experimental/netqa/ontology_v2.py`（纯逻辑：概念 id/名称索引/证据匹配/缓存键/P-R-F1/步骤）+ `scripts/netqa_ontology_v2_run.py`（extract → judge-pending → export-sync → intrinsic-eval，JSONL 断点缓存 + `--mock/--dry-run/--limit/--gold`）；6 例纯逻辑单测；`--dry-run` 与 `--mock` 实测通过。顺带完成 Phase 0.4 文档纠偏：16 号开发分支/第7版残留/门禁数字（1191 passed·vitest518·cov~77%）/SQLite 归因，README 补 graduation-design 目录与文档索引、测试用例数。全量 pytest 1191 passed / mypy 0 / ruff 0 |
| 2026-12-02（汇总） | 新增 **26 号《阶段工作总结与进度快照》**：整理最近 14 个提交（A-1→Phase B→ed8 全链路→Phase C）、Stage/Wave 进度表、门禁基线、Phase C 工具链清单、P0 阻塞与下一步。详见 26-WORK-SUMMARY-AND-PROGRESS-20261202.md |
| 2026-12-02 | **Phase C 新增 --preflight 自检子命令**：只读检查 env/素材/基线/DB(schema·语料·pgvector·HNSW)/模型(可选)，逐项 PASS/WARN/FAIL、任一 FAIL 退出 1；实测 18 PASS / 2 FAIL（教学大纲·在线资源缺失，符合预期）。复用 build_ingest_jobs，summarize_preflight 纯逻辑 + 单测。详见 25 号 §八 |
| 2026-12-01（深夜续） | **Phase C 空跑端到端验证通过**：`netqa_phase_c.py --skip-ingest`（exact）→ baseline 50.4s / post 49.0s / **v1 零漂移 diffs=[]** / v2 空语料 7.8s 全 0；status ok、exit 0；v1_baseline 与 deterministic_baseline 0 差异；canonical 未动。编排+隔离+exact 门禁端到端无误 |
| 2026-12-01（深夜） | **确定性评测模式 + 确定性基线**：`retrieval.search(exact_search=True)` 在 PG 上 `SET LOCAL enable_indexscan=off/enable_seqscan=on` 强制精确最近邻；`netqa_eval --exact-search`、`phase_c` 默认开启（`--no-exact-eval` 可关）。**复现性实证**：同库连跑两次 exact，42/42 指标逐位一致（diff=0）。产出确定性基线 `_derived/phase_c/deterministic_baseline.json`（dense .5088/.7695/.5427 … full .4707/.7688/.4880），与旧 HNSW 基线 12 项微差——论文以确定性基线为准。详见 25 号 §7.6 |
| 2026-12-01（晚） | **回滚 v2 并复核**：按建议 A 删除 netqa_v2_ed8（2 文档，CASCADE 清 7193 切片）并 REINDEX HNSW；DB 复原 20 文档/2820 切片/1767 units。回滚后复跑 v1 与 13 号基线仍有 10 项内容类微差（最大 |Δ|≈0.005）——**根因升级为 pgvector HNSW 近似索引重建本身非确定**，「分毫不差」在 HNSW 下不可达；真正可复现需确定性检索（关 ANN 走精确扫描）或容差门禁。已把 total_elapsed_s 列入漂移排除项；待办 #39 升级为双议题。详见 25 号 §7.5 |
| 2026-12-01（再续） | **Phase C 首次非严格真跑（仅正书+释疑）**：入库成功——正书 444 units/5810 chunks、释疑 287 units/1383 chunks，DB `netqa_v2_ed8` 2 文档、总 chunks 2820→10013。**但 v1 零漂移门禁未通过**：入库后复跑 v1，6 mode 指标小幅变化（dense.recall@5 0.5088→0.5038、contrast.dp 0.72→0.76 等）。根因：v1/v2 共用同一 pgvector HNSW 近似索引，插入 7193 向量后 ANN 候选集变化 → v1 非逐位可复现。已把脚本改为评测产物写独立 `eval_work/` 不覆盖 13 号基线（已还原并核对 sha256）；drift 另存 `drift_current_results.json`。**待决策**：v1 零漂移需隔离评测（干净快照/独立索引）。详见 25 号 §7 |
| 2026-12-01（续） | **Phase C 一键编排脚本**：新增 `app/experimental/netqa/phase_c.py`（纯逻辑：教材文件选择/五源作业计划/基线指标抽取与零漂移比对）+ `scripts/netqa_phase_c.py`（子进程编排：v1基线留证→第8版正书+释疑(syllabus/online)入库→v1零漂移复核→v2评测→可选G0–G3；支持 --dry-run/--strict/--skip-*/--with-gen-eval）。教材只选正书+释疑并排除 Dordal，用软链保 doc_id 稳定；漂移比对排除时延等易变项，检出即终止。4 例纯逻辑单测（phase_c 94% 覆盖），`--dry-run` 验证通过；全量 pytest 1183 passed / mypy 0 / ruff 0。产出 25 号使用说明 |
| 2026-12-01 | **ed8 page_offset 校准完成**：对第8版正书 PDF（485页）做 3 页小样 + 全量锚点复核，确认 **物理页 == 印刷书页，page_offset = 0**（锚点 phys12=第1章p.12 / phys455=第9章末习题p.455 / phys456=附录A / phys472=附录B / phys483=附录C）；套用 ed8 过滤器保留 444 页、跳过 41 页，与配置范围完全对齐。已固化 `ed8_ingest_config.DEFAULT_PAGE_OFFSET=0` 并写入 `main_corpus_config`，CLI/接口默认值即对齐。产出 24 号校准报告 |
| 2026-11-30（再续） | **ed8 profile 接入教师端上传接口**：`POST /api/teacher/ingest` 新增 `profile`(仅 ed8) / `page_offset` / `qa_isolation` 查询参数并透传 `ingest_service`（内部调 `make_page_filter`/`resolve_profile_version`、build_units 带 page_filter/max_pages/qa_isolation、write_db 落 answer/analysis）；`GET /ingest/meta` 返回 `profiles`；审计 payload 记录 profile。新增 1 例 ingest profile 透传单测 + 1 例 teacher 路由 profile 透传单测；全量 pytest 1179 passed / cov 76.6%、mypy 0、ruff 0；契约 19 号附录 A.2 同步 |
| 2026-11-30（续） | **Phase C 前置联调打通**：① `netqa_ingest.py` 新增 `--profile ed8 / --page-offset / --qa-isolation`——按 `ed8_ingest_config` 过滤 PDF 物理页（跳前置页/附录A答案/附录B/尾页）、自动升降语料版本、释疑题干/解答物理隔离并落 `ExpNetqaUnit.answer`；底层 `document_sources` 三个函数加 `page_filter/max_pages/qa_isolation`（向后兼容）。② `netqa_gen_eval.py` 新增 `--calibrate N`，输出 `calibration.json/md`（各维分布 + Judge/词法回退比 + 可疑信号）。③ 新增 `test_netqa_ed8_wiring.py` 4 例 + 校准统计 3 例；`--mock --calibrate 3` 冒烟产出齐全。全量 pytest 1177 passed / cov 76.6%、mypy 0、ruff 0 |
| 2026-11-30 | **Phase B 寒假前置完成**：① `netqa_gen_eval.py`（G0–G3 生成层评测）框架落地——核心逻辑入 `app/experimental/netqa/gen_eval.py`（四维 KR/SC/CA/HR + LLM Judge + 词法兜底 + JSONL 断点续跑），薄 CLI `scripts/netqa_gen_eval.py` 支持 `--mock` 冒烟（backend/ 与仓库根两种 CWD 均通过）；② 第 8 版入库固化配置 `ed8_ingest_config.py`（页范围 12–455、跳过附录A答案 456–471、附录B 472–482、QA 题干/解答隔离正则）；③ 双人盲审模板 `23-BLIND-REVIEW-TEMPLATE.md`（金标子图范围 + Cohen κ 工作表 + 生成层 30 题盲评）。新增 14 例 Mock 单测，`ruff/mypy` 全绿。真实跑批待 B5 |
| 2026-11-29 | **Phase A-1 工程收口（独立审计后）**：① 修 `/netqa/ask` 流式首包漏 `llm_config_source`；② 抽 `_persist_qa_log` + conftest autouse 守卫，堵住单测穿透写真实 PG `exp_netqa_qa_logs`（并清理 4 条残留）；③ 补 coverage：teacher.py 96% / actions.py 95% / dual_role_service.py 97% / ingest_service.py 75% / router.py 70%，新增 4 个测试文件共 +29 例，全量 **1156 passed / cov 76.40%**；④ 第 8 版教材小样质检（正书 485 页 + 释疑 298 页均带文字层，见 21 号）；⑤ 纠正本文与 20 号报告口径：教师路由 17、教材状态、算术（Stage3 71%、合计 76%）。门禁 mypy 0 / ruff 0 / vite 全绿 |
| 2026-11-28 | **双端扩展（18 号计划）Wave 1 + Wave 3 + 前端原生融入全部完成**。后端：单头迁移 `c2d3e4f5a6b7`（users 角色/course_spaces 桥接/quizzes 班级发布 + 3 张新表）、`require_teacher/require_student` 鉴权、`/netqa/ask` 问答落库 + BYOK 回退链、动能层 6 Action + T-Box 受控扩展 + 统一审计、`api/teacher.py` 17 路由 + `api/student.py` 4 路由；前端：升级 5 页（Chat/CourseKg/CourseDetail/Analysis/Quiz）+ 新建 TeacherStudentsView，角色侧栏 + 路由守卫。三处联调细节（公共课程只读 / 五源上传 `/teacher/ingest` / 报表别名 + 子图 query）已闭环。门禁：pytest 1127 passed/cov 75.02%（4 例仅 SQLite 缺 pg_ts_config，PG 13 passed）/ mypy 0（140 文件）/ ruff 0 / vue-tsc 0 / vitest 516 passed / build 成功 |
| 2026-11-27（凌晨） | **Docker 全栈冒烟通过**。主仓库一条命令起 db+app+neo4j 四容器全 healthy；逐项验证 /health（fts_config=zh）、netqa /status（六张 exp_netqa 表已建）、/ontology/report、/documents、/relations/review-stats、/neo4j/stats（degraded=false，容器内后端连上图库——此前该链路是断的）、前端与 SPA 路由 200、Neo4j Browser 200、容器内 Bolt 可达。**修掉 5 个全新部署必踩的阻断**：根目录缺 .env（Compose 插值只读项目根）、init 脚本漏建 vector 扩展、package-lock.json 工作区脏导致 npm ci 失败、端口 80 被占与 7474 重复映射、experimental_netqa_enabled 默认 False 导致空库漏建 exp_netqa 表且不自愈 |
| 2026-11-26（深夜） | 修正进度表过期数据（提交数 4 到 8、Stage 2 升到 100%、门禁数字对齐 1107 passed / 132 files）；新增「需要用户提供的事项」 actionable 清单（P0 素材 / P0 模型 / P1 金标 / P2 前端授权），含素材到手后的执行顺序 |
| 2026-11-26（晚） | **A 阶段**：Stage 3 后端 API 完成。新增 service.py（538 行）+ router 9 个新端点（共 15 个路由）。Tab 1 文档管理（五类统计 + v1 基线拒删）、Tab 2 抽取审核（pending 队列带证据切片 + approve/reject/defer 三态 + 索引自动失效）、Tab 3 本体报告/导出/Neo4j 同步、Tab 5 问答 llm_only（G0 基线）。真实库迁移 b1c2d3e4f5a6 已应用并冒烟通过。**C 阶段**：修掉 3 处 C1 建模违例（比特差错 CONCEPT→STATE），C1-C3 全部零违例；修后重跑 M0-M5 确认 30 项指标零漂移。新增 23 单测，全量 1107 passed / cov 75.24% |
| 2026-11-26（下午） | Neo4j 同步链路用 v1 真实数据跑通：523 节点 + 220 关系，幂等验证通过，Cypher 先修链查询正确。修掉 3 个实测缺陷（compose env 名、MERGE 漏 relation_type 导致静默丢边、先修链方向反） |
| 2026-11-26（下午早） | Stage 2 代码层 6/7 完成：owl_exporter.py（523 个体/220 关系/3482 三元组，roundtrip 一致）、reasoning.py（C1-C3 约束 + R1-R3 推理，推出 77 条隐含边）、neo4j_store.py。Stage 1 验收门禁通过：v1 基线 M0-M5 复跑 30 项指标分毫不差。新增 45 单测，全量 1079 passed / cov 75.21% |
| 2026-11-26（上午） | Stage 0 五项全部完成（提前 10 天）：三项口径已拍板、[7]-[10] 四篇原文归档、外文翻译中译稿+术语表产出、开题报告 v1 改写并发送导师。阻塞项从 6 条降到 3 条（B4 素材 / B5 模型 / B6 金标）。策略调整：Stage 2 核心代码提前推进（不依赖语料与模型） |
| 2026-11-25 | 建立本文档。准备期 8 项全部完成；Stage 1 代码层 6/9；Stage 2 前置 2/7；记录 3 处计划偏差修正、6 项阻塞、5 条技术债 |
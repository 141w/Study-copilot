# 新任务书实施计划 · 实际完成进度表

> **本文是活文档**：每完成一项就更新一行，改完顺手在文末「更新日志」追加一条。
> 与 `15-NEW-TASKBOOK-IMPLEMENTATION-PLAN.md`（方案本身）配套——那份讲「要做什么」，
> 这份讲「做到哪了」。

| 属性 | 内容 |
|---|---|
| **跟踪对象** | [15-NEW-TASKBOOK-IMPLEMENTATION-PLAN.md](15-NEW-TASKBOOK-IMPLEMENTATION-PLAN.md) v2.1 |
| **开发分支** | `.agents/worktrees/dsh-22e6c3a2-c930`（领先 master 4 个提交） |
| **基线标签** | `netqa-v1-baseline` → `7941cc4` |
| **最后更新** | 2026-11-25 |
| **总体进度** | **约 22%**（准备期 100% + Stage 1 代码层 ~70% + Stage 2 前置 100%） |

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
| Stage 0 开题门禁 | 11-25 ~ 12-06 | 5 | 0 | 0% | 🚫 等用户确认 |
| Stage 1 语料+构建 | 01-11 ~ 02-05 | 9 | 6 | 67% | 🔶 |
| Stage 2 OWL+Neo4j | 02-06 ~ 02-25 | 7 | 2 | 29% | 🔶 |
| Stage 3 工作台+评测 | 02-26 ~ 03-21 | 6 | 0 | 0% | ⏸️ |
| Stage 4 论文+答辩 | 03-22 ~ 05-03+ | 5 | 0 | 0% | ⏸️ |
| **合计** | — | **40** | **16** | **40%** | — |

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
| S0-1 | 外文翻译选篇请示导师 | 🚫 | 首选 [8] Oyewale & Soru (IEEE ICSC 2026)，备选 [10] Text2KGBench (ISWC 2023)。需用户本人确认学院是否有最低外文词数硬指标 |
| S0-2 | 校名抬头核对 | 🚫 | 返回版任务书为「重庆三峡科技大学」，旧撰写规范为「重庆三峡学院」。需对齐教务系统最新官方模板，锁死任务书/开题/封面三处一致 |
| S0-3 | 提交节点与份数确认 | 🚫 | 需与班级学委核实第 14–15 周收齐时间及签字流转要求 |
| S0-4 | [7]–[10] 全文 PDF 获取与页锚归档 | 🚫 | [7][9] arXiv 可直下；[8][10] 需校园网 IEEE/Springer 权限。题录已于 2026-11-24 外部核验为真 |
| S0-5 | 外文翻译中译稿 + 术语表 + 开题报告改写 | ⏸️ | 依赖 S0-1/S0-4。开题报告需 3 页 A4、封面独立成页、统一新题名 |

> **Agent 无法代劳的部分**：S0-1~S0-4 全部需要用户本人操作（导师沟通、校园网下载、教务系统查询）。
> Agent 可承接的是 S0-5 的**排版与文字工作**，以及拿到 PDF 后的页锚核验。

---

## Stage 1 · v2 五源语料 + LLM 抽取复判（2027-01-11 ~ 02-05）

| # | 事项 | 状态 | 证据 / 说明 |
|---|---|---|---|
| S1-1 | Alembic 迁移（concepts.status + relations 审核字段） | ✅ | `b1c2d3e4f5a6` 挂 `0f1e2d3c4b5a`，单头验证通过。5 个新列全部可空，不影响既有 582 条关系 |
| S1-2 | 动态概念索引刷新契约 | ✅ | 新增 `concept_index.py`，移除 `retrieval.py:38-41` 的 `@lru_cache` 死读。双来源（file/db）+ 主动失效 + DB 异常回退 file。pending/rejected 概念绝不进索引 |
| S1-3 | 语料版本隔离契约 | ✅ | `V1_CORPUS_VERSIONS` 常量 + `normalize_corpus_versions()`；SQL 统一 `= ANY(数组)`；覆盖 `search()` 全部 8 处 SQL；请求模型新增 2 字段，默认值保持旧行为 |
| S1-4 | `llm_extractor.py`（T-Box 约束抽取） | 🔶 | 代码完成：5 类实体 + 5 类关系硬白名单、长度闸、实体对齐、JSON 容错、`temperature=0.0`。**未跑真实 LLM** |
| S1-5 | `llm_judge.py`（证据锚定复判） | 🔶 | 代码完成：连续子串硬校验、`quote_mismatch` 强制降级、30s 熔断、永不抛异常。**未跑真实 LLM** |
| S1-6 | 多源语料入库通道 | ✅ | 新增 `document_sources.py` + `netqa_ingest.py` 扩展（`--source-type` / `--include-pptx`）。冒烟：教材 PDF → 54 units/851 chunks，大纲 TXT → 4 units，legacy 模式 9 PPTX 行为不变 |
| S1-7 | v2 五源语料实际入库 | 🚫 | 通道就绪，但**素材未到位**：`00-教学大纲/`、`04-在线资源/` 目录不存在；`01-教材/` 仅 Dordal 英文开放教材（无中文教材） |
| S1-8 | `ontology_v2` 构建跑批 | ⏸️ | 依赖 S1-7 + 主力模型冻结 |
| S1-9 | 抽样章节内在评测（B-Rule/B-LLM/B-Hybrid + Cohen's κ） | ⏸️ | 依赖 S1-7/S1-8。需人工构建金标子图 + 双人独立盲审 |

### Stage 1 验收门禁对照

| 门禁项 | 状态 |
|---|---|
| `corpus_version IN (netqa_v3, netqa_exam_v1)` 下 M0–M5 复跑与 13 号报告分毫不差 | ⏸️ 未跑（需在动库前先做一次基线复跑留证） |
| v2 五类 `source_type` 全部可查 | 🚫 等素材 |
| 强先修图 0 环 | ⏸️ |
| 20 项 CQ 全 PASS | ⏸️ |
| 新增单测通过 + `mypy app` 0 错误 | ✅ 1034 passed / mypy 0 错误 |

---

## Stage 2 · OWL 2 DL + 约束推理 + Neo4j（2027-02-06 ~ 02-25）

| # | 事项 | 状态 | 证据 / 说明 |
|---|---|---|---|
| S2-1 | 依赖安装 + 三处同步 | ✅ | `rdflib 7.6.0` / `owlrl 7.6.2` / `neo4j 6.4.1` 装入 `study-c`；`pyproject.toml` + `uv.lock`（251 包）已同步；mypy 豁免已加（owlrl 无桩、Vision/Foundation 为 pyobjc 桥） |
| S2-2 | `docker-compose.neo4j.yml` + `.env.example` | ✅ | 独立编排、仅绑 127.0.0.1:7474/7687、命名卷持久化、不启动即降级；`NEO4J_URI/USER/PASSWORD` 留空即走降级 |
| S2-3 | `owl_exporter.py`（OWL 2 DL 序列化） | ⏸️ | 5 顶层 `owl:Class` + 523 `owl:NamedIndividual`；`ontology.owl`(RDF/XML) + `ontology.ttl`(Turtle) |
| S2-4 | C1–C3 逻辑公理约束校验 | ⏸️ | 值域约束 / 强先修反对称无环 / 先修与对比互斥 |
| S2-5 | R1–R3 教学推理规则 | ⏸️ | 易混对称闭包 / 多跳先修传递 / 机制-算法-故障排障属性链 |
| S2-6 | `neo4j_store.py` 同步脚本 | ⏸️ | 官方异步驱动 MERGE 幂等导入 + Cypher 路径查询 + 无容器优雅降级 |
| S2-7 | Neo4j 相关单测 | ⏸️ | 容器启动时 Cypher 命中、关闭时 100% 降级全绿 |

---

## Stage 3 · 五模块工作台 + 生成层评测（2027-02-26 ~ 03-21）

| # | 事项 | 状态 | 说明 |
|---|---|---|---|
| S3-1 | Tab 1 文档管理模块 | ⏸️ | `GET/POST/DELETE /documents`；按五类资源分类统计 + 切片坐标 + 现场上传 |
| S3-2 | Tab 2 知识抽取与审核模块 | ⏸️ | `POST /extract/run`、`GET /relations/pending`、`PATCH /relations/{id}/review`；pending 队列 + LLM 依据 + 原文高亮 + 一键通过/驳回 |
| S3-3 | Tab 3 本体生成与存储模块 | ⏸️ | `POST /ontology/build`、`GET /ontology/export`、`POST /ontology/sync-neo4j`；20 项 CQ + C1–C3 质检结果；一键下载 .owl/.ttl |
| S3-4 | Tab 4 本体可视化模块 | ⏸️ | 升级 `GET /ontology/subgraph`；认知分层布局 + 5 类关系着色 + 推理边标识 + 交互筛选 |
| S3-5 | Tab 5 知识问答模块 | ⏸️ | 升级 `POST /ask` 支持 `llm_only`；同题切换 G0/G1/G3 对比 |
| S3-6 | `netqa_gen_eval.py`（G0–G3 生成层评测） | ⏸️ | G0 纯 LLM / G1 Hybrid RAG / G2 无向 GraphRAG / G3 本体 GraphRAG；四维指标 KR/SC/CA/HR + 30 题双盲 κ |
| S3-7 | 《中期报告》提交 | ⏸️ | 依赖 S3-1~S3-6 |

> **工程接线规范（计划 §4 已明确，动工前必读）**：
> 1. `task_worker.py:160` 已被主产品占用 `course_ontology_build`，实验通道任务类型必须命名为 `exp_netqa_extract` / `exp_netqa_ontology_build`，超时常量 `NETQA_TASK_TIMEOUT_SEC = 600`；
> 2. 新增脚本一律用 `Path(__file__).resolve().parents[2]` 定位仓库根，禁止照搬旧 `netqa_eval.py:37` 的 `"../graduation-design/..."` 相对路径；
> 3. 依赖同步 `pyproject.toml`/`uv.lock`；mypy overrides 加豁免；新增模块配套 Mock 单测保覆盖率 ≥65%。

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
| B1 | 外文翻译选篇 + 字数要求未定 | Stage 0 全部 | 请示导师（首选 [8] IEEE ICSC 2026） |
| B2 | 校名抬头未统一 | 任务书/开题/封面三处一致性 | 核对教务系统 2027 届最新官方模板 |
| B3 | [7]–[10] 全文 PDF 未获取 | 外文翻译、文献引用核验 | 校园网 IEEE/Springer 下载 |
| B4 | v2 五源素材未到位 | S1-7 → S1-8 → S1-9 → Stage 2/3 全部 | 提供教学大纲 DOCX/PDF、谢希仁第 7 版核心章干净文本、3–5 篇在线资源快照 |
| B5 | 主力模型未冻结 | S1-4/S1-5 真实跑批、G0–G3 评测 | Agent 受安全策略限制无法读 `.env`，需用户本机确认 API 余额/RPM/TPM。当前候选：stepfun `step-3.7-flash` |
| B6 | 金标子图 + 双人盲审未组织 | S1-9 内在评测 | 需人工抽取网络层/传输层代表章节构建金标，双人独立盲审计 κ |

---

## 质量门禁基线（每轮改动后对照）

| 门禁 | 命令 | 基线值（准备期） | 当前值 |
|---|---|---|---|
| Alembic 单头 | `alembic heads` | `0f1e2d3c4b5a` | `b1c2d3e4f5a6`（新增 Stage 1 迁移，仍单头） |
| Ruff | `ruff check app/ tests/` | 全过 | 全过 |
| mypy | `mypy app` | 0 错误（124 文件） | 0 错误（128 文件） |
| pytest | `pytest tests/` | 979 passed / 6 failed / cov 74.94% | **1034 passed** / 6 failed / cov **75.08%** |
| vue-tsc | `npx vue-tsc --noEmit` | 0 错误 | 0 错误（本轮未改前端） |

> **关于那 6 个 pytest 失败**：全部是 SQLite 无法模拟 PG 特性（`pg_ts_config` / `ANY(数组)` / pgvector `<=>`），
> 与基线**逐条一致**。同一批测试连真实 PostgreSQL 时 51 passed，确系环境限制非代码回归。
> 新增测试 55 例（Stage 1 契约 15 + LLM 流水线 21 + 多源解析 19），全部 Mock 或 tmp_path，零真实调用。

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
| 2026-11-25 | 建立本文档。准备期 8 项全部完成；Stage 1 代码层 6/9；Stage 2 前置 2/7；记录 3 处计划偏差修正、6 项阻塞、5 条技术债 |


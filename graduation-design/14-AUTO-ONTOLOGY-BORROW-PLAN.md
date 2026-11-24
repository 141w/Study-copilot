# NVIDIA/auto-ontology 对照与借鉴计划

| 属性 | 内容 |
|---|---|
| 文档定位 | 毕设（计算机网络课程本体问答）与 NVIDIA Auto Ontology 的异同对照 + 可借鉴项落地计划 |
| 关联课题 | 基于领域本体的《计算机网络》课程自适应问答系统研究与实现 |
| 工程底座 | Study-Copilot，仓库根 `/Users/wweiqi/Desktop/update plan/study-copilot` |
| 对照对象 | [NVIDIA/auto-ontology](https://github.com/NVIDIA/auto-ontology)（2026-04-27 建仓，Apache-2.0，Python，约 11k stars，不接受外部 PR） |
| 撰写日期 | 2026-11-10（同日二次核对后移入 `graduation-design/14-AUTO-ONTOLOGY-BORROW-PLAN.md`） |
| 证据分级 | **【实读】** = 本次实际读取过源码/README；**【转述】** = 仅 README 描述、未读实现；**【规划】** = 本计划提出、尚未实施 |

> **总判断（先行）**：两者是"同范式、不同域"——都是"自动构建本体 → 人工审核认证 → 受本体约束的问答 → 答案带溯源"闭环；auto-ontology 面向企业结构化数据（NL-to-SQL，指标必须算对），本课题面向教学非结构化语料（RAG，认知支架必须搭对）。对毕设的价值排序：① 相关工作对照（零工程量）＞ ② 查询期可回答性门控（低成本、补可信度维度）＞ ③ 结构化溯源输出 ＞ ④ Learn 回路（只作未来工作）。不引入其代码依赖。

---

## 1. 对照对象概况【实读：README 全文 + 完整文件树 + entity_coverage/models.py】

- 定位：从企业元数据自动构建语义/图谱推理层，给 agent 提供"数据在哪、什么含义、能不能用、怎么用、从哪来"的上下文层；通过 MCP / CLI / API 暴露。
- 三阶段工作流：**Generate**（ingestion worker 从 schema/列画像/查询历史自动编译本体）→ **Certify**（人在 UI 修订并认证术语、描述、SQL 表达式）→ **Answer**（意图分类 → 实体抽取 → 向量召回候选 → 生成 SQL → 校验/修复 → 执行，答案附 SQL 与步骤）。
- 本体三要素：Terms（业务概念 + 同义词 → 列映射）、SQL attributes（认证过的可复用计算表达式）、Relationships（join 路径，含桥表，从键与数据推断）。
- 可回答性：`check_answerable` 先算 coverage（0~1 浮点，Pydantic 强约束输出），覆盖不足时明说并反问，不硬答；`check_readiness` 检查部署整体可答性。
- 模型四角色三元组（ENDPOINT/API_KEY/MODEL，逐字段回退 DEFAULT_MODELS_*）：REASONING（建本体/写 SQL）、NON_REASONING（实体抽取等快步骤）、EMBED、RERANK；默认 NVIDIA NIM，可换任意 OpenAI 兼容端点。
- 技术栈：Next.js 16 前端 + FastAPI（Python 3.12+）后端/ingestion + FastMCP + **PostgreSQL 17 + pgvector** + Alembic + 可选 Vault。
- 评测：独立仓库 [ontology-sql-eval](https://github.com/NVIDIA/ontology-sql-eval/)，跑 BIRD 等 text-to-SQL 基准。
- 互操作：兼容 Apache Ossie 语义模型交换标准（YAML 导入/导出）。
- Learn 回路【转述】：README 称"把认证过的纠错与使用回灌本体，共享上下文随每次提问变好"；实现细节未读。

## 2. 本课题现状基线【实读：graduation-design/01 与 13 号文档，2026-10-31 实测口径】

- 本体 v1：523 概念（5 类实体）、582 条关系（5 类教学关系齐全）、225 条 active（pending→active 终审状态机）、强先修 DAG 0 环、传递约简剔除 4 条、切片标注覆盖 97.09%、CQ 20/20 PASS。
- Net-Eval：100 题（A:30/B:30/C:25/D:15），M0~M5 消融；DP 0.44→0.72（M3 对比消歧）；M5 vs M2（无向扩展）nDCG@10 +0.0922 且 Token 反降 3.5%；三次复跑质量指标完全一致（确定性）。
- 源码：`/Users/wweiqi/Desktop/update plan/study-copilot/backend/app/experimental/netqa/{ontology,retrieval,router}.py`；评测脚本 `/Users/wweiqi/Desktop/update plan/study-copilot/backend/scripts/netqa_eval.py`。

## 3. 逐项对照表

| 维度 | NVIDIA/auto-ontology | 本课题 netqa |
|---|---|---|
| 目标 | 企业指标问答可靠性（NL→SQL，数字必须对） | 教学认知适配（先修支架 + 易混消歧） |
| 数据源 | 10 种关系库 schema、列画像、查询历史 | 教材/课件 2,820 切片 + 408 真题 |
| 本体内容 | Terms / SQL attributes / join 关系 | 5 类实体 + 5 类教学关系 + 切片标注 |
| 构建方式 | LLM 从元数据自动编译（异步 worker） | 章节树时序 + 词频共现 0-LLM 初筛 → 多信号融合 → 异步小模型验证 |
| 人工审核 | Generate→Certify→Answer，UI 认证术语/表达式 | 关系边 pending→active 终审（582 中 225 active） |
| 问答路径 | 意图→实体抽取→候选召回→SQL 生成→校验修复→执行 | 路由→Hybrid 检索→DAG 定向回溯≤2跳 / ContrastsWith 差异矩阵→生成 |
| 可回答性 | check_answerable：coverage 门控，低覆盖拒答/反问 | CQ 验证本体覆盖；**查询期无显式 coverage 门控（缺口）** |
| 消歧 | entity_resolution + clarify 交互澄清 | ContrastsWith 边触发对比矩阵（DP +24%） |
| 溯源 | 每答案附 SQL + 解析步骤 + join 路径 | PrerequisiteOf 边带证据切片、可回溯 |
| 评测 | 独立评测仓库 + BIRD 基准 | Net-Eval 100 题 + PCR/DP 自创指标 + 确定性复跑 |
| 存储 | PostgreSQL + pgvector | PostgreSQL + pgvector（一致） |
| 模型分工 | 四角色（重推理/轻推理/嵌入/重排） | 本地 SBERT + 多供应商 LLM + 异步小模型验证 |

## 4. 同构点（可直接用于论文论证）

1. **pending→active ≙ Certify 阶段**：本课题的关系终审状态机与 NVIDIA"自动草稿 + 人工认证后才可信"的产品核心范式一致。答辩应对"为什么不全自动"的论据：工业前沿同样把人工认证做成闭环必经阶段。
2. **CQ 验证 ≙ check_readiness / check_answerable**：都是用形式化问题检验本体覆盖边界。
3. **确定性口径相通**：auto-ontology 强调 deterministic query generation（同一指标同一算法）；本课题评测三次复跑指标完全一致。
4. **技术选型撞型**：FastAPI + Postgres/pgvector + Alembic 双方一致，可佐证该栈做本体层是当前主流。

## 5. 借鉴项分级

### A 级：直接写进论文（零工程量）
- 相关工作新增条目：NVIDIA Auto Ontology（2026，Apache-2.0，软件仓库著录）代表"企业元数据→本体"路线，与本课题"教学语料→本体"构成域对照——它解决"指标算得对"，本课题解决"认知支架搭得对"。
- 用 §4 同构点 1 强化"多信号抽取 + 人工终审"路线的合理性论证。

### B 级：低成本可落地【规划】（P2 有余力时选做，建议只做 B1）

#### B1 查询期可回答性门控（最推荐）
- 借鉴点：check_answerable 的"先算覆盖、低覆盖拒答/反问"。
- 落地方案（0-LLM，符合低资源约束）：
  1. 复用 `ontology.py` 现有概念索引（`alias_map` + `alias_lengths` 别名最长优先子串匹配，约 :512-551）对问题做概念命中，**不引入 jieba**（词法检索通道是 PostgreSQL FTS/zhparser，与概念匹配是两套机制）；
  2. 对 523 概念词表 + 别名做匹配，coverage = 命中概念数 / 抽取候选数（无候选时记 1.0 交由路由处理）；
  3. coverage 低于阈值（候选值 0.5，**待拍板**）时走"语料未覆盖"分支：明示无法从本课程语料回答，可选反问改写；
  4. Net-Eval 增加拒答正确率指标。**已核实：D 组 15 题为"综合分析"，全部 100 题均为域内题**（README §2），拒答指标无现成分母，须新增 5~10 道域外探针题（**待拍板**）。
- 涉及文件：`backend/app/experimental/netqa/ontology.py`（复用概念索引）、`router.py`（门控接入）、`retrieval.py`（coverage 计算）、`backend/scripts/netqa_eval.py`（新指标）。
- 验收：域内 100 题原有 M0~M5 指标不回退（门控误杀率 = 0 或单独报数）；域外探针题拒答率单独成表。

#### B2 结构化溯源输出
- 借鉴点：每答案附 "Resolved terms → Joined path → Validated" 步骤链。
- 落地方案：把"命中概念 → 走了哪些 PrerequisiteOf/ContrastsWith 边 → 取了哪些支架/同位切片"固化为答案附带的结构化 steps 字段（SSE 事件或响应 JSON），与现有证据切片、流式思考事件及 04 号溯源审计文档衔接。
- 涉及文件：`retrieval.py`（记录展开路径）、`router.py`（事件下发）、前端 NetQAView.vue（展示，可选）。

#### B3 Learn 回路（只作论文"未来工作"，不实施）
- 借鉴点【转述】：认证过的纠错回灌本体。
- 对应场景：学生/教师标记"答错了"→ 生成 pending 边进入现有终审队列。与现有 pending→active 状态机天然衔接， writeup 成本低。

### C 级：明确不借
NL-to-SQL 全链路、10 种数据库连接器、RBAC/Vault、MCP 服务、KumoRFM 预测、Ossie 互操作——超出本科毕设范围且与教学问答无关。模型角色分工已有对应物（异步小模型验证），不改。

## 6. 执行顺序（若批准 B 级）

1. 先做 A：论文相关工作段落 + §4 论证点（不改代码）。
2. B1：读 `router.py` 现有路由分支确认接入点 → 实现 coverage 计算与门控 → 跑 `netqa_eval.py` 全量回归（期望：M0~M5 质量指标与 13 号报告一致，确定性不变）→ 域外探针单独报数。失败分支：若门控误杀域内题，先降阈值或改为"提示不拒答"软门控，不牺牲召回。
3. B2（可选）：在 B1 之后做，路径记录复用 B1 的概念命中结果。
4. B3 写入未来工作章节，不实施。

## 7. 待拍板清单

| # | 决策点 | 候选 | 建议 |
|---|---|---|---|
| 1 | 是否实施 B1 | 做 / 只做 A / A+B1+B2 | A+B1 |
| 2 | coverage 阈值 | 0.3 / 0.5 / 0.7 | 0.5 起步，用探针题校准 |
| 3 | 低覆盖行为 | 硬拒答 / 软提示不拒答 / 反问澄清 | 软提示（教学场景不轻易拒答） |
| 4 | 是否补域外探针题 | 补 5~10 题 / 不补 | 补（已核实 100 题全为域内，拒答指标无分母） |
| 5 | ~~本文件是否移入仓库~~ | — | **已决（2026-11-10）：移入 `graduation-design/14-AUTO-ONTOLOGY-BORROW-PLAN.md`，不提交** |

## 8. 出处与核查边界

- 【实读】auto-ontology：README 全文、完整 git 文件树、`auto_ontology/retrieval/entity_coverage/models.py`（coverage 为 0~1 浮点 + uncovered_entities 可选字段，Pydantic extra="forbid"）。
- 【转述】Learn 回路仅见 README 描述，未读实现；Certify 的 UI 细节未实测（未部署该仓库）。
- 【实读】本课题：`graduation-design/01-GRADUATION-THESIS-PLAN.md`（§1~§3）、`graduation-design/13-ONTOLOGY-V1-AND-NET-EVAL.md`（§1~§4，2026-10-31 口径）、`graduation-design/README.md`（D 组=综合分析、NetQAView.vue 与 netqa_eval.py 存在性）；netqa 目录结构已 ls 核实。
- 【实读·移入前二次核对（2026-11-10）】① `router.py`/`retrieval.py` grep 无 coverage/answerable/拒答逻辑，"查询期无门控"缺口断言成立；② 概念匹配实为 `ontology.py:512-551` 别名最长优先子串匹配，netqa 包内无 jieba（初稿 B1 依赖描述已据此修正）；③ 词法通道为 PostgreSQL FTS（`retrieval.py:69/130/147-150`，fts 配置动态获取）。
- 未做：auto-ontology 本地部署实测；其 semantic/compile.py 与 text_to_sql 内部实现未逐文件阅读，§1 中相关描述以 README 与文件树为据。
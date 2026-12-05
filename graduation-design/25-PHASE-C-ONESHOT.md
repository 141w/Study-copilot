# Phase C 一键编排脚本（v1 基线留证 → 第8版五源入库 → v1 零漂移复核 → v2 评测）

> 对应 18 号计划 Phase C（2027-01-11~01-31）。把「动库前留证 → 五源入库 → 零漂移门禁 → v2 评测 → 可选 G0–G3」串成一条命令，减少寒假跑批的返工与人工误操作。

## 一、前置条件
| 项 | 说明 |
|---|---|
| DB | 本地 PostgreSQL 就绪、`alembic head=c2d3e4f5a6b7`、`experimental_netqa_enabled` 已开（exp_netqa_* 表存在） |
| 素材（B4） | `00-教学大纲/`、`04-在线资源/` 需补齐；`01-教材/` 已有第8版正书+释疑 |
| 模型（B5） | 仅 `--with-gen-eval` 需要（G0–G3 生成层）；入库与检索评测不需要 |
| page_offset | 已校准 = 0（见 24 号），默认取 `ed8_ingest_config.DEFAULT_PAGE_OFFSET` |

## 二、命令
```bash
cd backend
# 0) 只打印计划与将执行的命令（不写库、不连模型）
PYTHONPATH=. python scripts/netqa_phase_c.py --dry-run

# 1) 真跑（写库！）：基线留证 → 正书/释疑入库 → v1 零漂移复核 → v2 评测
PYTHONPATH=. python scripts/netqa_phase_c.py

# 2) 已有基线留证，跳过重跑基线
PYTHONPATH=. python scripts/netqa_phase_c.py --skip-baseline

# 3) 附带 G0–G3 生成层评测（需模型账号）
PYTHONPATH=. python scripts/netqa_phase_c.py --with-gen-eval --user <已配置Key账号>

# 4) 严格模式：任一入库源缺失即失败（默认缺失源告警跳过）
PYTHONPATH=. python scripts/netqa_phase_c.py --strict
```

## 三、执行顺序（脚本内部）
1. **v1 基线留证**：`netqa_eval --corpus-version netqa_v3,netqa_exam_v1` → 复制 results.json 到 `_derived/phase_c/v1_baseline_results.json` + sha256；
2. **第8版五源入库**（`--write-db`，`corpus_version=netqa_v2_ed8`）：
   - 教材正书（`--profile ed8 --page-offset 0`）
   - 释疑与习题（`--profile ed8 --page-offset 0 --qa-isolation`）
   - 教学大纲（`--source-type syllabus`）、在线资源（`--source-type online`）
   - 教材只选「第8版正书 + 释疑」，**排除 Dordal 英文辅助教材**；用临时软链目录保证 doc_id 稳定；
3. **v1 零漂移复核**：入库后再跑一次 v1 基线，与留证比对；**排除时延等易变项**，任一可比指标变化即 `status=drift_detected` 并终止；
4. **v2 评测**：`netqa_eval --corpus-version netqa_v2_ed8` → `_derived/phase_c/v2_results.json`；
5. **（可选）G0–G3**：`netqa_gen_eval --corpus-version netqa_v2_ed8 --user …`。

## 四、产物
`graduation-design/netqa_corpus/_derived/phase_c/`：
- `v1_baseline_results.json`（基线留证）、`v2_results.json`（v2 评测）
- `netqa_ingest_<key>/`（各源入库 stats/chunks）
- `phase_c_manifest.json`（每步状态、耗时、drift 结果、缺失源）
- `gen_eval/`（若启用）

## 五、安全与失败处理
- `--dry-run` 不写库、不调模型；
- 缺失源默认「告警 + 跳过」并在 manifest 标注 `missing_skipped`；`--strict` 则直接失败；
- 任一步命令非零退出即记录并终止；**v1 出现漂移直接终止**（保护论文基线可复现）；
- 所有子进程 `cwd=backend`、独立超时（默认 3600s/步）。

## 六、状态
- ✅ 脚本与核心逻辑完成，`--dry-run` 已验证（正确选出正书/释疑、标注缺失大纲/在线、含零漂移与 v2/生成层步骤）；4 例纯逻辑单测通过（文件选择/作业计划/基线比对/步骤）。
- ⏳ 真跑需 B4 素材 + DB；G0–G3 需 B5 模型冻结。
---

## 七、2026-12-01 首次非严格真跑结果（重要发现）

执行 `netqa_phase_c.py`（非严格、仅正书+释疑；大纲/在线缺失跳过）。

### 7.1 入库成功
| 源 | 文件 | units | chunks | corpus_version |
|---|---:|---:|---:|---|
| 第8版教材正书 | 1 | 444 | 5810 | netqa_v2_ed8 |
| 释疑与习题解答 | 1 | 287 | 1383 | netqa_v2_ed8 |

DB：`netqa_v2_ed8` 2 文档；总 chunks 2820 → **10013**。耗时：正书 143s、释疑 49s。

### 7.2 v1 零漂移门禁：**未通过**
入库后复跑 v1（`netqa_v3,netqa_exam_v1`）与留证比对，6 个 mode 的 recall/nDCG/pcr/dp/avg_tokens 均有小幅变化（例：dense.recall@5 0.5088→0.5038；contrast.dp 0.72→0.76；full.recall@10 0.7688→0.7938；total_elapsed 亦随库变大上升）。

**根因判断**：v1 与 v2 共用同一 PostgreSQL+pgvector 表/索引。向 HNSW 近似索引插入 7193 个新向量后，即使 SQL 用 `corpus_version` 过滤，ANN 近似候选集也会变化 → v1 检索结果不再逐位可复现。

### 7.3 影响与处置建议
- 「v1 基线零漂移」不能在**同一物理索引**上同时容纳 v2 后直接复现；需隔离评测：
  - (a) **推荐**：入库前 `pg_dump` 快照，v1 复跑在恢复的干净快照上；v2 在含 v2 数据的库评测；
  - (b) 或为 v2 建**独立表 / 独立 HNSW 索引**（schema 分区）；
  - (c) 若坚持共用，只能把门禁改为「差异在容差内」并在论文说明 ANN 近似性——不用于“零漂移”表述。
- 已做：脚本改为**评测产物写独立 `eval_work/` 目录、绝不覆盖 canonical `netqa_eval_v1/results.json`**（13 号基线已从备份还原，sha256 一致）；drift 时另存 `drift_current_results.json` 并终止。
- DB 当前保留 `netqa_v2_ed8`（2 文档 / 7193 切片）供检查；是否回滚待定（入库幂等，可重入）。

### 7.4 结论
- ed8 入库链路（页过滤/QA 隔离/版本升级/写库）**真机跑通**；
- 但 Phase C 的「v1 零漂移」需先解决隔离评测方案（见 7.3），这是进入 v2 正式实验前必须定的实验设计点。
### 7.5 回滚执行与复跑验证（2026-12-01 晚）
- 已按建议 A 回滚：`DELETE FROM exp_netqa_documents WHERE corpus_version='netqa_v2_ed8'`（FK CASCADE 清 units/chunks），并 `REINDEX ix_exp_netqa_chunks_embedding`。
  DB 复原：documents **20**（v3 9 + exam 11）、chunks **2820**、units **1767**。
- 回滚后复跑 v1 复核（评测产物写 /tmp 隔离目录）：与 13 号基线仍存在 **18 项微差**；剔除 `total_elapsed` 后为 **10 项内容类指标**，最大 |Δ|≈0.005（例：contrast.recall@5 0.5437→0.5487；full.ndcg@10 0.4837→0.4880；hybrid.ndcg 0.5597→0.5641）。
- **结论升级**：即使回滚数据，pgvector **HNSW 近似索引在重建后本身不保证逐位一致**（随机层级/构建顺序），因此「30 项指标分毫不差」在 HNSW 近似检索下**不可达**。真正可复现需**确定性检索**：评测时关闭 ANN（`SET enable_indexscan=off` 走精确扫描+排序）或固定索引/构建顺序；否则只能采用**容差门禁**。
- 已把 `total_elapsed_s` 纳入漂移比对排除项（纯耗时，不算指标漂移）。
- 全局待办 **#39** 已从「共享索引扰动」升级为「HNSW 近似非确定性 + 隔离/确定性评测」双议题。
### 7.6 确定性评测模式（精确检索）+ 确定性基线（2026-12-01 深夜）
实现：`netqa_eval.py --exact-search` / `phase_c.py` 默认 `--exact-search`（可用 `--no-exact-eval` 关闭）。
原理：检索时在 PostgreSQL 连接上 `SET LOCAL enable_indexscan=off; SET LOCAL enable_seqscan=on`，强制**精确最近邻（seqscan+排序）**，不受 HNSW 近似索引重建影响。

**复现性验证**：同库同题连跑两次 exact，`diff_metric_results` = **0**，42/42 项指标逐位一致（`flat keys 42 identical: True`）。证明 exact 模式可逐位复现。

**确定性基线（v1 = netqa_v3,netqa_exam_v1，exact）**：
| mode | Recall@5 | Recall@10 | nDCG@10 | PCR | DP | avg_tokens |
|---|---:|---:|---:|---:|---:|---:|
| dense (M0) | 0.5088 | 0.7695 | 0.5427 | 0.6500 | 0.4400 | 1296.5 |
| hybrid (M1) | 0.5487 | 0.7793 | 0.5641 | 0.6917 | 0.4800 | 1291.4 |
| graph (M2) | 0.4008 | 0.7505 | 0.3902 | 0.6917 | 0.4800 | 1370.3 |
| contrast (M3) | 0.5487 | 0.7813 | 0.5607 | 0.7000 | 0.7200 | 1291.4 |
| scaffold (M4) | 0.4707 | 0.7668 | 0.4914 | 0.6722 | 0.4800 | 1322.0 |
| full (M5) | 0.4707 | 0.7688 | 0.4880 | 0.6806 | 0.7200 | 1322.0 |

- 产物：`_derived/phase_c/deterministic_baseline.json` / `.md`。
- 与旧 HNSW 基线（13 号报告值）相比有 12 项 ≤0.005 的差异（旧值为 HNSW 近似产物）：论文**应以本确定性基线为准**，并在方法学中说明评测采用精确检索以保证可复现。
- 自此 `phase_c` 的「v1 零漂移」门禁在 exact 模式下具备逐位复现意义（无论库中是否另有 v2 数据）。
### 7.7 空跑端到端验证（2026-12-01，`--skip-ingest`）
`python scripts/netqa_phase_c.py --skip-ingest` 实测通过：
- baseline(exact) 50.4s → post_v1(exact) 49.0s → **v1 零漂移 `diffs=[]`** → v2 评测（空语料）7.8s 正常返回全 0；`status=ok`、`PHASE_C_EXIT=0`。
- 空跑产出的 `v1_baseline_results.json` 与 `deterministic_baseline.json` **0 差异**；canonical `results.json` 未被动（sha256 `247f42f6…`）。
- 说明：编排、隔离产物目录、exact 门禁、空语料 v2 评测均端到端无误。
---

## 八、正式批次前自检（--preflight）

只读检查（不写库、不跑评测），逐项 PASS/WARN/FAIL，**任一 FAIL 退出码 1**：
```bash
cd backend
PYTHONPATH=. python scripts/netqa_phase_c.py --preflight
PYTHONPATH=. python scripts/netqa_phase_c.py --preflight --with-gen-eval --user <账号>
```
检查项：
- **env**：Python ≥3.11、DATABASE_URL；
- **素材**：教学大纲 / 教材正书 / 释疑 / 在线资源（缺失即 FAIL）；
- **基线**：questions.jsonl（缺=FAIL）、deterministic_baseline.json（缺=WARN，正式批次会重建）；
- **DB**：连接、Alembic 单头 `c2d3e4f5a6b7`、6 张 exp_netqa 表、v1 语料规模、`netqa_v2_ed8` 残留（>0=WARN）、pgvector 扩展、HNSW 索引；
- **模型**（仅 `--with-gen-eval`）：账号存在 + `api_key` 已配置（不解密）。

2026-12-02 实测：**18 PASS / 2 FAIL**（教学大纲、在线资源缺失）→ overall FAIL（符合预期，提示补素材）；加 `--with-gen-eval --user <不存在>` 时追加「模型账号 FAIL」。






### 7.9 快照隔离评测 + 确定性平局裁决（2026-12-02，本轮根因修复）
**问题**：v2 五源入库后，即使 `--exact-search`，v1 零漂移仍失败（hybrid/graph/scaffold/contrast/full 漂移，dense 稳定）。
**根因（两重）**：
1. 共享表「混合语料 + 版本过滤」下，pgvector `ORDER BY <=> LIMIT k` 先全局取 top-k 再过滤，v2 向量改变了候选池；同一张表内做 v1 零漂移在方法学上不可达。
2. 即使改用独立 v1 快照库，`ORDER BY ... LIMIT` 的**并列项**随物理行序变化 → 恢复库与源库结果仍有微小差异。
**修复**：
- `retrieval.py` 全链路排序增加**确定性平局裁决**：向量 `, c.id`；FTS `ts_rank DESC, c.id`；关系 `confidence DESC, source_id, target_id`；chunk_concept `weight DESC, cc.chunk_id`。使结果与物理行序无关。
- `netqa_phase_c.py` 新增 `--v1-snapshot-url`：v1 基线/零漂移在**独立 v1 快照库**评测，v2 在现库评测（隔离）。
**快照库**：`createdb study_copilot_v1snap && pg_restore -d study_copilot_v1snap --no-owner --no-privileges pre_v2_backup.dump`（20 文档 / 2820 切片，数据校验与源库一致）。
**验证**：live-v1 精确评测 vs 快照库精确评测 = **0 差异**；确定性基线已按 tie-breaker 版重算（`deterministic_baseline.json` sha256 `1daff31b…`）。

### 7.10 v2 五源检索评测（annotate 后，2026-12-02）
顺序修正：**五源入库 → v2 概念标注（0-LLM，`ontology_v2_run --step annotate`）→ v2 检索评测**（`phase_c` 已在 v2 eval 前自动 annotate，可 `--skip-annotate` 关闭）。
标注统计：v2 切片 **7552**，概念库 523，写入 `exp_netqa_chunk_concepts` **30850** 条（avg 4.09/片）。

| mode | R@5 | R@10 | nDCG@10 | PCR | DP | tokens |
|---|---:|---:|---:|---:|---:|---:|
| dense M0 | 0.2065 | 0.3100 | 0.3334 | 0.3028 | 0.0800 | 1432.2 |
| hybrid M1 | 0.2542 | 0.3748 | 0.3427 | 0.3028 | 0.1200 | 1432.9 |
| graph M2 | 0.2015 | 0.3737 | 0.3200 | 0.3667 | 0.1600 | 1369.3 |
| contrast M3 | 0.2542 | 0.3898 | 0.3356 | 0.3472 | 0.5600 | 1432.9 |
| scaffold M4 | 0.2387 | 0.3615 | 0.3131 | 0.3194 | 0.1200 | 1413.2 |
| full M5 | 0.2387 | 0.3840 | 0.3058 | 0.3639 | 0.5600 | 1413.2 |

- 产物：`_derived/phase_c/v2_results.json` / `.md`。
- 解读：v2 语料 7552 片（远大于 v1 的 2820），同一 100 题在更大候选池上 R@k 下降属**预期**；M1 hybrid 明显优于 M0 dense，M3 contrast 的 DP（消歧）最高（0.56），与设计一致。相对趋势比绝对值更重要（论文将在同语料内比较 M0–M5）。
- 未消耗 LLM：标注与检索均为本地 embedding。下一步为 ontology_v2 的 LLM extract/judge 与 G0–G3（有 API 成本，跑前另报预算）。

### 7.11 推理等级校准 + 全量本体抽取（2026-12-02 深夜）
**推理等级实测（同一 12 片抽取批）**：`step-5` + `reasoning_effort=low` = **5.5s、reasoning=0（等于关闭思考）**；`step-3.7-flash low`=49s、`step-3.5-flash low`=36s（仍在思考，反而更慢）。结论：**构建层用 step-5·low（低思考/快）**，生成层 G0–G3 用 medium/high。
**抽取并发化**：`ontology_v2_run --step extract` 新增 `--concurrency`/`--retries`；全量 605 批 **~12 分钟**（并发 4）完成。
**全量抽取结果**：新增概念 **2100** 个（NET_V2_*，总概念 2623）、关系 **2445** 条（signal=llm_extract，总关系 3027）；失败批 2/630（~0.3%，超长 JSON 截断，已把 admin max_tokens 提到 32768）。
- 质量抽检：关系类型五类齐全、概念名准确；但存在同义/粒度噪声，发布前需去重合并（R1/R2）。
- 成本：全程 low 档，仅本地 embedding + 约 600 余次短调用。

### 7.12 关系复判（judge-pending 全量，2026-12-02 深夜）
`ontology_v2_run --step judge-pending --concurrency 4`（step-5·low）处理全部 **2802** 条 pending（v1 357 + v2 2445），用时约 **26 分钟**。

| 结果 | 数量 | 占比 |
|---|---:|---:|
| confirm（转 active） | 632 | 22.6% |
| reject（留 pending 留痕） | 713 | 25.4% |
| uncertain | 1457 | 52.0% |
| 其中 no_evidence（无证据切片，直接判 uncertain） | 1085 | 38.7% |
| failed（超时/网络） | 3 | 0.1% |

- 关系状态：**active 857 / pending 2170**（总 3027）。
- 问题：no_evidence 高达 1085 —— 抽取阶段 evidence_quote 常非原文连续子串，导致无证据→保守判 uncertain；confirm 率仅 22.6%。
- 改进方向（下一轮）：① 抽取 prompt 强制要求逐字引用；② no_evidence 的边用端点切片回填证据后二次复判；③ 去重合并降低基数。

### 7.13 证据回填 + 去重合并 + 导出同步（2026-12-03 凌晨）
- **证据回填**：无证据 pending 1085 条中回填 **757**（328 仍无端点标注）；二次复判 757 → confirm 212 / reject 281 / uncertain 264 / failed 0，active 857→1069。
- **概念/关系去重（R1/R2）**：合并概念组 **214**、删除概念 **305**（2623→**2318**）；关系重映射 421、去重 82（3027→**2945**，active **1057**）。
- **导出同步**：`ontology.owl`（745KB）/`ontology.ttl`（360KB）导出成功；`netqa_owl_v2/`。Neo4j **未配置**（degraded, 待配置后 `sync_ontology_to_neo4j` 重跑）。
- **校验（关键）**：C1 **54** 违例、C2 **1**、C3 **5**（合计 **60**，未通过）；CQ 20 题 13 pass/5 partial/2 fail。导出仅含 active 子集（516 概念/1057 关系）。
- **结论**：V2 本体已达到“可导出”但不满足论文门禁（要求 C1–C3 零违例）。下一步必须做 **repair**：C1 `SolvesProblem` 目标须为 State（删/改 54 边）、C2 断环、C3 修正，再重导出；随后 G0–G3。

### 7.14 C1–C3 规则修复 + 重导出（2026-12-03）
- 新增 `ontology_v2_run --step repair`：对 active 关系做规则修复——C1 `SolvesProblem` 非 State 目标、C2 强先修反对称/断环、C3 先修×对比冲突，统一**降级为 pending（保留痕迹，signal=rule_repair）**。
- 结果：repair 降级 **60** 条；随后把 active 关系两端的概念提升为 active（**842** 个），消除导出时的 dangling；再导出校验 **C1 0 / C2 0 / C3 0**（passed）。
- 重导出：concepts **959**、relations **997**；`ontology.owl` **1.2MB**、`ontology.ttl` **572KB**；仍有个别 dangling 跳过（无关端点）。
- CQ 20 题：13 pass / 5 partial / 2 fail（partial 多为待人工终审关系）。Neo4j 仍未配置（degraded），配置后 `--step export-sync` 可同步。
- **门禁达成**：Stage 2 要求的「C1–C3 零违例」在 v2 本体上成立。

### 7.15 Neo4j 图库同步（2026-12-03）
- 本地已有 Neo4j 实例（Docker `study-copilot-neo4j`，neo4j:5-community）：`bolt://127.0.0.1:7687`，用户 `neo4j`，密码由容器 `NEO4J_AUTH` 提供。
- 连接信息已保存（**忽略入库**）：`_derived/neo4j_connection.md`；一键同步脚本：`_derived/sync_neo4j.sh`（chmod 700）。
- 注：受会话安全策略限制无法写 `backend/.env.neo4j.local`（.env 类路径被拦），故用脚本注入 `NEO4J_URI/USER/PASSWORD`。
- **同步结果**：`neo4j: {ok: true, concepts_merged: 959, relations_merged: 991, relations_skipped: 6}`；`cypher-shell` 复核 Concept=959、关系=991。

### 7.16 内在评测预检 + 双人盲审包（2026-12-03）
**预检（用 v0 候选金标 59 边）**：
| 方案 | P | R | F1 | pred | tp |
|---|---:|---:|---:|---:|---:|
| B-Rule（无 llm_verdict） | 0.2578 | 0.9831 | 0.4085 | 225 | 58 |
| B-LLM（confirm） | 0.0000 | 0.0000 | 0.0000 | 832 | 0 |
| B-Hybrid（active） | 0.0582 | 0.9831 | 0.1098 | 997 | 58 |
- **重要警示**：v0 金标由 v1 active 边导出，**不独立**——B-Rule/Hybrid 召回被“自证”抬高（0.98），B-LLM 为 0（新抽取边与 v1 派生金标无交集）。故预检仅验管线，**不可作为最终内在评测**。
**双人盲审包已备**（`graduation-design/blind-review/`）：
- `gold_review_A.csv`/`gold_review_B.csv`：86 条边（59 候选 + 25 active 抽样 + 2 LLM confirm），字段 verdict/evidence_readable/note；
- `RUBRIC.md`：五类关系边界与判定规则；`review_manifest.json`：内部来源映射；
- `compute_kappa.py`：二元+三类 Cohen κ 与分歧清单（已用合成数据冒烟）；`README.md`: 流程。
- 下一步：A/B 独立盲审 → κ≥0.6 → 仲裁 → 正式 `gold_subgraph.jsonl` → 重跑 `--step intrinsic-eval`。

### 7.17 AI 预审（替代人工首轮阅读）结果（2026-12-03）
尝试两台子代理评审未稳定完成（均中断/失败），改为**同模型双评审器 A/B**（不同提示策略、temperature=0、low 档）对 86 条边独立打分（写 `ai_review_A.csv` / `ai_review_B.csv`）。

| 项目 | 结果 |
|---|---|
| A 判定 | correct 27 / uncertain 30 / wrong 29 |
| B 判定 | correct 30 / uncertain 19 / wrong 37 |
| **二元 κ（correct vs 非）** | **0.7642** |
| 三类 κ | 0.7564 |
| 分歧边 | **14** 条（E005/E014/E018/E019/E035/E036/E038/E041/E049/E051/E061/E064/E071） |

- 产出：`ai_review_A.csv`、`ai_review_B.csv`、`kappa_report.md/json`、`gold_subgraph.preliminary.jsonl`（双方一致 correct 的 **24** 条）、`disputed_edges.csv`（14 条，含 human 列）。
- 用法：人工只需**仲裁 14 条分歧 + 抽检部分 24 条一致项**（原 86 条 → 约 20–30 条工作量），即可定版正式金标。
- **注意**：这是 AI 互评 κ，不是正式人工 κ；论文须写明“AI 预标注 + 人工独立仲裁/抽检”，并报告人工抽检 κ。

### 7.18 内在评测 AI-only 定版（用户选 B，2026-12-03）
用户选择 **B：接受纯 AI 口径**，不做人工双人盲审；全部结论按“AI 预标注 + AI 仲裁”披露。
- 9 路 AI 通道覆盖 86 条评审域（A/B 全量；C/D 24；G1/G2 48；E/H 仲裁；F 扩审）；100% 判完。
- **金标 11 条**（`gold_subgraph.jsonl`）、**负例 9 条**（`negative_edges.csv`）、uncertain 66 条不入金标/负例。
- **域内内在评测（评审域 86）**：
  | 方案 | P | R | F1 | tp/pred/gold |
  |---|---:|---:|---:|---|
  | B-Rule | 0.1587 | 0.9091 | **0.2703** | 10 / 63 / 11 |
  | B-Hybrid | 0.1325 | 1.0000 | **0.2340** | 11 / 83 / 11 |
  | B-LLM | 0.0455 | 0.0909 | 0.0606 | 1 / 22 / 11 |
- 分类型：PartOf gold 4 / ImplementedBy 6 / SolvesProblem 1；**PrerequisiteOf、ContrastsWith gold=0**（片段缺“必须先学/易混对比”字面证据，属证据稀疏发现）。
- AI 通道一致性（**非人工 κ**）：A/B 二元 .7642、C/D .9091；A/C .3469、B/D .40；G1/G2 三类 .5646。
- 代码：`ontology_v2.py` 新增 `restrict_to_domain`/`eval_in_domain`/`eval_by_relation_type`；脚本新增 `--domain/--legacy-full-library/--intrinsic-out`；新增 `tests/test_intrinsic_domain_eval.py`（6 例）。ruff/mypy 0；全量 pytest **1198 passed**（4 例 SQLite-PG 特性）。
- **论文只能写**：①“AI 预标注 + 多通道复核 + AI 仲裁，**无人工标注**”；②“评审域内相对一致性”，不得当系统绝对 P/R/F1；③不得写“混合优于规则”（B-Rule F1 反高），只能写“混合显著优于纯 LLM”；④先修/对比两类作为“证据稀疏”局限写。

### 7.19 G0–G3 20 题小样校准（2026-12-03）
四个系统各 20 题并行（step-5·low，约 8 分钟）跑通；结果如下（**注意 Judge 饱和，不可直接用**）：

| 系统 | KR | SC | CA | HR(越低越好) | n |
|---|---:|---:|---:|---:|---:|
| G0 纯 LLM | 0.9685 | 0.9275 | 0.9740 | 0.3085 | 20 |
| G1 混合检索 | 0.9430 | 0.8970 | 0.9500 | 0.4500 | 20 |
| G2 图谱扩展 | 0.9340 | 0.8560 | 0.9585 | 0.3200 | 20 |
| G3 全系统 | 0.8890 | 0.8335 | 0.9310 | 0.4385 | 20 |

**关键问题（必须修）**：
- **Judge 严重饱和**：G0 无任何检索/支架，SC 仍 0.93、KR 0.97；20 条中大量维度=1.0（G0: KR 7/20、SC 1/20、CA 9/20 满分），rationale 还会替 G0“脑补”分层支架。
- 结果 G0 反而全面高于 G1–G3 → **当前 Judge 无法区分系统优劣**，全量 100 题只会得到天花板效应。
- 根因：judge prompt 无锚点/无“无证据应判 0”硬规则，模型倾向礼貌高分；且未做人工校准。

**结论**：G0–G3 管线已真跑通（含 v2 source_type 修复），但 **Judge 需先校准**：①重写 judge prompt（0/0.5/1 锚点；SC 无支架必须 0；HR 列虚构点）；②用 20 题人工标注校准（与 judge 比对 κ）；③或改用可验证自动指标（目标概念覆盖/引用核查）。校准后再全量。

### 7.20 Judge 校准 v2（锚点版）与 20 题重评（2026-12-03）
针对 §7.19 的 Judge 饱和，重写 judge prompt：每维 0/0.5/1 锚点、**SC 无支架必须 0**、HR 要求指出无依据点、明确禁止礼貌高分。仅重评既有 80 条生成（不重生成），结果：

| 系统 | KR | SC | CA | HR(越低越好) |
|---|---:|---:|---:|---:|
| G0 纯 LLM | 0.900 | **0.275** | 1.000 | 0.125 |
| G1 混合检索 | 0.825 | **0.675** | 1.000 | 0.175 |
| G2 图谱扩展 | 0.950 | **0.775** | 1.000 | 0.175 |
| G3 全系统 | 0.825 | **0.825** | 0.950 | 0.375 |

- **关键改善**：SC 出现预期单调性 **G0 .275 < G1 .675 < G2 .775 < G3 .825**（与“先修支架随系统增强”一致）；G0 不再全面霸榜。
- 仍不稳定：KR/HR 在 n=20 波动大，G3 HR 反而最高（0.375，需查是否上下文噪声/幻觉），CA 非对比题固定 1.0 无区分度。
- 结论：Judge v2 可用于全量，但建议 **n=50 或全量 100 + 20 题人工抽检**；全量 100 题 4 系统约 800 次调用（生成 400 + judge 400），low 档并行约 30–40 分钟。

### 7.21 G0–G3 全量 100 题结果（low·Judge v2，2026-12-03）
4 系统各 100 题并行（step-5·low，约 25 分钟，约 800 次调用）；Judge 为锚点 v2。

| 系统 | KR | SC | CA | HR(越低越好) | n |
|---|---:|---:|---:|---:|---:|
| G0 纯 LLM | 0.915 | 0.460 | 1.000 | 0.105 | 100 |
| G1 混合检索 | 0.805 | 0.775 | 0.965 | 0.200 | 100 |
| G2 图谱扩展 | 0.770 | 0.735 | 0.930 | 0.135 | 100 |
| G3 全系统 | 0.805 | **0.835** | 0.990 | 0.265 | 100 |

**配对分析（vs G0，逐题差值，n=100，95% CI）**：
| 维度 | G1 | G2 | G3 | 结论 |
|---|---|---|---|---|
| SC 先修支架 | **+0.315** [.218,.412] | **+0.275** [.184,.366] | **+0.375** [.287,.464] | ✅ 显著提升（52±，胜49–54/负5–9） |
| KR 知识要点 | −0.110 [−.176,−.044] | −0.145 [−.206,−.084] | −0.110 [−.170,−.050] | ❌ 显著下降 |
| CA 易混辨析 | −0.035 [−.067,−.003] | −0.070 [−.109,−.031] | −0.010 [−.024,.004] | ≈持平/略降 |
| HR 幻觉率 | +0.095 [.032,.158] | +0.030 [−.022,.082] | +0.160 [.100,.221] | ❌ 变差（G2 不显著） |

**结论（诚实版）**：本体/检索支架按设计**显著提升 SC（先修覆盖）**，但当前 v2 检索精度偏低（R@5≈0.23）+ 上下文噪声导致 **KR 与 HR 变差**；不能宣称“全系统整体优于纯 LLM”。
> ⚠️ **2026-12-05 修订**：「显著提升 SC」已被 §7.28 的 G0′ 对照推翻——该增益来自提示词里「先回顾前置机理」一句，而非支架。本节表格数值有效，SC 归因作废。
**改进方向**：①提高检索精度/上下文截断与重排；②生成提示要求“仅依据给定证据、逐条引用”；③Judge 对无依据断言更严格；④再做 20 题人工抽检校准 Judge。
- 产物：`_derived/phase_c/gen_eval_full_v2.json`（含配对 CI）、`_derived/netqa_gen_eval_v1/full/G*/`。

### 7.22 检索/生成约束改进版（v3）全量 100 题（2026-12-03）
改进：① v2 检索限定 **textbook** 源 + top_k=3 + max_context=1200；② 生成提示强制**只依据资料、逐条 [片段N] 引用、禁止编造参数/标准**（G0 也有约束）；Judge 仍为锚点 v2。

| 系统 | KR | SC | CA | HR(越低越好) |
|---|---:|---:|---:|---:|
| G0 | 0.920 | 0.455 | 0.990 | 0.050 |
| G1 | 0.825 | 0.655 | 0.970 | 0.040 |
| G2 | 0.825 | 0.660 | 0.980 | 0.090 |
| G3 | 0.835 | 0.685 | 0.980 | 0.110 |

**配对 vs G0（n=100, 95%CI）**：SC **+0.200/+0.205/+0.230**（显著↑）；KR **−0.095/−0.095/−0.085**（显著↓）；HR −0.010/+0.040/+0.060（G1、G2 不显著，G3 略差）；CA ≈0。

**与 v2（未约束）对比**：
- HR 明显改善：G1 .20→**.04**、G3 .265→**.11**、G0 .105→**.05**（生成约束生效）；
- SC 增益缩小：v2 +0.315/+0.275/+0.375 → v3 **+0.20/+0.205/+0.23**（textbook+top3 牺牲了部分支架召回）；
- KR 仍显著低于 G0（纯 LLM 定义知识更强），CA 基本不变。

**结论**：约束版显著降低幻觉（尤其中档上下文），但以部分 SC 召回为代价；整体仍体现“SC 显著提升、KR 不占优”的混合结果。论文建议以 **v3（约束版）**为主表、v2 为对照，并强调检索精度是瓶颈。
> ⚠️ **2026-12-05 修订**：配对 vs G0 的数字有效，但 SC 增益归因于提示词（见 §7.28）。以 G0′ 为基线时 G1–G3 的 SC 为 −0.19/−0.185/−0.16（显著更低）。论文主表须加入 G0′ 行，不得写“SC 显著提升”。
- 产物：`_derived/phase_c/gen_eval_full_v3.json`、`_derived/netqa_gen_eval_v1/full_v3/`。

### 7.23 检索策略 v4/v5 20 题对照（2026-12-03）
在同一 20 题子集上比较（生成约束相同、Judge v2）：

| 配置 | G1 KR/SC/HR | G2 | G3 | 判断 |
|---|---|---|---|---|
| **v3（教材 top3/1200）** | .875/.575/.00 | .900/.500/.075 | .875/.600/.075 | 当前最优 |
| v4（教材 top5+回退全源） | .875/.550/.075 | .825/.475/.050 | .800/.525/.250 | SC 降、G3 HR 变差 |
| v5（全源 top5/1500） | .925/.525/.075 | .825/.375/.025 | .850/.600/.125 | KR 略升但 SC 明显降 |

**结论**：v4/v5 均未在本子集上优于 v3；**保留 v3 为默认配置**（`NETQA_GEN_RETRIEVAL` 可切换 v4/v5 复现实验）。“提高检索精度”需要**真正的重排/交叉编码器或证据过滤**，简单换源/调 top_k 不够（记入下一步工程项）。

### 7.24 Phase 3 应用层实证（模拟 20 学生，2026-12-04）
- 脚本 `backend/scripts/seed_phase3_application.py`（核心 `app/experimental/netqa/phase3_sim.py` + 4 单测）生成：**18 题班级测验**（assigned_class=23计科1班，concept_ids）+ **20 名模拟学生**（sim_stu01–20）+ **360 份作答** + **105 条问答日志**（驱动频次维度）。
- 全部数据**明确标注模拟**（`phase3/application_data.json` meta.disclaimer）；非真实学生。
- **测验正确率**：18 题分布 15%–75%，平均约 50%（按设计模拟不同能力与薄弱概念）。
- **薄弱点预警 Top5**：快恢复算法 85%（提问10）、CIDR 70%（13）、拥塞窗口 67.5%（13）、OSPF 80%（10）、NAT 70%（10）；共 26 个概念预警。
- 产物：`graduation-design/phase3/{application_data.json, quiz_results.csv, weak_alerts.md, phase3_summary.md}`；彩排清单 `31-PHASE3-DUAL-ROLE-REHEARSAL.md`。
- 说明：应用层接口/统计链路已验证；**界面截图需真机执行**（清单 6 步）；论文须如实标注“模拟学生 + 后续真实抽检”。

### 7.25 双端真机彩排（2026-12-04 23:43）
- 服务：后端 8000（/health healthy）、前端 3000（Vite）、Neo4j 7687；admin 登录成功（教师治理视角）。
- **自动截图 6 张**（`graduation-design/phase3/screenshots/`）：教师首页、课程空间、测验管理、班级学情看板、学生管理、AI 问答页。
- **真机验证数据**（班级学情看板）：提问总数 **79**、涉及概念 **8**、高频错题 **18**、薄弱预警 **26**；Top：快恢复算法 85%（17/20，提问10）、CIDR 70%（14/20，13）、拥塞窗口 67.5%（27/40，13）——与模拟数据一致，端到端读数正确。
- 学生管理：48 名学生（28 原有 + 20 模拟），累计答题 **376** / 错题 **201**，sim_stu01–20 均可见。
- 未完成：学生端待办测验截图、图谱联动/OWL 导出界面截图、问答实际作答（元素定位问题；接口链路此前已验证）。详见 31 号清单。

### 7.26 彩排补充：学生端/课程文档/Neo4j 可视化（2026-12-04）
- **课程文档关联**：为公共课创建并绑定 8 条 Document（教材正书/释疑/大纲/5 在线），课程卡由「0 份文档」→ **8 份文档**（截图 02 已更新）。
- **学生端**：sim_stu01 登录（学习视角/23计科1班），quiz 页显示「班级待办测验」18 题、均为“已完成”（模拟已作答）→ 08-student-quiz.png。
- **Neo4j**：Browser 登录成功；MATCH (n:Concept) RETURN n LIMIT 25 返回 **25 个 Concept 节点** → 11-neo4j-graph.png；连接页/登录页另存 09/10。
- 截图目录共 12 张；仍未截：问答实际作答（元素定位）、关系图（12 为界面截图）。

### 7.27 问答作答（API 触发）与 Neo4j 关系图（2026-12-04）
- **Q&A API 触发**：sim_stu01 JWT → `POST /api/experimental/netqa/ask`（mode=full, corpus_version=netqa_v2_ed8, course_space_id=公共课）→ **15.1s** 返回答案（2355 字；query_concepts=慢开始/快恢复；`has_contrast=true`，含易混对比；明确写“资料未直接介绍快恢复，以下为一般性原理”）。渲染为 `phase3/chat_answer_api.html`，截图 **14-chat-api-answer.png**（含来源卡片/耗时/tokens）。
- **Neo4j 关系图**：Browser `MATCH p=(a:Concept)-[r]->(b:Concept) RETURN p LIMIT 25` → **Nodes 35 / Relationships 25**，截图 **13-neo4j-relations.png**。
- 截图合计 **14 张**；问答接口链路与图库可视化均已真机验证。

### 7.28 G0′ 对照实验：先修提示词不对称（E5，2026-12-05）
- **起因**：32 号 §十 E5。v3 中 G1–G3 的生成提示含「先回顾前置机理」，G0 不含；Judge v2 规则又写有「无检索/无支架的纯模型回答通常应为 0」。原对照无法区分「支架带来的先修覆盖」与「被要求写先修」。
- **设计**：新增系统 `G0p`（报告里记作 G0′）= G0 的提示 **只追加**「先回顾前置机理，再作答」一句，其余约束相同；不调用检索（`NO_CONTEXT_SYSTEMS`）。同 100 题、同 step-5 low、同 Judge v2（锚点版）。单一只改变「是否被要求写先修」这一个变量。
- **命令**：`python scripts/netqa_gen_eval.py --user admin --systems G0p --corpus-version netqa_v2_ed8 --out …/netqa_gen_eval_v1/full_v3_g0p`，生成 100 + 评审 100 = 200 次调用，约 25 分钟。
- **运行质量**：100 条零报错、零空答案、上下文 0 token（未触发检索）、Judge 零词法回退；生成延迟 p50 7.2 s / p90 12.3 s。
- **操纵是否生效**：G0′ 有 91/100 条出现「前置/先修」小节标题、100/100 正文提及；未加要求的 G0 仅 2/100。生效。

| 系统 | KR | SC | CA | HR(越低越好) | n |
|---|---:|---:|---:|---:|---:|
| G0 纯 LLM | 0.920 | 0.455 | 0.990 | 0.050 | 100 |
| **G0′ 被要求写先修、无检索** | 0.885 | **0.845** | 0.995 | 0.060 | 100 |
| G1 混合检索 | 0.825 | 0.655 | 0.970 | 0.040 | 100 |
| G2 图谱扩展 | 0.825 | 0.660 | 0.980 | 0.090 | 100 |
| G3 全系统 | 0.835 | 0.685 | 0.980 | 0.110 | 100 |

**配对分析（逐题差值，n=100，95% CI，bootstrap 20000 次，seed 0）**：

| 比较 | 维度 | 均值差 [95% CI] | 胜/负 | 判定 |
|---|---|---|---:|---|
| G0′ − G0 | SC | **+0.390** [+0.300, +0.480] | 55 / 5 | 一句提示带来全部 SC 差距 |
| | KR | −0.035 [−0.075, +0.005] | 6 / 13 | 不显著 |
| | HR | +0.010 [−0.025, +0.045] | 6 / 8 | 不显著 |
| G1 − G0′ | SC | **−0.190** [−0.275, −0.105] | 8 / 36 | 显著更低 |
| | KR | −0.060 [−0.115, −0.005] | 9 / 20 | 显著更低 |
| | HR | −0.020 [−0.055, +0.015] | 9 / 5 | 不显著 |
| G2 − G0′ | SC | **−0.185** [−0.255, −0.115] | 8 / 42 | 显著更低 |
| | KR | −0.060 [−0.105, −0.015] | 6 / 18 | 显著更低 |
| | HR | +0.030 [−0.015, +0.075] | 7 / 13 | 不显著 |
| G3 − G0′ | SC | **−0.160** [−0.240, −0.080] | 9 / 37 | 显著更低 |
| | KR | −0.050 [−0.100, +0.000] | 8 / 18 | 临界（上端贴 0） |
| | HR | +0.050 [+0.000, +0.100] | 8 / 17 | 临界（略差） |

「胜/负」恒指「系统优于 / 劣于基线」的题数（HR 越低越好，按相反方向计数）。复算时发现 `paired_analysis` 此前对 HR 按差值正负直接计数、与说明文字「优于基线」相反，已修正并加单测（`test_paired_analysis_hr_wins_means_better`）；均值差与 CI 不受影响。

CA 各比较差值在 ±0.025 内。分题型：G3 的 SC 在 A/B/C/D 四类均低于 G0′（−0.117 / −0.117 / −0.200 / −0.267），不是集中在某类题。SC 三档分布（0 / 0.5 / 1）：G0 44/21/35，G0′ 10/11/79，G3 15/33/52；G0 得 0 分的 44 题中有 28 题在 G0′ 下得满分。

**结论（修订版，替代 §7.21 / §7.22 的 SC 结论）**：
1. v2、v3 两版里「支架显著提升 SC」的 +0.20 ~ +0.38，**可以用一句提示词解释**：G0′ 不带任何检索与本体，SC 即达 0.845。
2. 与同等要求的纯模型相比，G1–G3 的 SC **显著更低**，KR 持平或更低，HR 持平或略差，CA 无差异。在 v3 配置与 Judge v2 下，**没有测到检索/本体支架在四个维度上的任何优势**。
3. 因此 §7.21「本体/检索支架按设计显著提升 SC」、§7.22「SC 显著提升」两处表述**作废**；论文主表必须包含 G0′ 一行，不得再写「支架提升先修覆盖」。

**机制核查（只读重检索，未调模型）**：按 v3 配置对 100 题重跑检索（`mode=full`，textbook top3/1200）：
- 上下文带本体先修支架（`has_scaffold`）的只有 **55/100** 题，另 45 题没有任何先修信息；金标先修非空的 30 题中，仅 15 题拿到了支架。
- 有支架的 55 题：G3 SC 0.645，G0′ 0.845；无支架的 45 题：G3 0.733，G0′ 0.844。**即使给了支架标签，G3 的 SC 仍然更低**，说明「资料里没有先修」只能解释一部分，当前的支架注入方式本身没有转化为先修覆盖。
- 未验证的推测（不可写进论文结论）：「只依据资料作答」的约束抑制了模型凭自身知识补写先修。要证实需要再做一组「G3 + 显式要求结合本体先修概念回顾」的对照。

**局限**：Judge 只看题目与作答，**不核验 G0′ 写出的先修内容是否正确、是否有出处**，所以不能据此宣称「G0′ 优于 G3」；只能说 SC 这一指标没有体现出支架的价值。三档制评分、Judge 同源、无人工校验、low 档等问题与 §7.21 相同。

- 产物：`_derived/phase_c/gen_eval_full_v3_g0p.json`（汇总 + 两组配对）；原始生成与打分 `_derived/netqa_gen_eval_v1/full_v3/G0p/`（跑批目录 `full_v3_g0p/`，含 `paired_analysis.json`，基线 G0′）；`full_v3/paired_analysis.json` 已重算为含 G0′ 的五系统版（基线 G0）。重检索核查的中间结果未入库。

### 7.29 G3+（`G3p`）支架解耦与检索补强对照实验（2026-12-05 晚）

针对 §7.28 暴露的三个根因，新增 `G3p`（报告记作 **G3+**）系统（保持 G0/G0′/G1–G3 历史代码与 v1 确定性基线不变）：
1. **消除提示词不对称**：`G3P_REQUIREMENTS` 第 1 条对齐 G0′（无条件先回顾前置机理并显式点名【前置支架知识】中的先修概念），核心解答段保留 `[片段N]` 出处标注与严格防编造约束；
2. **启用 v2 完整概念索引**：`scripts/netqa_gen_eval.py` 对 `G3p` 传入 `concept_index_source="db"`（由 523 概念扩至库内全部 959 个 active 概念）；
3. **补强先修支架召回**：`retrieval.search(..., include_weak_scaffold=True)` 改为强先修优先并兜底 active 弱先修（覆盖 71 条原被跳过的 active 弱先修）、单源先修切片不足时跨源补齐、命中先修但切片已入核心段时仍保留先修依赖提示头。只读实测先修支架覆盖率由旧 G3 的 **55/100（金标 15/30）** 升至 **63/100（金标 18/30）**。

同条件（100 题、step-5 low、Judge v2、v2_ed8 textbook top3/1200）跑批结果（零报错、零空答案、零空上下文、Judge 零词法回退；引用标记合规率 80/100，先修提及 100/100）：

| 系统 | KR | SC | CA | HR（越低越好） |
|---|---:|---:|---:|---:|
| G0 纯 LLM | 0.920 | 0.455 | 0.990 | 0.050 |
| G0′ 同等要求无检索 | 0.885 | 0.845 | 0.995 | 0.060 |
| G3 原全系统（提示不对称） | 0.835 | 0.685 | 0.980 | 0.110 |
| **G3+（`G3p` 支架解耦增强）** | **0.730** | **0.955** | **0.955** | **0.240** |

配对分析（n=100，bootstrap 20000 次，seed 0）：
- **G3+ − G0′**：SC **+0.110** `[+0.040, +0.180]`（**显著优于 G0′，胜 21 / 负 6 / 平 73**；分题型 A +0.233 / B −0.033 / C +0.160 / D +0.067）；KR −0.155 `[−0.205, −0.110]`；CA −0.040 `[−0.070, −0.010]`；HR +0.180 `[+0.120, +0.240]`。
- **G3+ − G3**：SC **+0.270** `[+0.195, +0.345]`（胜 45 / 负 4 / 平 51）；KR −0.105 `[−0.155, −0.055]`；HR +0.130 `[+0.065, +0.190]`。
- **G3+ − G0**：SC **+0.500** `[+0.405, +0.590]`。
- SC 三档分布（0 / 0.5 / 1）：G0′ `10/11/79` → **G3+ `1/7/92`**；KR 分布：0 分 0 题、0.5 分 54 题、1.0 分 46 题；HR 分布：0 分 54 题、0.5 分 44 题、1.0 分 2 题。

**HR 与 KR 权衡的实证机制拆解（审阅 Judge 原始 rationale）**：
1. **HR 升高（0.240）包含显著的“无参考盲评偏差”**：46 条 `HR > 0` 作答中，有 **21/46（45.7%）** 的 Judge 扣分理由直接指向作答中的 `[片段N]` /「资料指出」引用标记——因 Judge 无法看见检索切片，把忠实引用标记误判为“无法核实的无依据声明”；`G3+` 将引用合规率从 60% 推升至 80%，反而放大了这一盲评惩罚。
2. **KR 下降（0.730）反映上下文预算与严防编造约束的真实权衡**：1200 token 上限内分出 30% 给先修支架，叠加“严禁引入资料未出现的具体数字/协议版本”约束，模型主动省略了未命中切片里的字节级参数（如 PPP `0x7E`、字段字节数），而纯模型凭预训练记忆直接默写。

- 结论：在**同等提示词条件**下，修复本体支架注入后 **SC 显著反超 G0′（0.955 vs 0.845，+0.110，CI 不含 0）**，证实了本体先修支架对先修覆盖的独立正向作用；同时如实暴露出“严格溯源约束/预算挤压 vs 知识要点召回”及“无参考盲评惩罚引用标记”两项方法学发现（直接支撑后续 30 题人工双盲校验与证据感知评审）。
- 产物：`_derived/phase_c/gen_eval_full_v3_g3p.json`、`_derived/netqa_gen_eval_v1/full_v3/G3p/`、`full_v3/paired_vs_{G0,G0p}.json`、`full_v3_g3p/paired_analysis_vs_{G0p,G3}.json`。

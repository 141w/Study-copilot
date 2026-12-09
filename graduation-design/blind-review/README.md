# 盲审包（9 路 AI 通道：7 路评审 A/B/C/D/F/G1/G2 + 2 路仲裁 E/H）

> 本目录所有判定均由 AI 评审通道与 AI 仲裁通道产出；金标、负例、一致性与评测数字均来自 AI 通道产物。口径详见 `ARBITRATION_SPEC.md`。

## 1. 文件表

### 本阶段产物

| 文件 | 用途 |
|---|---|
| `gold_subgraph.jsonl` | 正式金标子图，11 条 `correct` 边；字段含 `source_id/target_id/relation_type/edge_id/review/channels/pool`，`channels` 按各边实际参与通道逐条回填 |
| `negative_edges.csv` | 封闭域评测负例，9 条 `wrong` 边；`source_file` 标注来源表（adjudication.csv 6 条 / adjudication_rest.csv 3 条） |
| `kappa_ai.json` / `kappa_ai.md` | AI 通道间一致性报告（κ 与一致率），含样本量 n、抽检命中率、一起错清单与评审域偏差声明 |
| `compute_kappa_ai.py` | 可复现 κ 计算脚本，从各评审 CSV 读取判定并生成上述两个报告文件 |
| `intrinsic_eval_fixed.json` | 用 11 条正式金标重跑的内在评测结果：三口径 P/R/F1/tp/pred/gold、`by_relation_type` 五类分解、`unrestricted_legacy` 全库对照与偏差声明 |
| `disputed_edges.csv` | 14 条分歧边清单：A/B 原始判定、A/B 备注、AI 仲裁终判/备注/规则 |

### 评审输入与中间表

| 文件 | 用途 |
|---|---|
| `adjudication.csv` | 14 条分歧边的 AI 仲裁终判：correct 2 / uncertain 6 / wrong 6，含证据引文、备注、触发规则、四方原始判定 |
| `adjudication_rest.csv` | 48 条补审边的 AI 仲裁（H 通道）终判：correct 0 / uncertain 45 / wrong 3，含 G1/G2 原始判定与规则码 |
| `spotcheck.csv` | 10 条抽检边：A/B/C/D 判定、仲裁结论、`ab_hit`、`ai_all_wrong`、证据与备注 |
| `gold_candidates_extra.csv` | 14 条扩审边（F 通道）：correct 3 / uncertain 11 / wrong 0 |
| `ai_review_A.csv` / `ai_review_B.csv` | 既有 A/B 两路 AI 评审，覆盖全 86 条 |
| `review_manifest.json` | `edge_id` → `source_id/target_id/relation_type/source_set` 映射（评审域全集 86 条） |
| `ARBITRATION_SPEC.md` | 金标组装、负例口径与 κ 报告字段规范 |
| `RUBRIC.md` | 五类关系的方向与节点类型边界（判定细则） |

### channels/ 独立复核通道

| 文件 | 用途 |
|---|---|
| `SPEC.md` | C/D/G1/G2 通道评审规范、输出契约与判定纪律 |
| `blind_packet.md` | 24 条盲审包：端点、关系类型、教材片段（顺序打乱，不区分分歧/抽检） |
| `blind_packet_extra.md` | 14 条扩审边证据包 |
| `blind_packet_rest.md` | 48 条补审边证据包 |
| `channel_C_review.csv` / `channel_C_method.md` | 通道 C（规则清单逐项核对法）判定结果与方法留痕（24 条） |
| `channel_D_review.csv` / `channel_D_method.md` | 通道 D（证伪优先/反证法）判定结果与方法留痕（24 条） |
| `channel_G1_review.csv` / `channel_G1_method.md` | 通道 G1（按类型判据清单）判定结果与方法留痕（48 条） |
| `channel_G2_review.csv` / `channel_G2_method.md` | 通道 G2（两道门禁 + 证据动词法）判定结果与方法留痕（48 条） |
| `spotcheck_ids.json` / `extra_ids.json` / `rest_ids.json` | 抽检、扩审、补审边清单（固定种子分层抽样） |

### 历史文件（只读，严禁覆盖）

| 文件 | 说明 |
|---|---|
| `gold_subgraph.v0.jsonl` | v0 候选边原始集（59 条），由 v1 active 边导出，不是独立金标；**不得覆盖** |
| `gold_subgraph.preliminary.jsonl` | 24 条初步金标快照（上一阶段评测口径）；**不得覆盖** |
| `compute_kappa.py` / `kappa_report.json` / `kappa_report.md` | 旧版 A/B 一致性 κ 脚本与产物，保留不改；新报告以 `compute_kappa_ai.py` / `kappa_ai.*` 为准 |

## 2. 方法

### 9 路 AI 通道（7 路评审 + 2 路仲裁）

| 通道 | 角色 | 输入范围 |
|---|---|---|
| A | 既有 AI 评审通道 | 全 86 条 |
| B | 既有 AI 评审通道 | 全 86 条 |
| C | 规则清单逐项核对法：依次核对方向、节点类型兼容、直接支持句、反证排查，再落判 | 24 条分歧 + 抽检 |
| D | 证伪优先（反证法）：先假定边不成立，逐条找反证理由，仅当理由被原文正面否定才判 correct | 24 条分歧 + 抽检 |
| E | AI 仲裁通道：对 14 条分歧边依据教材片段原文终判；仲裁不是投票，四方 2:2 或多数与片段相反时以片段为准 | 14 条分歧 |
| F | 扩审通道：对额外候选边复核 | 14 条扩审 |
| G1 | 按类型判据清单：五类关系各自的判据句（先修知识依赖 / 组成部分 / 解决异常状态 / 易混对比 / 机制到算法实现）逐项比对 | 48 条补审 |
| G2 | 两道门禁 + 证据动词法：先过端点类型门禁（HW/STATE/ALG/DS/CON/V2 前缀），再在片段内检索关系动词/结构 | 48 条补审 |
| H | AI 仲裁通道：对 48 条补审边依据片段原文终判 | 48 条补审 |

### 隔离与判定纪律

- C/D/G1/G2 互相不可见，也不得读取 A/B 结论、其他通道产物与历史金标；各通道只认片段字面证据，不引入学科常识补证。
- 逐边单次判定，无回看改判、无二次采样；temperature=0 等价。
- 仲裁以教材原文片段为准，不做投票：`correct` = 片段明确支持关系类型与方向；`uncertain` = 片段沉默（仅共现/使用/并列/推导/时序）；`wrong` = 片段给出反证（方向相反、器件当实现、协议当问题状态、并列当先修、子类当实现等）。

## 3. 结果

### 全域判定分布（86 条，100% 判完）

| 判定 | 条数 | 边 |
|---|---|---|
| correct | 11 | E020, E021, E033, E035, E044, E046, E061, E063, E069, E074, E078 |
| uncertain | 66 | 不入金标、不入负例，单独统计 |
| wrong | 9 | E010, E018, E019, E032, E036, E049, E051, E064, E080 |

### 分批复核结果

- **14 条分歧仲裁（E）**：correct 2（E035, E061）/ uncertain 6 / wrong 6。
- **10 条抽检**：命中 **6/10**（E020, E021, E046, E063, E069, E078）；AI 一起错（ai_all_wrong）4 条：
  - **E006**：片段归因于 cwnd/拥塞控制，未断言拥塞避免算法解决拥塞崩溃。
  - **E011**：两段分述 IGP/EGP，无二者横向易混对比句。
  - **E028**：片段支持由争用期推导帧长，但未构成先修知识依赖。
  - **E075**：首部属于 UDP 用户数据报格式，片段未断言首部是 UDP 协议的组成容器。
- **14 条扩审（F）**：correct 3（E033, E044, E074）/ uncertain 11 / wrong 0。
- **48 条补审（G1/G2/H）**：correct 0 / uncertain 45 / wrong 3（E010, E032, E080）。
- 正式金标 **11 条**；封闭域负例 **9 条**。

### AI 通道间一致性（κ 与一致率）

| 对照 | n | 二元 κ（correct vs 非） | 三类 κ |
|---|---|---|---|
| A_vs_B | 86 | 0.7642 | 0.7564 |
| C_vs_D | 24 | 0.9091 | 0.8681 |
| A_vs_C | 24 | 0.3469 | 0.2436 |
| B_vs_D | 24 | 0.4000 | 0.3077 |
| G1_vs_G2 | 48 | 0.0（退化，见下注） | 0.5646（po=0.9167, pe=0.8086） |
| H_vs_G1 | 48 | 0.0（退化，见下注） | 0.5646（po=0.9167, pe=0.8086） |
| H_vs_G2 | 48 | 0.0（退化，见下注） | 1.0000（po=1.0, pe=0.8828） |

> 退化说明：G1/G2/H 三路在 48 条上 correct 样本近乎缺失（G1 仅 1 条 correct，G2/H 为 0），二元口径下 po≈pe，κ 退化为 0；**该 0 不代表一致性差**，应看三类 κ：G1_vs_G2 与 H_vs_G1 为 0.5646，H_vs_G2 为 1.0000。G1/G2 四类分歧边为 E027、E034、E043、E085。

- A、B、C 三路在 24 条上完全一致：**7/24，一致率 0.2917**（一致率，非 κ）。
- 仲裁 vs A/B 二元共识（n=24）：一致率 **0.7500**（共识定义：A、B 同时判 correct 才记 correct）。

### 内在评测总体（11 条正式金标，评审域 universe=86）

| 口径 | P | R | F1 | tp | pred | gold |
|---|---|---|---|---|---|---|
| B-Rule | 0.1587 | 0.9091 | 0.2703 | 10 | 63 | 11 |
| B-LLM | 0.0455 | 0.0909 | 0.0606 | 1 | 22 | 11 |
| B-Hybrid | 0.1325 | 1.0000 | 0.2340 | 11 | 83 | 11 |

全库旧口径对照（`meta.unrestricted_legacy`，同一 11 条金标，预测集未与评审域求交）：

| 口径 | P | R | F1 | tp | pred | gold |
|---|---|---|---|---|---|---|
| B-Rule | 0.0444 | 0.9091 | 0.0847 | 10 | 225 | 11 |
| B-LLM | 0.0012 | 0.0909 | 0.0024 | 1 | 832 | 11 |
| B-Hybrid | 0.0110 | 1.0000 | 0.0218 | 11 | 997 | 11 |

### 按关系类型分解（B-Hybrid，域内）

| 关系类型 | universe_n | gold_n | pred_n | tp_n | P | R | F1 |
|---|---|---|---|---|---|---|---|
| PrerequisiteOf | 33 | 0 | 33 | 0 | 0.0000 | 0.0000 | 0.0000 |
| ContrastsWith | 9 | 0 | 8 | 0 | 0.0000 | 0.0000 | 0.0000 |
| PartOf | 16 | 4 | 16 | 4 | 0.2500 | 1.0000 | 0.4000 |
| ImplementedBy | 16 | 6 | 16 | 6 | 0.3750 | 1.0000 | 0.5455 |
| SolvesProblem | 12 | 1 | 10 | 1 | 0.1000 | 1.0000 | 0.1818 |

> PrerequisiteOf 与 ContrastsWith 的 gold=0，不是漏审：两类共 33 + 9 = 42 条已 100% 判完（双通道 + 仲裁复核），片段只有推导、时序、分述等内容，缺“必须先/在学习……之前”“区别/对比/不同”等关系表述，故无一条获原文明确支持，全部落为 uncertain 或 wrong。
> B-Rule / B-LLM 的分类型分解见 `intrinsic_eval_fixed.json` 的 `meta.by_relation_type`。

## 4. 评审域偏差声明

评审域 86 条中 83 条被 B-Hybrid 预测为 active，评审域几乎全是被预测为正的边；域内 P/R/F1 只能表述为“评审域内相对一致性”，不能当作系统绝对性能，也不能与文献 P/R/F1 直接横向比较。

## 5. 口径说明

- **E061 与 E063 同口径**：两条同 source（路由选择）、同 ImplementedBy、target 均为 `NET_ALG_` 算法节点（BGP / RIP），BGP 作为跨自治域具体路由协议实现路由选择，与 RIP 同口径，统一判 correct。
- **器件类 target 一律不判实现**：物理器件/安全系统（路由器、多播路由器、IDS 等）不计为 ImplementedBy 的实现端；E036、E049、E064、E032 均按此口径落为负例。
- 子类/变体（is-a）不构成机制到实现：E051（NAPT 是 NAT 的端口分类变体）落为负例。
- 目标非 State 不构成 SolvesProblem：E010（帧结束位置）、E080（拥塞控制机制概念）按 R3 落为负例。

## 6. 覆盖与局限

- 86 条评审域 100% 判完；`uncertain` 66 条不入金标也不入负例，单独统计。
- 本批全部判定来自 AI 通道：金标边为 AI 仲裁确认 correct 的边，负例边为 AI 仲裁确认 wrong 的边；每条金标边在 A/B 之外至少再经一路独立通道复核（C/D 或 F），并由 E/H 仲裁确认。
- 金标规模受复核样本限制，P/R/F1 数字随金标口径变化；跨批次比较时需对齐金标版本。
- `meta.gold_preliminary_24_snapshot` 存档上一阶段 24 条初步金标口径历史结果（B-Hybrid P=0.2892/R=1.0/F1=0.4486、B-Rule P=0.3175/F1=0.4598、B-LLM P=0.1818/F1=0.1739），仅作对照，不参与本次计算。

## 7. 复现命令

### 重算 AI 通道一致性报告

```bash
cd graduation-design/blind-review
~/miniconda3/envs/study-c/bin/python compute_kappa_ai.py
# 产出 kappa_ai.json 与 kappa_ai.md
```

### 用正式金标重跑内在评测

```bash
cd backend
PYTHONPATH=. ~/miniconda3/envs/study-c/bin/python scripts/netqa_ontology_v2_run.py \
  --step intrinsic-eval \
  --gold ../graduation-design/blind-review/gold_subgraph.jsonl \
  --intrinsic-out ../graduation-design/blind-review/intrinsic_eval_fixed.json
```

评测过程只读数据库（SELECT），不写入；`corpus_version` 与 v1 基线未改动。

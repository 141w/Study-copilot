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

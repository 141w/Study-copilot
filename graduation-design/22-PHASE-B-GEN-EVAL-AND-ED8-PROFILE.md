# Phase B · 生成层评测框架 + 第 8 版入库固化（2026-11-30）

> 对应 18 号计划 Phase B（12-07~01-10）寒假前置：**把实验脚本先写完测通，避免寒假跑批边写边返工**。
> 本阶段产出均为「框架 + 固化配置 + 模板」，**真实跑批依赖 B5 模型冻结**（本机暂无可用 Key）。

## 一、交付物

| # | 交付 | 文件 | 状态 |
|---|---|---|---|
| B-1 | G0–G3 生成层评测核心 | `backend/app/experimental/netqa/gen_eval.py` | ✅ 框架完成，9 例 Mock 单测通过 |
| B-1 | 评测 CLI（CWD 无关 + 断点续跑） | `backend/scripts/netqa_gen_eval.py` | ✅ `--mock` 冒烟通过（backend/ 与仓库根两处 CWD 均验证） |
| B-2 | 第 8 版入库固化配置 | `backend/app/experimental/netqa/ed8_ingest_config.py` | ✅ 页范围/跳过/QA 隔离纯函数 + 5 例单测 |
| B-3 | 双人盲审模板 | `graduation-design/23-BLIND-REVIEW-TEMPLATE.md` | ✅ |

## 二、G0–G3 系统映射

| 组 | 含义 | 检索 mode | 说明 |
|---|---|---|---|
| G0 | 纯 LLM | 无（llm_only） | 不检索、不注入本体，同题 G0 基线 |
| G1 | Hybrid RAG | hybrid | 向量 + 词法 RRF |
| G2 | 无向 GraphRAG | graph | 无向 2 跳邻域扩展（对照组） |
| G3 | 本体引导 | full | 有向先修支架 + 易混对比矩阵（本文方法） |

## 三、四维指标（0–1，HR 越低越好）

| 维度 | 含义 | 主要适用子集 |
|---|---|---|
| KR 知识要点召回 | 是否覆盖题目要求的关键知识点 | 全部 |
| SC 先修支架覆盖 | 讲解前是否回顾必要先修概念 | B（先修溯源） |
| CA 易混辨析准确 | 是否正确对比易混概念并指出差异 | C（易混对比） |
| HR 幻觉率 | 无据编造 / 事实错误比例（越低越好） | 全部 |

> 打分采用「LLM Judge（temperature=0，强制 JSON）+ 确定性词法代理兜底」双轨：Judge 输出非法或调用失败时，自动回退到概念名命中率等词法代理，保证不中断、可复现。

## 四、运行方式

```bash
cd backend
# 1) 冒烟：不连库/不调模型，验证管线与落盘（CI 可用）
python scripts/netqa_gen_eval.py --mock --limit 3 --out /tmp/gen_smoke

# 2) 校准 30 题：人工检查 Judge 是否合理（B5 冻结模型后）
python scripts/netqa_gen_eval.py --user <已配置Key的账号> --limit 30

# 3) 全量 100 题：中断后重跑自动跳过已完成项（JSONL 断点续跑）
python scripts/netqa_gen_eval.py --user <已配置Key的账号>
```

产物（默认 `graduation-design/netqa_corpus/_derived/netqa_gen_eval_v1/`，可用 `--out` 覆盖）：
- `generations.jsonl`：每条 (system, id) 的答案、上下文 token、时延、错误；
- `scores.jsonl`：四维评分 + 依据；
- `summary.json` / `summary.md`：按系统聚合均值（供论文第 6 章生成层对比表）。

## 五、第 8 版入库固化参数（ed8_ingest_config）

| 参数 | 值 | 说明 |
|---|---|---|
| content_range | 12–455 | 第 1–9 章正文核心 |
| skip_ranges | 1–11 / 456–471 / 472–482 / 483–485 | 前置页 / 附录A答案 / 附录B缩写 / 尾页 |
| chapter_count | 9 | 九章体系 |
| main_unit_type | section | 复用检索邻域扩展 |
| qa_isolation | 正则切分题干/解答 | 释疑题库：题干入 content，解答入 answer/analysis |

> 页码为**书页**；PDF 物理页偏移在入库脚本中换算。附录 B 仅用于别名映射校准，不进主检索库。

## 六、状态与后续
- ✅ 框架/配置/模板全部就绪，`--mock` + 单测已通；`ruff/mypy` 全绿。
- ⏳ 真实 G0–G3 百题跑批 **待 B5 主力模型冻结 + 真实 Key**（用户本机执行上面第 2/3 步）。
- ⏳ 入库脚本接入 `--profile ed8` 读取本配置（Phase C 落地）。
- ⏳ 盲审人员与金标子图按 23 号模板组织（B6）。
---

## 七、Phase C 前置联调（2026-11-30 续）

为让 Phase C 零返工，已把「ed8 入库接线」与「Judge 校准」提前联调打通（mock/单测验证，不依赖真实模型）：

### 7.1 ed8 入库接线（netqa_ingest.py）
新增参数：
```bash
python scripts/netqa_ingest.py --corpus <dir> --out <dir> --write-db --profile ed8 --page-offset <N> --qa-isolation --source-type textbook
```
- `--profile ed8`：按 ed8_ingest_config 过滤 PDF 物理页（跳过 1-11 前置页 / 456-471 附录A答案 / 472-482 附录B / 483-485 尾页），并自动把语料版本升为 netqa_v2_ed8；`--page-offset N` 用于把物理页换算成书页（book_page = physical_page - N，Phase C 用 3 页小样校准 N）。
- `--qa-isolation`：释疑/习题按 split_qa 把题干入 text（参与检索）、解答隔离入 ExpNetqaUnit.answer（不参与检索）。
- 底层 document_sources 的 read_pdf_source / extract_units_from_document / build_documents_for_sources 已支持 page_filter / max_pages / qa_isolation（默认值不变，向后兼容）。
- 教师端上传接口 `POST /api/teacher/ingest` 已透传 `profile / page_offset / qa_isolation`（并写入 IngestCorpusAction 审计）；`GET /api/teacher/ingest/meta` 返回 `profiles`，教师 UI 可直接触发 ed8 入库。

### 7.2 Judge 校准（netqa_gen_eval.py --calibrate）
```bash
python scripts/netqa_gen_eval.py --user <账号> --calibrate 30   # 真实校准 30 题
python scripts/netqa_gen_eval.py --mock --calibrate 3           # 冒烟
```
- `--calibrate N`：跑 N 题后额外输出 calibration.json / calibration.md：各维 n/mean/min/max/std、Judge vs 词法回退计数与比例、可疑信号（回退比例>0.3、某维方差为 0、KR 全 0 等），供人工判断 Judge Prompt 是否需调整。

### 7.3 联调验证
- 新增 tests/test_netqa_ed8_wiring.py（4 例：profile 页过滤 / 偏移 / QA 隔离 / PDF 页过滤）；tests/test_netqa_gen_eval.py 增补校准统计 3 例。
- `--mock --calibrate 3` 冒烟：产出 generations/scores/summary + calibration.json/md 正常。
- 全量 pytest 1177 passed / cov 76.6%、mypy 0、ruff 0。

### 7.4 仍属 Phase C（待 B5 / B4）
- 真实语料入库（需 B4 素材 + 3 页小样校准 --page-offset）。
- 真实 G0-G3 百题跑批与 30 题人工 κ（需 B5 模型冻结）。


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

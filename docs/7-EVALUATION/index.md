# Evaluation & Research Reports

检索质量、模型选型与横向对比的**结论型产物**归档处。方法怎么跑、门禁怎么接属于 [docs/4-DEVELOPMENT/retrieval-evaluation.md](../4-DEVELOPMENT/retrieval-evaluation.md)，本目录只放跑完之后的报告与判断。

## Reports

| Document | Scope | Status |
|---|---|---|
| [RAG检索评测报告-202609.md](RAG检索评测报告-202609.md) | 首轮检索评测体系全量结论：三数据集 × 多方法 + Agentic 特性量化 + RAGAS + 分块策略；含 P0 级 FTS 静默降级发现与三项止血修复 | 已交付（2026-09-24） |
| [EmbeddingGemma2与现用向量模型对比-202610.md](EmbeddingGemma2与现用向量模型对比-202610.md) | `google/embeddinggemma-2` 与生产向量模型 `text2vec-base-chinese` 的规格/证据/接入成本对照，及是否替换的判断 | 已交付（2026-10-13） |
| [comparison-with-open-notebook.md](comparison-with-open-notebook.md) | 与 Open Notebook 的定位、功能、架构、代码规模横向对比 | 早期对比（数字可能已漂移） |

## 数据与代码归属

| 类型 | 位置 |
|---|---|
| 评测代码与数据集适配 | `backend/evaluation/` |
| 方法级跑分归档（CI 环比数据源） | `backend/evaluation/results/` |
| 一次性跑分产物（不进门禁） | `scratch/` |
| CI 门禁 | `.github/workflows/retrieval-eval.yml` |
| Embedding 换代选型决策 | [docs/2-ARCHITECTURE/ontology-integration-plan.md](../2-ARCHITECTURE/ontology-integration-plan.md) §7.1 步骤 4 |

## 阅读顺序建议

1. 想知道**当前检索是什么水平、坑在哪** → RAG 评测报告第一~四章
2. 想知道**下一步该动什么** → RAG 评测报告末尾优先级表 + EmbeddingGemma2 对比报告第七章待拍板表
3. 想**复现或新增一次评测** → 4-DEVELOPMENT/retrieval-evaluation.md + `backend/evaluation/README.md`

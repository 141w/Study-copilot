<div align="center">

# Study Copilot

**把学习资料变成可检索、可追问、可练习的 AI 知识库**

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.109+-009691?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Vue 3](https://img.shields.io/badge/Vue-3.4-42b883?style=flat-square&logo=vuedotjs&logoColor=white)](https://vuejs.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16+-4169E1?style=flat-square&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![pgvector](https://img.shields.io/badge/pgvector-hybrid_RRF-336791?style=flat-square)](https://github.com/pgvector/pgvector)
[![License](https://img.shields.io/badge/License-MIT-green?style=flat-square)](LICENSE)

[快速开始](#-快速开始) · [功能](#-核心能力) · [架构](#-架构) · [评测](#-评测) · [文档](docs/0-START-HERE/index.md) · [第三方归属](#-第三方与归属)

</div>

---

## 这是什么

Study Copilot 是一个 **本地优先、可自托管** 的 AI 学习助手：

上传 PDF / DOCX / PPTX / TXT / Markdown → **Agentic RAG** 带来源引用问答 → 自动出题与错题分析 → 笔记、长期记忆与多角色研讨。

适合学生备考、教师备课、企业文档培训与个人知识库。

<p align="center">
  <img src="docs/assets/ui-home.png" alt="Study Copilot 首页" width="90%" />
</p>

---

## 核心能力

<table>
<tr>
<td width="50%" valign="top">

### Agentic RAG 问答
意图路由 · 自适应检索 · 可选纠错重试 · 答案自我反思 · **来源卡片**（正文 `[来源N]` 与卡片联动高亮）

### 深度研究 Agent
ReAct 循环 + 7 只读工具（含 `ontology_lookup` 本体查询）；多层熔断（迭代 / Token 预算 / 重复调用 / 新颖度）

### 流式思考透明化
SSE 逐 token 输出 · 原生 CoT · Agentic 决策流水线 · 三层折叠面板

</td>
<td width="50%" valign="top">

### 混合检索
pgvector 语义 + 全文检索 + **RRF 融合**（单条 SQL）；自适应分块链

### 长期记忆
画像 / 偏好 / 事实 / 任务 / 兴趣五分类 · pending 确认隔离 · CJK 词法召回

### 学习闭环
自动出题 · 错题本 · 学情分析 · 课程空间 · 多角色研讨；笔记语义搜索当前基于本地 FAISS

</td>
</tr>
</table>

| 还有 | 说明 |
|------|------|
| 多 Provider LLM | OpenRouter / OpenAI / Anthropic / Gemini / 自定义端点；API Key Fernet 加密 |
| 洋葱聊天管线 | 插件化 Pipeline，`PIPELINE_V2_ENABLED` 双轨灰度（默认开启） |
| 统一本体与课程 KG | 双 Profile、先修支架/辨析矩阵、增量失效、指标语义层、对象级权限、Neo4j Outbox、薄 IR 与跨引擎防环 |
| 任务队列 | 文档解析 / 测验异步化，pending 落库 + 看门狗，重启可恢复 |
| 可观测 | X-Trace-ID · 结构化日志 · 可选 Langfuse |
| 互动课堂 | 集成 [OpenMAIC](https://github.com/THU-MAIC/OpenMAIC) 引擎（vendored），见 [归属说明](#-第三方与归属) |

---

## 架构

```mermaid
flowchart TB
    subgraph FE["前端 · Vue 3 + Vite · :3000"]
        UI[文档 / 问答 / 测验 / 笔记 / 课堂]
        SSE[SSE 流式 · 思考面板]
    end

    subgraph BE["后端 · FastAPI · :8000"]
        API[REST + SSE]
        RAG[Agentic RAG<br/>路由 → 检索 → 纠错 → 反思]
        AGENT[ReAct Agent<br/>7 工具 + 熔断护栏]
        ONTOLOGY[统一本体<br/>双 Profile / 支架 / 薄 IR]
        PIPE[洋葱管线 V2<br/>可插拔插件]
        MEM[长期记忆五分类]
        QZ[出题 / 分析 / 任务队列]
    end

    subgraph DATA["数据层"]
        PG[(PostgreSQL 16 + pgvector)]
        NEO4J[(Neo4j 可选<br/>Outbox 同步)]
        FS[(uploads/ 文件)]
    end

    subgraph EXT["可选外部运行时"]
        MAIC[OpenMAIC 课堂引擎 :3001<br/>vendored 上游]
    end

    UI -->|HTTP + SSE| API
    API --> RAG & AGENT & PIPE & MEM & QZ & ONTOLOGY
    RAG & AGENT & PIPE & ONTOLOGY --> PG
    ONTOLOGY -.->|Outbox| NEO4J
    QZ --> PG & FS
    API -.->|任务调度 / 双通道自愈| MAIC
```

> 详细模块说明见 [backend/CLAUDE.md](backend/CLAUDE.md)、[frontend/CLAUDE.md](frontend/CLAUDE.md)、[docs/2-ARCHITECTURE](docs/2-ARCHITECTURE/index.md)。

## 统一本体（Wave 1–3）

Study Copilot 已实现从课程建图到检索增强、推理失效、指标/权限和图库补偿的统一本体闭环：

- **双 Profile**：产品课程 `ontology_*` 与 NetQA 只读实验语料统一读取。
- **检索增强**：先修支架与易混辨析矩阵追加到完整上下文，不挤占核心 Top-5。
- **推理与失效**：R1–R3 推导边持久化，A1/A2/A3 触发依赖感知的增量撤销与重算。
- **指标与权限**：6 个版本化指标、`/api/metrics/catalog`、A1 对象级权限与审计。
- **薄 IR 与防环**：8 类谓词 AST、Python/SQLAlchemy 双解释器、T-Box 影响预览、`cascade_depth <= 2` 熔断。
- **可选 Neo4j**：PostgreSQL revision + Outbox 幂等补偿，断连恢复后自动追平。

所有本体开关默认关闭，可按需灰度：

| 开关 | 用途 |
|---|---|
| `ONTOLOGY_RAG_ENABLED` | 主检索本体增强 |
| `ONTOLOGY_INFERRED_STORAGE_ENABLED` | 推理边物化与增量失效 |
| `ONTOLOGY_UNIFIED_READ_ENABLED` | 双 Profile 统一读取 |
| `ONTOLOGY_OBJECT_POLICY_ENABLED` | 对象级权限 |
| `ONTOLOGY_NEO4J_OUTBOX_ENABLED` | Neo4j Outbox 补偿 |
| `ONTOLOGY_IR_GUARD_ENABLED` | 跨引擎防环与级联熔断 |

核心入口：`POST /api/teacher/tbox-extensions/impact-preview`、`GET /api/metrics/catalog`、`GET /api/metrics` 中的 `ontology_neo4j_lag`。

文档与验收：

- [实施方案](docs/2-ARCHITECTURE/unified-ontology-optimization-plan.md)
- [实际进度台账](docs/2-ARCHITECTURE/unified-ontology-progress-tracker.md)
- [验收报告](docs/2-ARCHITECTURE/unified-ontology-acceptance-report-20261208.md)
- [最终代码审查报告](docs/2-ARCHITECTURE/unified-ontology-final-code-review-20261209.md)

状态：Wave 1–3 全部完成；PR #1 已合并，CI 全绿，merge commit `ac429f3`。

---


## 快速开始

### 方式一：本地开发（推荐，当前可跑通）

前置：Python **3.11+** · Node **18+** · PostgreSQL **16+**（需 pgvector 扩展）

```bash
git clone git@github.com:141w/Study-copilot.git
cd Study-copilot
```

**1. 数据库**

```bash
# macOS 示例
brew install postgresql@16 && brew services start postgresql@16
psql postgres -c "CREATE DATABASE study_copilot;"
psql postgres -c "CREATE USER study_user WITH PASSWORD 'study123';"
psql postgres -c "GRANT ALL PRIVILEGES ON DATABASE study_copilot TO study_user;"
psql study_copilot -c "GRANT ALL ON SCHEMA public TO study_user;"
psql study_copilot -c "CREATE EXTENSION IF NOT EXISTS vector;"
```

**2. 后端 `:8000`**

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
# 编辑 backend/.env：OPENAI_API_KEY、DATABASE_URL、JWT_SECRET_KEY、ENCRYPTION_KEY 等
alembic upgrade head
python run.py          # http://localhost:8000（默认只监听本机；同网段演示用 HOST=0.0.0.0 python run.py）
```

**3. 前端 `:3000`（另开终端）**

```bash
cd frontend
npm install
npm run dev            # http://localhost:3000
```

**4.（可选）课堂引擎 `:3001`**

```bash
cd classroom
cp .env.example .env.local
pnpm dev -- -p 3001
```

更完整说明见 [docs/1-INSTALLATION](docs/1-INSTALLATION/index.md)。

### 方式二：Docker Compose

```bash
cp .env.example .env                 # 根目录：POSTGRES_PASSWORD / ENCRYPTION_KEY / JWT_SECRET_KEY 等
cp backend/.env.example backend/.env # compose 的 env_file 还需要这一份
# 生产建议：DEBUG=false、ALLOW_REGISTRATION=false（见 .env.example）
make build && make up                # 或 docker compose up -d（不会自动开 DEBUG）
# 应用: http://127.0.0.1  ·  健康检查: /health
# 开发叠加（挂载代码 + DEBUG=true）：make up-dev
#   或 docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d
# 勿把 docker-compose.dev.yml 当作自动合并的 override 用于生产
```

生成密钥：

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

> **Docker 构建上下文**：`backend/Dockerfile` 已使用仓库根目录作为 context，并直接复制 `frontend/package.json` 与 `frontend/package-lock.json`；根 `.dockerignore` 已排除 `**/node_modules/`、`classroom/`、`.cache/`、`graduation-design/` 等本地大目录，避免宿主原生依赖进入 Alpine 镜像。当前环境未重新执行完整镜像构建，部署前建议先运行 `make build` 验证。

---

## 界面预览

<table>
<tr>
<td align="center" width="50%">
<img src="docs/assets/ui-home.png" alt="首页" /><br/>
<sub>首页 · 知识库入口与快速上手</sub>
</td>
<td align="center" width="50%">
<img src="docs/assets/ui-register-clean.png" alt="注册页" /><br/>
<sub>账号体系 · JWT 访问 / 刷新令牌</sub>
</td>
</tr>
</table>

> 问答流式、深度研究折叠面板、多角色研讨等界面需启动后端并登录后体验；截图在 `docs/assets/`。

## 评测

### 检索召回评测（`backend/evaluation/`）

对 RAG **检索层**的可复现量化评测体系：统一指标口径（Recall@k / MRR@k / nDCG@k）、
公开数据集（C-MSMARCO / CMedQA / FinanceQA）、6 种检索方法——BM25 基线、纯向量、
**自研 pgvector hybrid 生产路径**（向量 + 全文 + RRF，真实 PG 实例）、hybrid-rerank、
以及 embedding 模型横评。与 `app/` 完全隔离：不进 wheel、不进 pytest 收集、不进覆盖率统计。

```bash
cd backend
python -m evaluation.run --self-test   # 冒烟：合成数据，无需数据集/网络/PG
# 全量：需真实 PG+pgvector 实例与 HF 数据集在线下载
HF_HUB_CACHE=<模型缓存> HF_DATASETS_CACHE=<数据缓存> \
  python -m evaluation.run --dataset all --methods bm25,dense,hybrid,hybrid-rerank
```

**首轮实测结论与处置**（2026-09，每数据集 300 条抽样，完整数据见
[retrieval-evaluation.md](docs/4-DEVELOPMENT/retrieval-evaluation.md)）：

| 评测发现 | 实测数据 | 处置 |
|----------|----------|------|
| 中文全文未配置 zhparser → hybrid 顶部召回塌方且不可复现 | mmarco R@1 **0.035** vs bm25 0.655 | 降级 WARNING + `/health` 暴露 + zhparser 部署产物（`deploy/postgres/`） |
| reranker（英文 MiniLM）全线负增益 | cmedqa R@10 0.097 < 不 rerank 的 0.323 | `reranker_enabled` 默认关闭 |
| embedding 落后一代 | bge-small-zh R@10 **+12~25pt** | 迁移脚本就绪，待真实 query 验证后激活 |
| SemanticChunker 连贯文档退化为单巨块 | 40 页书 → **1 个 46K 字块** | ✅ 已修复：无语义边界时尺寸受限切分（1 → 66 块） |
| 纠错检索触发率 0% 且触发即有害 | 改写 -3.5pt + 空结果悬崖 | ✅ `corrective_retrieval_enabled` 默认关闭 + 悬崖修复 |
| 单轮改写负收益 | R@10 -3.5pt，白费 1 次 LLM 调用 | ✅ 无会话历史跳过改写 |

**CI 门禁**：PR 触碰检索代码自动跑评测，recall@10 较基线下降 >2pt 即失败
（`.github/workflows/retrieval-eval.yml` + `evaluation/results/baseline.json`）。
优化计划见 [rag-retrieval-optimization.md](docs/compose/spec/rag-retrieval-optimization.md)。

### 轻量冒烟（`backend/evals/`）

```bash
cd backend
python -m evals.run_eval                 # 校验 dataset.jsonl 结构
python -m evals.run_eval --lexical       # 无 LLM 的关键词基线
python -m evals.run_eval --live --token $JWT --doc-id <id>  # 调用真实 /api/chat/ask
```

数据集：`backend/evals/dataset.jsonl`（小规模冒烟，无需 PG/网络）。

---

## 仓库结构

```text
Study-copilot/
├── backend/          # FastAPI · RAG / Agent / 记忆 / 任务队列
├── frontend/         # Vue 3 + Vite + Pinia + Tailwind
├── classroom/        # OpenMAIC 课堂引擎（vendored，非自研，见下）
├── docs/             # 0–6 编号文档 + assets + archive/plans（历史方案稿）
├── graduation-design/ # 毕业设计：任务书/本体/评测/进度与执行计划（15–27 号文档）
├── scripts/          # 冒烟与辅助脚本
├── deploy/           # 自定义 PostgreSQL 镜像（pgvector + zhparser）
└── docker-compose.yml
```

---

## 开发与测试

```bash
# 后端：1412 passed / 1 skipped（含评测脚手架单测），覆盖率门禁 ≥65%
cd backend && pytest tests/ -v

# 前端：531 passed / 72 文件（含 bot 引擎）
cd frontend && npx vitest run && npx vue-tsc --noEmit
```

| 质量门禁 | 工具 |
|----------|------|
| 测试 + 覆盖率 | pytest · `--cov-fail-under=65` |
| 类型 | mypy（渐进棘轮）· vue-tsc |
| Lint | ruff · ESLint（**注意**：CI 里 ruff 目前带 `|| true`，本地门禁以命令为准） |
| 迁移 | Alembic（单 head） |

指南：[docs/4-DEVELOPMENT](docs/4-DEVELOPMENT/index.md) · [testing.md](docs/4-DEVELOPMENT/testing.md)

---

## 文档导航

| 文档 | 内容 |
|------|------|
| [快速上手](docs/0-START-HERE/index.md) | 项目概览 |
| [安装](docs/1-INSTALLATION/index.md) | 详细部署步骤（含[密钥轮转](docs/1-INSTALLATION/KEY_ROTATION.md)运维手册） |
| [架构](docs/2-ARCHITECTURE/index.md) | 系统与数据流 |
| [API](docs/3-API-REFERENCE/index.md) | 接口参考 |
| [开发](docs/4-DEVELOPMENT/index.md) | 规范与工作流 |
| [设计系统](docs/5-DESIGN-SYSTEM/index.md) | 前端唯一设计规范（含单色规格稿来源说明） |
| [课堂集成](docs/6-INTEGRATION/ai-classroom-engine.md) | OpenMAIC 集成架构 |
| [评测与选型](docs/7-EVALUATION/index.md) | 检索评测报告、向量模型对比、横向对比 |
| [历史方案稿](docs/archive/plans/README.md) | 已归档的演进计划（非现行承诺） |
| [历史交付报告](docs/archive/reports/README.md) | 一次性修复与批次交付说明 |
| [毕业设计文档](graduation-design/16-PROGRESS-TRACKER.md) | 进度表(16)、执行计划(18/27)、前端契约(19)、状态报告(20/26)、教材校准(21/24)、Phase B/C(22/25)、全链路计划(27) |

---

## 第三方与归属

本仓库包含两类 **非本项目原创** 的代码，请勿描述为 Study Copilot 自研：

1. **`classroom/` — [THU-MAIC/OpenMAIC](https://github.com/THU-MAIC/OpenMAIC)**  
   整体 vendored（约 2000+ 文件 / 40 万+ 行），基线与升级见 [`classroom/VENDORED.md`](classroom/VENDORED.md)。  
   **自研部分**是集成层：`classroom_service.py` / `classroom_api.py`、前端桥接、双通道自愈轮询、契约测试与上游漂移哨兵。

2. **Agentic 架构参考 — [TencentCloudADP/WeKnora](https://github.com/TencentCloudADP/WeKnora)**  
   洋葱管线 / ReAct Agent / 长期记忆 / 自适应分块等设计在本仓库以 **Python 重写**（约 3k 行），非 Go 源码拷贝。

### 致谢

[OpenMAIC](https://github.com/THU-MAIC/OpenMAIC) · [WeKnora](https://github.com/TencentCloudADP/WeKnora) · [FastAPI](https://fastapi.tiangolo.com/) · [Vue.js](https://vuejs.org/) · [Docling](https://github.com/IBM/docling) · [pgvector](https://github.com/pgvector/pgvector) · [sentence-transformers](https://sbert.net/) · [TailwindCSS](https://tailwindcss.com/)

---

## 许可证

[MIT License](LICENSE)

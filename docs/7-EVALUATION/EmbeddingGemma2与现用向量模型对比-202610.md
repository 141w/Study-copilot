# EmbeddingGemma 2 与本项目现用向量模型对比

- **核对日期**：2026-10-13
- **对比对象**：`google/embeddinggemma-2`（2026-10-07 发布）× 本项目生产向量模型 `shibing624/text2vec-base-chinese`，并参照已备好的 bge 迁移线
- **核对方式**：① 读仓库当前源码与锁文件；② 读本机 HuggingFace 缓存内实际权重与配置；③ 从 HF 镜像拉取 EmbeddingGemma 2 的模型卡、`config.json`、`config_sentence_transformers.json`、`modules.json` 及权重实际字节数；④ 检索项目 2026-09 归档评测报表
- **总体结论**：EmbeddingGemma 2 不适合作为当前中文检索链路的替代模型。三条硬约束（依赖版本闸门、服务器内存、无中文检索证据）中任意一条都足以否掉"现在就换"；它的真实价值在另一个维度——多模态与长上下文，本项目目前尚无向量入口的那部分模态。

**分轴评级**（避免单一分数混淆）：

| 评估轴 | 结论 |
|---|---|
| 作为中文 RAG 召回模型的替换候选 | **不推荐**——无中文分数证据，且当前依赖栈无法加载 |
| 作为多模态/视觉文档检索的能力来源 | **值得跟踪**——同类 sub-1B 开源模型中唯一原生覆盖图像/视频/音频/代码统一空间 |
| 接入工程成本 | **高**——依赖升级 + 全量重索引 + 指令通道改造三项都是前置工作 |
| 与既有 bge 迁移线的关系 | **不构成竞争**——两者解决的不是同一个问题 |

---

## 一、本项目现用模型的实际事实

来源：本机 `~/.cache/huggingface/hub/models--shibing624--text2vec-base-chinese` 权重文件与仓库源码。

| 项目 | 实测值 | 采集点 |
|---|---|---|
| 默认模型名 | `shibing624/text2vec-base-chinese` | `backend/app/config.py` 默认值、`.env.example` |
| 向量维度 | 768（`embedding_dimension`，池化 `word_embedding_dimension=768`） | `config.py`、`1_Pooling/config.json` |
| 架构 | BertModel，12 层，hidden 768，`vocab_size=21128` | `config.json` |
| 基座与训练法 | CoSENT（Cosine Sentence），基座 `hfl/chinese-macbert-base`，训练集 `shibing624/nli_zh` | 模型卡 |
| 任务定位 | **对称**句向量：句子表示、文本匹配、语义相似度 | 模型卡 |
| 输入上限 | `max_position_embeddings = 512` token | `config.json` |
| 权重体积 | `model.safetensors` 409,098,104 字节（FP32） | 本机缓存 |
| 池化 | mean pooling | `1_Pooling/config.json` |
| 许可 | Apache-2.0 | 模型卡 |
| 公开自报基准 | 中文文本匹配 7 项均值 **51.61**（同表内 m3e-base 57.93、text2vec-paraphrase 63.08） | 模型卡 |

生产链路上的相关配置：

- pgvector 列类型为 `vector(768)`，相似度用 `<=>`（余弦距离），FTS 与向量在同一 SQL 内做 RRF 融合（`app/core/pgvector_store.py`）。
- 用户级配置表 `user_llm_configs.embedding_dimension` 默认同为 768；`Embedder.reload_model()` 支持按用户切换模型名与维度，切换时清空本地向量缓存。
- 分块为字符口径：`chunk_size=500`、`chunk_overlap=50`、`min_chunk_size=100`（`app/core/chunker.py`），另有自适应策略链与五法则校验（`app/core/chunk_strategy.py`）。
- 评测层已注册的 embedding 横评方法：`dense`（现用模型）、`dense-bge`（bge-small-zh-v1.5）、`dense-bge-base`（bge-base-zh-v1.5）、`dense-qwen3`（Qwen3-Embedding-0.6B）、`dense-bge-m3`（bge-m3）。

## 二、EmbeddingGemma 2 的官方事实

来源：HF 镜像上的模型卡与配置文件原样读取，非二手转述。

| 项目 | 官方值 |
|---|---|
| 总参数 | 744,371,512（模型卡记为 740M） |
| 模块化拆解 | 文本骨干 270M（transformer 130M + embedder 140M）、视觉编码器 170M、音频编码器 300M，可按需裁剪加载 |
| 架构 | Gemma 4 系，24 层，model dim 512，hidden 2048，滑窗 1024 token，词表 262,144，4 heads，GQA/MQA，mean pooling，投影层 512→768 |
| 输出维度 | 原生 768；MRL 支持截断 512 / 256 / 128 |
| 上下文 | 8,192 token，四模态共享同一预算 |
| 模态 | 文本（含代码）、图像、视频、音频及混合输入，统一嵌入空间 |
| 语言 | 官方记 100+（训练语料覆盖 140+ 语言，数据截止 2025-01） |
| 许可 | Apache-2.0，附带 Gemma 禁用用途政策约束 |
| 精度要求 | 必须 BF16 或 FP32；**不得使用 FP16**——激活范围超出 FP16 动态范围，会返回 NaN 或静默退化的嵌入而不报错 |
| 归一化 | 截断后必须重新 L2 归一化；模型内含 Normalize 模块（`modules.json`：Transformer → Pooling → Normalize） |
| 权重文件 | `model.safetensors` 1,488,915,288 字节 ≈ 1.39 GB（BF16） |
| 发布热度 | 截至核对时 downloads 115,763 / likes 1,916，lastModified 2026-10-06 |

官方自报基准（全精度 checkpoint，768d）：

| 模态 | 基准 | 指标 | EG2 | EG1 |
|---|---|---|---|---|
| 文本 | MTEB multilingual v2 | Mean(Task), Multiple | 61.36 | 61.15 |
| 文本 | MTEB English v2 | Mean(Task) | 68.46 | — |
| 代码 | MTEB code v1 | Mean(Task), NDCG@10 | 78.68 | 68.76 |
| 图像 | MIEB lite | Mean(TaskType) | 64.64 | — |
| 多模态 | MMEB v2 Image / VisDoc / Video | Hit@1 / NDCG@5 / Hit@1 | 57.28 / 67.84 / 50.67 | — |
| 音频 | MSEB Retrieval / MAEB | MRR@10 / Mean(Task) | 69.54 / 49.39 | — |

维度截断质量（官方表）：多语均值 768d 61.36 → 512d 61.17 → 256d 60.41 → 128d 57.89；官方口径为"256d 近乎无损，128d 主要适合纯文本且需自行验证"。

调用协议（官方推荐，卡片原文）：查询侧用任务指令前缀，如 `task: search result | query: {query}`、`task: question answering | query: {question}`；文档侧统一排版为 `title: {title} | text: {content}`，无标题写 `title: none`。图像/视频/音频不加任何前缀。

## 三、规格直接对照

| 维度 | text2vec-base-chinese（现用） | EmbeddingGemma 2 |
|---|---|---|
| 参数量级 | 约 1 亿（Bert-base 结构） | 744M，纯文本子图 270M |
| 权重下载体积 | 409 MB（FP32） | 1.39 GB（BF16） |
| 常驻内存量级（按参数量 × dtype 折算） | ≈ 0.4 GB | 全模态 FP32 ≈ 3 GB；纯文本子图 FP32 ≈ 1.1 GB |
| 输出维度 | 768，固定 | 768 原生，MRL 可截 512/256/128 |
| 单条输入上限 | 512 token | 8,192 token（四模态共享） |
| 任务形态 | 对称相似度 | 非对称检索 + 分类/聚类/代码，靠指令前缀切换 |
| 模态覆盖 | 仅文本 | 文本/代码/图像/视频/音频 |
| 中文针对性 | 中文基座、中文句对训练 | 多语通用，**无中文单项分数** |
| dtype 约束 | 无（FP32 即可） | 禁 FP16，需 BF16/FP32 |
| 库版本要求 | sentence-transformers 现栈直接可用 | ST ≥ 6.1.0，官方构建于 transformers 5.18.0.dev0 / torch 2.14.0 |
| 许可 | Apache-2.0 | Apache-2.0 + Gemma 禁用用途政策 |

## 四、检索质量证据：两边的数字不能直接放一起比

### 4.1 本项目实测（2026-09-19 归档，同数据集同口径）

300 queries，seed=42，distractor_ratio=10，top_k=100，dense 通道为纯内存 numpy cosine。

| 数据集 | 方法 | R@1 | R@10 | R@100 | MRR@10 | nDCG@10 |
|---|---|---|---|---|---|---|
| CMedQA | dense（现用模型） | 0.1554 | 0.4585 | 0.7771 | 0.3687 | 0.3457 |
| CMedQA | dense-bge-small-zh | 0.3196 | 0.7123 | 0.9555 | 0.5957 | 0.5801 |
| CMedQA | dense-bge-base-zh | 0.3744 | 0.7775 | 0.9714 | 0.6616 | 0.6481 |
| C-MSMARCO | dense（现用模型） | 0.5817 | 0.8300 | 0.9267 | 0.6756 | 0.7109 |
| C-MSMARCO | dense-bge-small-zh | 0.8017 | 0.9467 | 0.9833 | 0.8673 | 0.8840 |
| C-MSMARCO | dense-bge-base-zh | 0.8567 | 0.9767 | 0.9900 | 0.9156 | 0.9293 |

现用模型与为检索训练的模型之间差 25–30 个 Recall 点。落差的性质不是"模型新旧/大小"，而是**任务形态错配**：RAG 召回是非对称任务（短 query 找长段落），CoSENT 句子匹配模型在对称句对上训练。这决定了任何"为检索而训"的模型都能吃到这块增益，EmbeddingGemma 2 相对 bge-base-zh 在中文段落检索上并没有再吃一层的证据。

### 4.2 EmbeddingGemma 2 官方数字为何不可对照引用

1. **口径不同**：MTEB multilingual v2 的 61.36 是跨语种、跨任务类型（检索/分类/聚类/STS/重排等）的 Mean(Task) 均值，与项目报表里的单指标 Recall 不是同一量纲。
2. **没有中文分项**：卡片未发布 C-MTEB、CLIR/中文检索或任何 zh 单项分数；官方 Limitations 原文即承认"支持 100+ 语言，但各语言表现不均衡"。
3. **检索只是其评测维度之一**：文本行只给了 MTEB 多语/英语/代码三项均值，其中多语均值相对上一代仅 +0.21，主要涨幅在代码（+9.92）。

因此：**不能从 61.36 推出它在 cmedqa 上不劣于 bge-base-zh**，也没有反向证据。结论只能是"未经本项目口径验证"。

## 五、接入阻碍清单（按可解决性排序）

### 5.1 依赖版本闸门（当前环境根本加载不了）

- 模型 `config.json`：`architectures = ["EmbeddingGemma2Model"]`，`model_type = embedding_gemma2`。
- 本机与仓库锁文件一致为 `transformers 5.8.1`。在该版本 `transformers/models/` 全量目录中枚举，只有 `gemma / gemma2 / gemma3 / gemma3n / gemma4 / gemma4_assistant / jina_embeddings_v3 / paligemma / recurrent_gemma / shieldgemma2 / t5gemma / vaultgemma`，**无 `embedding_gemma2`**；全量 grep `EmbeddingGemma2` 零命中。
- 模型自带 `config_sentence_transformers.json` 声明硬性要求 `sentence-transformers >= 6.1.0`，理由为"旧版本会忽略多模态 dict 输入的排列顺序，无法把多张图与文本放进同一嵌入"；官方构建环境记为 ST 6.1.0 / transformers 5.18.0.dev0 / torch 2.14.0+cu130。
- 仓库 `backend/uv.lock` 实际锁定：sentence-transformers 6.0.0、transformers 5.8.1、torch 2.13.0；`pyproject.toml` 仅要求 `sentence-transformers>=2.2.0`。
- 影响面：升级 transformers/ST 会连带 docling、sentence-transformers、torch 的版本链，属于全量依赖变更而非单点 bump。

### 5.2 内存与算力

按现有部署记录，生产服务器为 2 核 / 1.7 GB，app 容器（nginx + uvicorn）与 Postgres 容器共存，向量模型常驻在 app 进程内（现用模型 FP32 权重 409 MB 已属吃紧）。EmbeddingGemma 2 的 1.39 GB 权重、以及按参数量折算的纯文本子图约 1.1 GB FP32 常驻，在 CPU 推理路径上没有可部署空间；官方宣传的 191 MB 活跃内存是端侧 LiteRT + 量化路径，不等于服务器容器场景。

### 5.3 生产路径缺少"指令前缀"通道（对 bge 迁移同样是前置必修项）

- 评测层支持指令：`evaluation/baselines/dense.py` 的 `retrieve_dense_model()` 提供 `query_instruction`（bge 系前缀"为这个句子生成表示以用于检索相关文章："）与 `query_format`（Qwen3 的 `Instruct: …\nQuery: {query}` 模板），语料侧不加。
- 生产层不支持：`app/core/embedder.py` 的 `embed_texts()` 只做 `model.encode(..., convert_to_numpy=True)`，**不传 `prompt_name`、不加任何前缀**；对 `app/` 全量 grep `instruction` / `prompt_name` 零命中。
- 后果：即便把默认模型换成要求指令前缀的检索模型，线上也不会带上该前缀，评测分数与线上表现之间会留一层不可见折扣。EmbeddingGemma 2 还额外要求文档侧按 `title: {title} | text: {content}` 排版，这一层现有 harness 也不支持，需要扩展。

### 5.4 索引与维度

- EG2 原生 768 维，与现有 `vector(768)` 列宽一致，**无需改 schema**；但嵌入语义完全不同，仍需全量重索引（文档 chunk、笔记、记忆三类向量表都带 `embedding` 列）。
- 若走 MRL 截断到 512 以省存储，则与已备好的 bge-small-zh-v1.5（512 维）迁移脚本共用同一列宽变更，两条路线在 schema 层面会重叠。
- 附带一条一致性要求：官方明确 query 与 corpus 必须同维度，截断后必须重新 L2 归一化，否则余弦分数会静默失真而不报错。

## 六、EmbeddingGemma 2 真正可兑现的收益

| 收益 | 与本项目现状的关系 | 兑现前提 |
|---|---|---|
| 多模态统一空间（图像/视频/音频/文本同 768d） | 项目已具备图像生成链路（课程封面配图）、docling 解析、课堂引擎，但**图像与扫描页目前完全没有向量入口**，"以文搜图 / 搜版面"是空白能力 | 依赖升级 + 独立进程承载推理 |
| 8,192 token 上下文 | 现在分块压在 500 字符，长章节只能切碎检索；整节级索引可以缓解跨段上下文断裂 | 分块策略需要重做，非单纯换模型 |
| MRL 截断（768→256 省约 3× 存储，官方称近乎无损） | 直接对应向量库变大后的存储与检索成本 | 列宽变更 + 重索引 + 自有语料验证 256d |
| 代码检索显著增强（MTEB code 68.76 → 78.68） | 项目有代码类文档摄入需求时相关，非当前主线 | 同上 |
| 文档排版协议 `title: \| text:` | 方向上与已有的"面包屑上下文注入"一致，可对齐而非另起一套 | 需先补齐第 5.3 条指令通道 |

一句话：**它的差异化价值在"多模态与长文"，而不是"把现在的中文 RAG 召回做得更好"。**

## 七、建议路线与待拍板项

| # | 待拍板事项 | 本报告的判断 | 若采纳后的下一步动作 |
|---|---|---|---|
| 1 | 是否用 EG2 替换生产 embedding | **否**。三条硬约束未解，且没有中文检索证据 | 不做生产切换；只登记为多模态能力候选 |
| 2 | 是否先落地 bge / Qwen3 中文检索迁移 | **是，优先级更高**。项目自有评测已给出 25–30 点 Recall 增益的实测依据，且选型文档已把两个显式选项与量化验收写好 | 沿用既有硬门槛（`docs/7-EVALUATION/RAG检索评测报告-202609.md` P1 条目：真实用户 query 抽样 ≥200 条对比不劣化） |
| 3 | 是否先补 embedding 指令通道 | **是，且应排在切换模型之前**。这是 bge 迁移与 EG2 评测的共同前置 | 在 `Embedder` 增加 query 侧前缀与文档侧排版参数，配套单测 |
| 4 | 是否做 EG2 的中文检索验证 | **可做，但只在评测层、独立环境**。不动 `app/`，不碰 baseline 数据 | 见第八章执行清单 |
| 5 | 服务器形态是否需要为 embedding 单独拆进程 | 取决于第 4 条结果；当前 1.7 GB 主机无法容纳 | 若要认真评估多模态，需先解决推理资源（GPU 或独立服务） |

## 八、若要做 EG2 验证，执行清单（评测层内闭环）

1. 建独立环境（不改动仓库锁文件）：`sentence-transformers>=6.1.0` + 对应新版 `transformers`，确认其中已包含 `embedding_gemma2` 模型实现。
2. 权重下载走可用镜像源，1.39 GB；下载后校验参数量为 744,371,512。
3. 加载时显式指定精度：`model_kwargs={"torch_dtype": torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float32}`，**不要 FP16**。
4. 若只评文本，用 `config_kwargs={"vision_config": None, "audio_config": None}` 只加载 270M 文本子图（注意官方说明各库裁剪写法不一致，需以实际库版本为准）。
5. 在 `evaluation/baselines/dense.py` 注册 `dense-eg2`：query 侧走 `task: question answering | query: {query}`，corpus 侧走 `title: {标题或 none} | text: {content}`——这一步要求扩展 `retrieve_dense_model()`，现有参数只支持 query 侧格式化。
6. 指标口径对齐既有报表：同数据集（cmedqa + mmarco）、`n_queries=300`、`seed=42`、`distractor_ratio=10`、`top_k=100`，与 `dense` / `dense-bge` / `dense-bge-base` / `dense-qwen3` 同轮出分。
7. 用 `--name-suffix` 隔离产物，跑分落 `scratch/` 而非 `evaluation/results/`（后者是 CI 门禁的 baseline 数据源）。
8. 重复性与记录规范（沿用仓库既有评测纪律）：同一实验**重复 3 次**报均值与极差，单次结果不作结论；每份产物必须记录当次的 `zh` FTS 配置状态、embedding 模型、分块参数，否则会把配置差异误当噪声。
9. 资源预期：`backend/evaluation/README.md` 对 CPU 环境给出的 qwen3 候选命令只跑到 `--n-queries 20`；项目评测过程记录中 qwen3-0.6B CPU 20 查询耗时约 2.6 小时（该耗时为过程记录，未在仓库文档归档）。EG2 文本子图为 270M（qwen3-0.6B 的约 45%），据此 300 查询全量口径仍需 GPU 或过夜。可用 `EVAL_TORCH_DEVICE=cpu` 钉设备。
10. 若同时评估 MRL 截断，需在同一轮里跑 768 / 512 / 256 三档，并确保每档都做了截断后的 L2 归一化。
11. 验收门槛：沿用仓库既有选型文档（`docs/2-ARCHITECTURE/ontology-integration-plan.md` §7.1 步骤 4）里写明的 Phase 4 量化目标——**mmarco R@10 ≥0.94、cmedqa R@10 ≥0.70**。EG2 需在同口径下达到该线、且不低于 `dense-bge-base`（0.9767 / 0.7775），才可讨论进入生产切换；若仅在"多模态/长文"维度有价值，则走第六章路线而非切换。

### 8.1 与仓库既有选型文档的关系

`docs/2-ARCHITECTURE/ontology-integration-plan.md` 已把 embedding 换代收敛为两个显式选项：`bge-small-zh-v1.5`（512 维，需 `vector(768)→vector(512)` 列迁移，向量列体积降约 1/3）与 `bge-base-zh-v1.5`（768 维，**免列迁移**）。EmbeddingGemma 2 的原生 768 维同样免列迁移，这一点与 bge-base-zh 处于同一档，不构成额外优势；而它相对 bge-base-zh 目前没有中文检索数据支撑。两条切换路线共同的后续动作也一致：切换后必须全量重处理（向量空间不可混用，`backend/scripts/reindex_all.py`），维度不符时由 `pgvector_store` 的预检提前抛出中文指引。

## 九、事实边界声明

- 第一章、第三表"现用模型"列、第五章全部为本日直接读取仓库源码、锁文件与本机权重/配置文件所得。
- 第二章、第三表"EmbeddingGemma 2"列的模型右侧，规格与基准为官方卡片与配置文件自报数值（配置文件部分为本日经镜像实际拉取核对，基准数值未复现）。
- 第四章 4.1 为项目 2026-09-19 归档评测数值，其运行环境未安装 zhparser，dense 通道不受该降级影响，但报表中的 hybrid 系列数值不能与 dense 直接比较。
- 第四章 4.2、第六章、第八章 8.1 为基于上述数据的分析判断，非官方结论。
- §5.2 的生产服务器规格（2 核 / 1.7 GB）取自项目现有部署记录，非本日重新测量；内存折算为参数量 × dtype 的量级估算，非实测 RSS。
- 上一代 EmbeddingGemma（EG1）的参数规模公开资料多记为 300M，本次核对的 EG2 卡片未列出该值，故未纳入对照表。

## 十、参考资料

- EmbeddingGemma 2 模型卡：https://huggingface.co/google/embeddinggemma-2 （本次经 hf-mirror 读取 README/config/sentence-transformers 配置）
- Google 发布博客：https://blog.google/innovation-and-ai/technology/developers-tools/embeddinggemma-2/
- Google 开发者指南：https://developers.googleblog.com/en/embeddinggemma-2-the-developer-guide/
- Gemma 文档模型卡：https://ai.google.dev/gemma/docs/embeddinggemma/model_card_2
- 现用模型卡：https://huggingface.co/shibing624/text2vec-base-chinese
- 项目内评测归档：`backend/evaluation/results/summary-p4-embedding-20260919T065427Z.md`、`summary-p4b-embedding3way-20260919T112926Z.md`
- 项目内既有评测报告：`docs/7-EVALUATION/RAG检索评测报告-202609.md`（P1 条目含 bge 迁移硬门槛）
- 项目内既有选型文档：`docs/2-ARCHITECTURE/ontology-integration-plan.md` §7.1 步骤 4（Phase 4 量化验收、两个显式 bge 选项、全量重处理要求）
- 项目内评测入口与 CPU 口径：`backend/evaluation/README.md`、`backend/evaluation/baselines/dense.py`、`backend/evaluation/run.py`
- 项目内迁移脚本：`backend/scripts/embedding_migration_bge_small_zh.sql`、`backend/scripts/reindex_all.py`

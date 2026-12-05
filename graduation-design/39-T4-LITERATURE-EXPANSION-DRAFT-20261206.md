# T4 · 文献核验（含论文重复条目纠错 · 2026-12-06）

| 属性 | 内容 |
|---|---|
| 生成日期 | 2026-12-06 |
| 依据 | `12-LITERATURE-AUDIT.md`（现有 62 条：原 38 + 新增 24） |
| 口径 | 已按 `06-FACTCHECK-AND-LITERATURE-REVIEW.md` 逐条核验；本地 PDF + 首页页锚 + 页数 + SHA256 为证据 |

---

## 零、重要更正：论文中已有同条目（2026-12-06 核对）

经论文 docx 参考文献表核对：本次候选 [63]–[66] **已经以论文编号 [38]–[41] 存在**，不能重复新增；否则会重复著录。

| T4 候选 | 论文现有编号 | 题名 |
|---|---|---|
| [63] Pal 2020 | **[38]** | Finding prerequisite relations between concepts using textbook |
| [64] Aroyehun 2020 | **[39]** | NLP-CIC @ PRELEARN... |
| [65] Cheng 2026 | **[40]** | ProPRL... |
| [66] Sourati 2026 | **[41]** | LAD-RAG... |

**结论**：现有论文 62 条已包含这 4 条，T4 的“62→66”不成立；如学院确实要求 66 条，需另选 4 条**未在 [1]–[62] 出现**的新文献（建议从 Li VGAE、Qu GNN、BreadthDepthFlux 等本地 PDF 候选再核），不能重复 [38]–[41]。

---

## 一、扩条方案（62 → 66；⚠️ 见 §零：本表实为重复核验）

| 新号 | 本地文件 | 建议落点 | 为什么补 | 核验状态 |
|---|---|---|---|---|
| [63] | `参考论文/1-领域本体构建/2011.10337_Pal_prerequisite_textbook.pdf` | 3.4.2 章节时序信号（从 [16] Roy 改挂） | 教材文本→显式/隐式先修的直接出处 | **A（已核）**：10 页；arXiv:2011.10337v1 |
| [64] | `参考论文/1-领域本体构建/2011.03760_Aroyehun_PRELEARN.pdf` | 5.2/5.3 PCR 指标 | 先修边可做 P/R/F1 的共享任务先例 | **A（已核）**：6 页；EVALITA 2020；arXiv:2011.03760v1 |
| [65] | `参考论文/1-领域本体构建/2608.03006_Cheng_ProPRL.pdf` | 3.4.3 图结构校验 | 反称正则/双向高置信惩罚，与防环+方向一致性最贴近 | **A（已核）**：8 页；arXiv:2608.03006v1 |
| [66] | `参考论文/2-RAG与GraphRAG/2510.07233_Sourati_LAD-RAG.pdf` | 4.2/4.3 版面切片 | 版面感知动态 RAG，补强创新点 2 的外文群 | **A（已核）**：24 页；arXiv:2510.07233v2 |

> 若需把 `2607.01852_Kreileder_chunking_eval.pdf`（分块策略对照评测）也纳入，则总数为 67；建议按学院要求决定是否加。

---

## 二、每条核验模板（必须填完才能进表）

| 字段 | 要求 |
|---|---|
| 题名 | 与 PDF 首页逐字一致 |
| 作者 | 全部作者，顺序一致；缺页时用页眉/首页 |
| 出处 | 期刊/会议/arXiv 编号 + 年卷期页 |
| DOI/URL | DOI 优先；无 DOI 用 arXiv abs 或出版社页 |
| 页锚 | 引用句所在的 PDF 页/段，写入本表备注 |
| 核验结论 | A/B/C（A=可追且字段齐；B=可追缺字段；C=风险） |

---

## 三、同时要修的三处引用（12 号 §3）
1. **5.2.2 [13] 错挂**：删 [13]，改为“本课题预研实测”或补 PostgreSQL FTS/zhparser 出处；
2. **3.4.2 [16] Roy 改挂 Pal 2020**：即新增 [63] 后改挂；
3. **1.2.2/2.2.1 加 Gruber 1993 原文**（12 号已核 DOI），[21] 保留综述位。

---

## 四、验收
- 总条数 66；[63]–[66] 每条均有页锚/出处/评级；
- 第 3–5 章不同条目数从 4/4/2 提升到 ≥12/10/8（12 号 §0 指标）；
- 正文引用编号与文献表一一对应，无 orphan/错挂。

> 本文件是 AI 草稿，不是最终文献表；不要未经 06 号协议核验直接写入论文。
---

## 五、逐条核验结果（2026-12-06）

核验方法：`pdfinfo` 页数/文件大小 → `pdftotext` 首页题名/作者/arXiv/会议 → 首页页锚 → `shasum -a 256`；未使用网络补全，故 arXiv 条目以本地 PDF + arXiv 编号为准。

| 新号 | 题名（逐字） | 作者 | 出处/标识 | 页数 | 首页页锚 | SHA256（前20） | 结论 |
|---|---|---|---|---:|---|---|---|
| [63] | Finding Prerequisite Relations between Concepts using Textbook | Shivam Pal; Vipul Arora; Pawan Goyal | arXiv:2011.10337v1 [cs.LG], 20 Nov 2020 | 10 | 首页标题+摘要（textbook order→explicit/implicit prerequisites） | 8050fafdc39da54e2244 | **A** |
| [64] | NLP-CIC @ PRELEARN: Mastering prerequisites relations, from handcrafted features to embeddings | Jason Angel; Segun Taofeek Aroyehun; Alexander Gelbukh | EVALITA 2020；arXiv:2011.03760v1 [cs.CL], 7 Nov 2020 | 6 | 首页摘要（PRELEARN task，ranked first） | f55c3a4b2bd214af8a0f | **A** |
| [65] | ProPRL: Property-Aware Prerequisite Relation Learning in Educational Knowledge Graphs | Xinghe Cheng; Jiapu Wang; Chaobo He; Ruihai Dong; Quanlong Guan | arXiv:2608.03006v1 [cs.AI], 4 Aug 2026 | 8 | 首页摘要（Irreversibility Constraint/anti-symmetry） | d0468a5f46bdab12051f | **A** |
| [66] | LAD-RAG: Layout-aware Dynamic RAG for Visually-Rich Document Understanding | Zhivar Sourati; Zheng Wang; Marianne Menglin Liu; 等（共 11 人） | arXiv:2510.07233v2 [cs.CL], 28 Feb 2026 | 24 | 首页摘要（layout graph + dynamic retrieval） | e1a4e79a3d44db09f8ab | **A** |

### 逐条落点判断
- [63]：Pal 明确“using textbooks 的内容与讨论顺序”估计显式/隐式先修 → 直接支撑 3.4.2 章节时序信号；
- [64]：PRELEARN 任务是“概念对是否先修”的分类/评测先例 → 支撑 5.2/5.3 自造 PCR/DP 指标的外部锚；
- [65]：ProPRL 的 anti-symmetry regularizer 惩罚双向高置信 → 直接支撑 3.4.3 图结构校验/防环；
- [66]：LAD-RAG 的 layout graph + dynamic retrieval → 支撑 4.2/4.3 版面切片与动态证据检索。

**结论**：[63]–[66] 均 A 级可引用；无伪造、无缺页/题名不符。但**它们已分别对应论文 [38]–[41]**，不能重复新增；如学院要求 66 条，请另选 4 条未使用文献。4 条均为 arXiv/会议预印本，不虚构 DOI；正式定稿按学院要求决定是否补正式出版版本。

> 引用时使用 [63]–[66] 编号；原文 PDF 路径与 SHA 见上表。
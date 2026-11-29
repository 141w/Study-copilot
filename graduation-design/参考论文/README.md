# 参考论文库（毕设文献精读与候选池）

> **2026-10-27 整理**：27 篇外文 PDF 不再单列 `4-外文精读·已复核/`、`5-外文候选·仅著录/` 两组，按中文文献的**用途三分类**并入 `1-领域本体构建/`、`2-RAG与GraphRAG/`、`3-领域问答系统应用/`。每篇外文的采纳结论直接写进所在分组表。两份「外文补查」工作稿已归并删除，可回查的著录与结论保留在本文件第 6、7 节。
>
> **统计**：PDF 共 **51 篇** = 中文 **24** + 外文 **27**；分组为 1 组 25（中 13 / 外 12）、2 组 20（中 6 / 外 14）、3 组 6（中 5 / 外 1）。外文按 **26 项工作**计——Docling 技术报告与 toolkit 论文算同一项工作的两篇。
>
> **2026-10-29 增补（6 篇中文，全部已取得全文并逐篇核验）**：先修关系识别硕士论文 3 篇（钱文琛/田沐阳/蒋润宇）入 1 组；同课先例 2 篇（耿海军期刊、李钰卓期刊）入 1 组；同课问答系统硕士论文 1 篇（蒲伟）入 3 组。采纳结论：**必引 4**（钱文琛、田沐阳、蒋润宇、蒲伟）、**条件必引 1**（耿海军，待学院认定汉斯 OA 刊物）、**可引 1**（李钰卓）。
>
> **命名**：中文保留 CNKI 下载名；外文保留 `arXiv编号_作者_短题名.pdf`（原 `arXiv:` 冒号前缀已去除，避免跨平台传输问题）。
>
> **提交卫生**：目录内 `.gitignore` 已忽略 `*.pdf` / `*.caj` / `.DS_Store`（正文池 `du -sh` 实测约 92M，其中外文 27 份约 57M），只让索引与清单进版本库。

## 4. 4-任务书新增外文[7]-[10]（2026-11-24 导师返回版任务书新增）

> 导师 2026-11-24 返回版任务书把参考文献由 6 篇扩至 **10 篇**，新增 [7]–[10] 四篇外文。著录已于 2026-11-24 逐篇外部核验（arXiv API / Crossref），全文已取得并抽取带页锚文本至 `netqa_corpus/_derived/refs_fulltext_foreign/`。其中 **[8] Oyewale** 为已完成《外文翻译》的指定篇（译文见 `毕业论文所需材料20261012/外文翻译_Oyewale_LLM驱动本体构建.docx`）。

| 任务书编号 | 文件 | 核验 | 论文落位 |
|---|---|---|---|
| [7] | `[7]Yu_OntoMetric_arXiv2512.01289_2025.pdf` | ✔ arXiv 已核（2025-12-01） | 第 2/3 章同构先例：顶层 Schema 驱动 + LLM 辅助抽取 + 校验闭环 |
| [8] | `[8]Oyewale_LLM-Ontology-ICSC2026.pdf` | ✔ Crossref 已核（DOI 10.1109/icsc67292.2026.00044） | 第 2 章相关工作；**外文翻译指定篇** |
| [9] | `[9]Bian_LLM-KG-survey_arXiv2510.20345_2025.pdf` | ✔ arXiv 已核（2025-10-23） | 第 2 章综述分类学（Schema-constrained vs Schema-free） |
| [10] | `[10]Text2KGBench_ISWC2023.pdf` | ✔ Crossref 已核（DOI 10.1007/978-3-031-47243-5_14） | 第 3/5 章本体构建内在评测基准（Ontology Conformance / 幻觉三元组率） |

> **引用铁律**：四篇虽已全文在手，但按 `06-FACTCHECK-AND-LITERATURE-REVIEW.md` 三步协议的逐条主张核验尚未完成；论文引用其具体数值前须先完成该核验。开题报告仅引用其框架定位（该部分已核验）。

---

## 0. 先给结论

- **外文并入中文三分类，不另建「外文」组**。分组依据是「在本课题里干什么」，不是语种：本体/关系/知识结构 → 1 组；RAG/GraphRAG/解析/切片/检索/评测 → 2 组；领域问答与文档问答应用 → 3 组。
- **采纳口径**：外文**必引 16 项 / 可引 7 项 / 备选 1 项 / 不采纳 2 项**；中文（2026-10-29 新增 6 篇）**必引 4 / 条件必引 1 / 可引 1**——必引：钱文琛、田沐阳、蒋润宇（先修识别三条技术路线）、蒲伟（同课问答系统）；条件必引：耿海军（全文已核，待学院对汉斯 OA 刊物的认定）；可引：李钰卓（同课教学改革，份量轻，只作述评佐证）。
- **建议进正文的最小集（16 项）**：Lewis 2020、Edge 2024、Gao 2023、Liang 2018、Pal 2020、Aroyehun 2020、ProPRL 2026、Stavrinides-Zuev 2023（课程先修网络）、HippoRAG、LightRAG、RAPTOR、LAD-RAG、Docling×2、SlideVQA、Qu 2024 语义分块代价、Kreileder 2026。这 16 项分别压在第 1 章（RAG/GraphRAG 起点与分类轴）、第 2 章（先修关系学理）、第 3 章（图护栏与拓扑分层）、第 4 章（切片/版面/检索）、第 5 章（评测协议）五个位置，已够用；其余只作 Related Work 补位。
- **可引 7 项**：Roy 2018、LectureBank 2018、Li VGAE 2021、Qu GNN 2023、AdaptiveRAG 2024、SelfRAG 2023、Zuev-Stavrinides 2025（广度/深度/流量）。**备选 1 项**：Kaur 2019。**不采纳 2 项**：DKT 2015、Xu 2025（留档，不进参考文献）。
- **三条硬边界**：① Liang 全文**没有** Kahn 或拓扑排序（实测计数 0）；Stavrinides-Zuev 2023 给了 DAG 与拓扑分层，但 Kahn 的具体实现出处仍要另找；② HippoRAG 的 PPR **不设最大跳数**，0.5 是重启概率不是层数，不能替代先修回溯的深度上限；③ 同课中文先例已存在且**已全文核验 3 条**（耿海军 2025、蒲伟 2021、李钰卓 2026，PDF 均在库），新颖性只能写差异型论证，不能写「没人做过」。

**对本项目最直接的四条帮助**：

1. **图护栏有学理了**：Liang 的严格偏序两公理 + ProPRL 的反称正则 + Stavrinides-Zuev 的拓扑分层，可直接支撑 05 的消环、传递约简与层级划分；但 Kahn 的具体实现出处另找，strong/weak 与别名归一仍须自证。
2. **先修弱信号有了完整链条**：Pal 的「教材顺序→显式/隐式先修」给出信号来源，Aroyehun 的 PRELEARN 给出「先修边可做 P/R/F1」的评测形态；本课题的章节序 + 共现 + 协议栈层序正好落在两者之间。
3. **切片取舍可以正面写**：Qu 2024 与 Kreileder 2026 都是「语义分块不划算」的负结果，RAPTOR 给「整句不切 + 预算停止」，SlideVQA / Docling / LAD-RAG 给「版面感知」同类；创新点 2 从此写成「有同类、差异清楚」，而不是「没人做过」。
4. **评测协议可以直接拼**：Aroyehun（先修边 P/R/F1）+ Kreileder（AQS）+ Gao（指标清单）+ 陈旭海（Friedman/Wilcoxon/Bonferroni/加权 κ）足以支撑 Net-Eval 的指标与统计章。

### 与任务书 6 篇的关系

《2任务书（王玮琦）.doc》参考文献栏由指导教师下达 **6 篇**：[1] OntRAG（周志洪，计算机科学与探索 2026(7)，DOI 10.3778/j.issn.1673-9418.2605068）、[2] 田炜（通信技术 2025,58(10):1106-1112）、[3] 刘耀（计算机科学 2018,45(1):130-132,156）、[4] 刘欣羽（长江科学院院报 2026(3)）、[5] 于尚仟（计算机科学与探索 2026(10)）、[6] 陈旭海（情报理论与实践 2026(8)）。**这 6 篇全部在本池内，且全文级复核通过**（评级 A / B+ / B / B- / B+ / B）。其余 39 篇是本课题自行补充的精读与候选池。

注意：任务书把 4 篇网络首发写成了正式年卷期，而成文时 CNKI 可能仍标 `[J/OL]`——临稿前须逐条复查是否已见刊，年卷期格式二选一，不要混用。

## 1. 1-领域本体构建（20 篇 = 中文 8 + 外文 12）

| 文件 | 作者 | 出处（首页所印 / arXiv 标识） | 结论 | 对本课题的用法 |
|---|---|---|---|---|
| `从文本中构建领域本体技术综述_任飞亮.pdf` | 任飞亮、沈继坤、孙宾宾、朱靖波 | 计算机学报 2019, 42(3)；DOI 10.11897/SP.J.1016.2019.00654 | B | 本体构建任务分解；概念抽取约 70.8%、关系 F1 约 50%，规模增大性能迅速下降；「基于应用的评价」与 M0–M5 同构 |
| `一种基于大模型的工业领域本体自动化构建方法_田炜.pdf` | 田炜、李霜、谢宇、滕磊 | 通信技术 2025, 58(10):1106-1112；DOI 10.3969/j.issn.1002-0802.2025.10.010 | B+ | Re-Judge 三标准（勿重复定义同名同义类 / 公理与一致性 / 命名清晰）；类覆盖率阈值 ≥0.55；四维评分换基座复测 |
| `领域顶层本体研究：模型与构建方法_张善庄.pdf` | 张善庄、刘怀亮、赵舰波、亓艳伟 | 情报杂志 2024, 43(7):112-121 | B- | 关系四字段（来源/关系名/定义域/值域）+ 反义关系；BERT-wwm+Kmeans+轮廓系数定类数的 0-LLM 归类路径 |
| `基于领域本体的文本分割方法研究_刘耀.pdf` | 刘耀、帅远华、龚幸伟、黄毅 | 计算机科学 2018, 45(1):130-132,156；DOI 10.11896/j.issn.1002-137X.2018.01.021 | B | 四源加权 0-LLM 扩词；边界级 P/R/F；「颗粒度不需要细分到句子级别」；过短段落缺属性词，对应 `low_text` |
| `领域本体学习语料的自动获取与预处理方法研究_王思丽.pdf` | 王思丽、祝忠明、刘巍、杨恒 | 图书馆学研究 2019 年第 20 期 | B | 七工具分词实测（NLPIR 0.890 / LTP 0.883 / THULAC 0.878 / HanLP 0.846）；词典 Y/D/S/F/C/Z 字段与 0.95 匹配阈值；耗时重复 3 次取最小 |
| `基于初中物理课程的学科领域本体库构建研究_赵呈领.pdf` | 赵呈领、黄志芳、万力勇等 | 电化教育研究 2014 年第 8 期（总第 256 期），页 64—70；DOI 10.13811/j.cnki.eer.2014.08.010 | B | 三位教师多数表决标注；「基础关系 / 前驱后继关系」分档，正是 strong/weak 的同类；属性含难易程度、重要程度、知识点类型 |
| `“互联网+教育”领域本体可视化构建与结构分析_鲍婷婷.pdf` | 鲍婷婷、陈丽、郑勤华、王怀波 | 电化教育研究 2022 年第 06 期（总第 350 期），页 39—45；DOI 10.13811/j.cnki.eer.2022.06.006 | B | 编码训练 + Kappa=0.905（N=441）；细化度漏斗（1868 概念对→1121 条上下位）；1001 概念 / 1395 连边 |
| `本体驱动的复杂产品设计模型集成_董梦如.pdf` | 董梦如、王国新、鲁金直、阎艳 | 计算机集成制造系统 2025, 31(10)；DOI 10.13196/j.cims.2023.0299 | B | 同名实体 `equal_to` 消歧四字段；OntoQA 六式（RR/AR/IRS/CR/P/Coh）；效率实验扣除工具加载时间 |
| `知识图谱驱动的计算机网络课程教学改革研究_耿海军.pdf` | 耿海军、郭之萱、程晨、曹学飞 | 创新教育研究, 2025, 13(10): 311-320. DOI 10.12677/ces.2025.1310794（汉斯 OA，全文已核） | **条件必引** | 同课先例中定量最全：对照班期末均分 78.6±8.2 vs 70.3±9.5、优秀率 30% vs 12%、问卷 98 份（α=0.89 / KMO=0.82）；关系仅上下位/因果/关联/属性 4 类，**无先修/易混**；BERT-BiLSTM-CRF 监督抽取 + 3 名教师人工校验。**两处坑**：① 初稿 [1] 作者顺序写成「曹学飞, 等」，实际第 3 作者是程晨，须改为「耿海军, 郭之萱, 程晨, 等」；② 其「先修」指课前预习教学环节，不是先修关系 |
| `基于知识图谱的计算机网络课程教学改革与探索_李钰卓.pdf` | 李钰卓 | 中国电子商情, 2026(17): 22-24. DOI 10.3969/j.issn.1006-6675.2026.17.08（万方收录，DOI 已核） | 可引 | 又一条 2026 同课先例：超星学习通模板导入、200+ 知识点、人工填前驱后继、过程性评价改革；**零定量实验**、商业评论栏目，只作 1.2.4 述评与需求佐证，不进承重位 |
| `1801.06481_Liang_partial_order.pdf` | Liang C, Ye J, Zhao H, Pursel B, Giles C L | arXiv:1801.06481（2018） | **必引** | **先修 = 严格偏序**：Def 1 传递性与反对称两公理、DAG 表示、传递约简唯一且是子图、查询数上下界（传递约简规模 ≤ m ≤ 闭包规模）。不可借：无 Kahn/拓扑排序、二值 oracle、无 strong/weak、无别名合并 |
| `2011.10337_Pal_prerequisite_textbook.pdf` | Pal S, Arora V, Goyal P | arXiv:2011.10337（2020） | **必引** | 教材文本→显式/隐式先修；统计法优于 RefD（Wikipedia 链接结构），且不需要人工标注；与本课题「课件章节序 + 共现」的弱信号路径最贴 |
| `2011.03760_Aroyehun_PRELEARN.pdf` | Aroyehun S T, Angel J, Gelbukh A | EVALITA 2020；arXiv:2011.03760 | **必引** | PRELEARN 共享任务证明先修对可做二分类并报 P/R/F1：in-domain 平均 F1 0.887、cross-domain 0.690；Net-Eval 的「先修边检出率」可类比 |
| `2608.03006_Cheng_ProPRL.pdf` | Cheng X, Wang J, He C, Dong R, Guan Q | arXiv:2608.03006（2026） | **必引** | 反称正则（同一概念对双向同时高置信受罚）与 Liang 的反对称公理对应；概念-资源超图 + 有向学习行为图；ACC/F1/AUC 相对提升 1.96%–6.11% |
| `1811.12640_Roy_concept_prerequisite.pdf` | Roy S, Madhyastha M, Lawrence S, Rajan V | arXiv:1811.12640（2018） | 可引 | 先修的定义句「C1 是 C2 的先修，当且仅当理解 C2 必须先掌握 C1」；PREREQ 监督式 + 少标注 + 视频播放列表弱监督；Related Work 定义用 |
| `1811.12181_Li_LectureBank.pdf` | Li I, Fabbri A R, Tung R R, Radev D R | arXiv:1811.12181（2018） | 可引 | 「该先学什么」任务与数据集：1,352 份英文讲义 / 60 门课 / 208 个人工先修对；先修链可服务阅读列表与检索排序 |
| `2105.03505_Li_VGAE_ACL21.pdf` | Li I, Yan V, Li T, Qu R, Radev D | ACL 2021: 1005-1011；DOI 10.18653/v1/2021.acl-short.127 | 可引 | 无监督跨域先修链（CD-VGAE，NLP→CV/BIO）；用于方法族谱与「为什么本课题不做跨域迁移」的对照 |
| `2312.09802_Qu_prereq_GNN.pdf` | Qu X, Shang X, Zhang Y | arXiv:2312.09802（2023） | 可引 | 有向 GNN + 2-WL 的监督式 SOTA（MOOC/LectureBank/UCD）；用来论证「无标签预算不上监督模型」 |
| `1906.04698_Kaur_curriculum_lak19.pdf` | Kaur P, Polyzou A, Karypis G | LAK 2019；arXiv:1906.04698 | 备选 | 用历史成绩做因果推断（ATE、doubly robust）反推课程依赖；只到课程级、非概念级，可作「弱先修信号」讨论，说明本课题为何改用章节序 |
| `1506.05908_Piech_DKT.pdf` | Piech C, Spencer J, Huang J, et al. | arXiv:1506.05908（2015） | 不采纳 | 学习者知识追踪（AUC 0.86 vs BKT* 0.69，标准 BKT 0.67）；本项目没有答题序列，不做学习者建模；只在讨论章一句带过，不进参考文献 |
| `2210.01269_CoursePrerequisiteNetworks.pdf` | Stavrinides P, Zuev K M | Applied Network Science 2023, 8(1):19；DOI 10.1007/s41109-023-00543-w（PDF 为 arXiv:2210.01269v3） | **必引** | CPN 必为 DAG（课程时间序）；拓扑排序**非唯一**，不能用一条拓扑序硬排名；**拓扑分层**把节点分成拓扑等价层（Caltech 7 层），可发现隐藏先修；入度=专业化、出度=基础性、中介=桥梁课；Caltech 771 节点/772 边、LCC 436/747、平均入/出度 1.70、74% 课程 1–2 门先修、63% 是 dead end、总度幂律 γ=2.48、ρ_in,out=−0.13、PageRank-中介 ρ=0.34 |
| `2506.23510_BreadthDepthFlux.pdf` | Zuev K M, Stavrinides P | Network Science 2025, 13: e17；DOI 10.1017/nws.2025.10013（PDF 为 arXiv:2506.23510v1） | 可引 | 三个**传递约简不变**的全局指标：广度 B=n/T、深度 D=汇点平均层号、流量 Φ=逐层净入/出边；CIT B=110.14 / D=2.37 / Φ=−0.35；可直接给本课题 208 概念 / 458 候选边的图做结构体检，报告层数、宽度与知识流 |
| `概念间先修关系识别算法的研究及其应用_钱文琛.pdf` | 钱文琛（导师朱新宁） | 硕士学位论文[D]. 北京: 北京邮电大学, 2024（答辩 2024-05-27；CNKI 收录年待核） | **必引** | 先修识别中文路线①：GNN(R-GCN)+RoBERTa+变分+半监督伪标签迭代（ITRGM），维基文本 + 图结构双特征；3 个公开数据集 AUC/F1/Acc/AP 全面超 BERT/RoBERTa/XLNet、MooC-RF、PREREQ、MHVGAE；需标注与外部知识——反衬本文 0-LLM 课件内信号；附带「先修 + 知识追踪」个性化习题推荐（自定 ACMIR 指标） |
| `基于MOOC数据的概念抽取和先修关系识别方法研究_田沐阳.pdf` | 田沐阳（导师文一凭） | 硕士学位论文[D]. 湖南科技大学, 2024（所在地待核；CNKI 收录年待核） | **必引** | 先修识别中文路线②：规则（词性+上下文）+ 图传播概念抽取（CE-RGPA，数学 F1 0.538 / 计算机 0.487，超 PMI/TextRank/TPR/CCP）+ 字幕依存句法树先修识别（抗噪声传播）；中文 MOOC 字幕语料；其「候选规则 + 图传播排序」与本文词典驱动 0-LLM 标注同类可对照 |
| `基于教育数据的先修关系识别与有序知识图谱构建_蒋润宇.pdf` | 蒋润宇（导师张宇） | 硕士学位论文[D]. 哈尔滨: 哈尔滨工业大学, 2021（工程硕士，计算机技术，答辩 2021-06；CNKI 收录年待核） | **必引** | 先修识别中文路线③：预训练短语抽取（BERT+字典 F1 47.10）+ 图传播概念抽取 + 多源信息融合先修识别（三层 BiLSTM+交叉注意力）P/R/F1 73.51/44.85/55.67，超 RefD、CPR-Recover、PRinMOOC、iPRL 四基线；其基线族（Liang 2015 RefD / Liang 2017 CPR-Recover / Pan 2017 PRinMOOC / Lu 2019 iPRL）即先修识别方法学谱系——**与 [15] Liang 2018 是同团队不同论文，勿混引** |

**本组作用**：本体构建流程、关系校准与词表扩充的参照系。中文 13 篇的价值集中在「关系校准协议」「别名归一」「扩词路径」；外文 10 篇补的是中文池没有的两件事——**先修关系的数学定义**（Liang 的严格偏序、ProPRL 的反称正则）与**先修关系的可评测形态**（Aroyehun 的 P/R/F1、Pal 的教材弱信号）。**2026-10-29 新增 3 篇中文硕士论文（钱文琛/田沐阳/蒋润宇）补齐「先修关系识别」的中文技术路线**（半监督图神经网络 / 规则+图传播+句法树 / 多源信息+注意力），三者共同短板是全部依赖训练数据或人工标注——正好反衬本文 0-LLM 课件结构信号；耿海军、李钰卓与赵呈领构成本课题的同课程先例群。

## 2. 2-RAG与GraphRAG（20 篇 = 中文 6 + 外文 14）

| 文件 | 作者 | 出处（首页所印 / arXiv 标识） | 结论 | 对本课题的用法 |
|---|---|---|---|---|
| `OntRAG：领域本体GraphRAG的等保报告质量审核框架_周志洪.pdf` | 周志洪、李建华、潘理等 | 计算机科学与探索[J/OL]，网络首发 2026-07-29；DOI 10.3778/j.issn.1673-9418.2605068 | **A** | 本体 + GraphRAG 同构问题；`Score=α·sim+β/(1+dist_onto)`，α=0.7/β=0.3；分层抽样 + Kappa=0.82；`filter_doc` 文档隔离；变异测试；R1/R2/R9 失败原因 |
| `检索增强生成综述：方法与应用_王鑫林.pdf` | 王鑫林、李岩、马超凡、李硕 | 计算机科学 2026, 53(7)；DOI 10.11896/jsjkx.251000089 | B+ | 分块族谱 7 法（CFIC/LE/MoG/LumberChunker/VGC/DCS/Late Chunking）；VGC 的「表格行独立分块」与我们方向相反，必须自证取舍；EM/ACC/P/R/F1/MRR/NDCG 公式 |
| `面向学术长文本重构与问答的多智能体RAG框架_于尚仟.pdf` | 于尚仟、郑俊褒 | 计算机科学与探索[J/OL]，网络首发 2026-10-13；DOI 10.3778/j.issn.1673-9418.2605042 | B+ | 「固定长度切块破坏语义与版面关联→检索错配与幻觉」；以完整段落或独立表格为最小单元；θ=0.7 / τ=0.85 / k=10；ETS 处理拒答与证据不足 |
| `基于检索任务规划与验证反思机制的Agentic_RAG方法_张浩然.pdf` | 张浩然、郝文宁、靳大尉等 | 计算机科学 2026, 53(8)；DOI 10.11896/jsjkx.250600116 | B | 规划—重规划死循环（τ=0.8 时频率峰值 1.6）；双重检索延长响应；4×V100 + SFT/PPO 微调 Qwen3-14B——成本证据 |
| `面向地缘政治议题的Agentic_RAG开源情报自动分析方法研究_陈旭海.pdf` | 陈旭海、吕家璇、郑志恒 | 情报理论与实践[J/OL]，网络首发 2026-08-10 | B | 双轨 RACE/FACT；Friedman + Wilcoxon + Bonferroni + Cohen's dz + 加权 κ 全套统计；消融：子问题分解 −0.0422、多轮检索 −0.0315、上下文压缩 −0.0131；BGE-M3 + BM25 融合写法 |
| `检索增强生成技术研究综述_吴璇.pdf` | 吴璇 等（云南财经大学） | 计算机工程与应用 2025, 61(20):19-35；DOI 10.3778/j.issn.1002-8331.2501-0061 | B- | 分块四类（固定/递归/文档特定/语义）+ 前沿三种；「没有适用于任何场景的完美分块」；表 1 十四条优化策略各给适用/不适用判据；检索与生成分离评估 |
| `2005.11401_Lewis_RAG.pdf` | Lewis P, Perez E, Piktus A, et al. | NeurIPS 2020；arXiv:2005.11401 | **必引** | RAG 原始出处：参数记忆 + 非参数向量索引；provenance 与知识更新的动机；第 1 章问题定义、第 2 章技术路线 |
| `2404.16130_Edge_GraphRAG.pdf` | Edge D, Trinh H, Cheng N, et al. | arXiv:2404.16130（2024） | **必引** | GraphRAG 原始出处：实体图 + 社区摘要 + map-reduce 全局回答；comprehensiveness 胜率 72%–83%（p<.001）。本课题只做局部先修回溯，不做全局摘要，差异要写明 |
| `2312.10997_Gao_RAG_survey.pdf` | Gao Y, Xiong Y, Gao X, et al. | arXiv:2312.10997（2023） | **必引** | Naive / Advanced / Modular 三范式；检索 / 生成 / 增强三支柱；评测框架与基准清单——与王鑫林、吴璇构成三条分类轴 |
| `2410.05779_Guo_LightRAG.pdf` | Guo Z, Xia L, Yu Y, et al. | arXiv:2410.05779（v3 2025-04-28） | **必引** | OntRAG 的方法母本；节点/边字段（Entity/Type/Description/**Original Chunks ID**、Source/Target/**Keywords**）；增量并图；成本对照 610 次调用 vs <100 token、1 次调用 |
| `2405.14831_Gutierrez_HippoRAG.pdf` | Gutiérrez B J, Shu Y, Gu Y, et al. | NeurIPS 2024: 59532-59569；DOI 10.52202/079017-1902 | **必引** | node specificity（按概念被抽出的 passage 数取倒数，0-LLM 权重）；同义边阈值 τ=0.8；节点→passage 两级聚合；**PPR 不设最大跳数，0.5 是重启概率**——不能替代深度上限 |
| `2401.18059_Sarthi_RAPTOR.pdf` | Sarthi P, Abdullah S, Tuli A, et al. | arXiv:2401.18059（ICLR 2024） | **必引** | 整句溢出规则（超 100 token 整句移入下一块）；collapsed tree 的预算停止式截断；同一阅读器 ± 结构的控制变量法；4% 摘要幻觉率——不做生成式摘要层的直接依据 |
| `2510.07233_Sourati_LAD-RAG.pdf` | Sourati Z, Wang Z, Liu M M, et al. | arXiv:2510.07233（2025） | **必引** | 版面感知动态 RAG：符号文档图 + 神经嵌入；跨页依赖；>90% perfect recall 且无需 top-k 调参；与创新点 2 最贴的外文同类 |
| `2408.09869_Auer_Docling_TR.pdf` | Auer C, Lysak M, Nassar A, et al. | arXiv:2408.09869v5（2024-12-09） | **必引** | v1.0 只覆盖 PDF（PPTX/pptx/PowerPoint/DOCX 出现 0 次）；72 dpi 版面、TableFormer 2–6 秒/表、EasyOCR 216 dpi、CPU 每页 30 秒以上；自陈图内文字丢失、跨栏段落拆断、表头逐列重复 |
| `2501.17887_Livathinos_Docling_toolkit.pdf` | Livathinos N, Auer C, Nassar A, et al. | AAAI 2025 Workshop；arXiv:2501.17887 | **必引** | **「Docling 支持 PPTX」只能引这一条**；非 PDF 走 simple pipeline，底层就是 python-docx / **python-pptx** / openpyxl——与我们同源，差异在递归 group 变换、绝对 bbox 行聚类、OCR 与 span 回映 |
| `2410.13070_Qu_semantic_chunking_cost.pdf` | Qu R, Tu R, Bao F | arXiv:2410.13070（2024） | **必引** | 语义分块的计算成本没有被稳定增益证明；固定大小/递归在文档检索、证据检索、答案生成三类任务上不落下风；支撑 128 token 窗口 + 表格原子化的取舍 |
| `2607.01852_Kreileder_chunking_eval.pdf` | Kreileder V J J, Reisinger J, Fischer A | arXiv:2607.01852（2026） | **必引** | 学术长文本上 cluster-based 语义分块未胜固定/递归；提出 AQS（faithfulness + answer relevancy）；RAGAs faithfulness 在中端硬件上可靠性有限——Net-Eval 不能只用 LLM 裁判 |
| `2403.14403_Jeong_AdaptiveRAG.pdf` | Jeong S, Baek J, Cho S, Hwang S J, Park J C | arXiv:2403.14403（NAACL 2024） | 可引 | 按查询复杂度选 no / one / multi-step，时间 0.35 / 3.08 / 27.18 秒；与本课题 `source_type` 分道同族，但本课题只做课件/题库两档，不做三档分类器 |
| `2310.11511_Asai_SelfRAG.pdf` | Asai A, Wu Z, Wang Y, Sil A, Hajishirzi H | arXiv:2310.11511（2023） | 可引 | reflection tokens 需要训练 critic 模型；用来说明「为什么不做迭代反思闭环」的训练与延迟代价；与张浩然、陈旭海并引 |
| `2505.01457_Xu_multi_granularity_vis_rich.pdf` | Xu M, Wang Z, Cai H, Zhong R | arXiv:2505.01457（2025） | 不采纳 | 3 页挑战赛系统描述；多模态/视觉富文档路线（MMDocIR、M2KR），与文本-only + 128 token 窗口不同；只留档，不引 |

**本组作用**：第 4 章切片与检索的主文献群。三条可直接落地的线：① **切片取舍**——Qu 2024 与 Kreileder 2026 都是「语义分块不划算」的负结果，正好支撑固定 token 窗口 + 表格原子化；② **版面与表格**——SlideVQA（见 3 组）、Docling 两篇、LAD-RAG 构成「版面感知」文献群，但都没有 PPTX 递归 group 变换 + 绝对 bbox 行聚类 + span 不变式，这是自证边界；③ **图检索**——HippoRAG 的 node specificity / 两级聚合可借，LightRAG 的字段与增量并图可借，但 PPR 不能替代深度上限。

## 3. 3-领域问答系统应用（5 篇 = 中文 4 + 外文 1）

| 文件 | 作者 | 出处（首页所印 / arXiv 标识） | 结论 | 对本课题的用法 |
|---|---|---|---|---|
| `基于本体的领域自动问答系统研究_朱淑媛.pdf` | 朱淑媛、罗军 | 计算机应用与软件 2019, 36(8):99-105；DOI 10.3969/j.issn.1000-386x.2019.08.018 | B+ | 解析层/答案层分段归因；推理机开启使 F 75.27%→80.6%；**「扩展深度会导致问题意图偏移」**——先修回溯必须设深度上限的唯一直接中文证据 |
| `基于Graph_RAG的汉江流域水工程调度知识库与问答系统研究_刘欣羽.pdf` | 刘欣羽、王权森、王现勋等 | 长江科学院院报[J/OL]，网络首发 2026-03-05；DOI 10.11988/ckyyb.20250947 | B- | 表头红框人工标注→简单型/复杂型表格二元分类；三条硬指令（0 值也写出 / 逐字照抄 / 负值写负号）；图谱完整性 <0.3 触发 max_gleanings；name/description 余弦 <0.6 判冲突实体 |
| `基于知识图谱与RAG技术的野生菌智能问答应用_杨宁.pdf` | 杨宁、冷震北、谭坤淋、钱晔 | 计算机应用与软件[J/OL]，网络首发 2026-08-11 | C+ | CBG-TG 91.59/86.37/88.90；关系抽取选规则模板的成本论证；图谱未命中时明确标注「模型自主生成」、核实后回填——pending→已核实→入库状态机的同类先例 |
| `基于领域本体和大模型的档案编研成果知识图谱构建——以电力公司志为例_宋辉.pdf` | 宋辉 等 | 档案管理 2025 年第 6 期（总第 277 期），页 86—89；DOI 10.15950/j.cnki.1005-9458.2025.06.009 | D | 四层框架（数据/概念/抽取/图谱）+ 五核心类 + 本地 Qwen2.5-14B；**无定量实验**，语料规模、三元组数、基线、指标、标注一致性一律未给，只可作形态参考 |
| `基于知识图谱的计算机网络课程问答系统设计与实现_蒲伟.pdf` | 蒲伟（导师王恒、田程） | 硕士学位论文[D]. 银川: 宁夏大学, 2021（专业硕士，计算机技术，完成 2021-04；CNKI 收录年 2021/2022 待核）DOI 10.27257/d.cnki.gnxhc.2021.001477（已解析至中国 DOI 中心） | **必引** | 与本文最同构的同课问答系统先例：监督式 BiLSTM+CNN-CRF 实体识别（P 89.45 / R 87.52 / F1 88.47）+ Att-CNN 关系识别（91.63 / 90.58 / 91.72）、Neo4j、问句分类 + 规则模板 + Cypher 查询；**全文实测 0 次「先修/前驱/后继」——不建模先修关系**；无 LLM、无 RAG、无向量检索；系统层仅界面截图、无端到端定量评测。1.2.4 的核心对照；其抽取指标作「监督式路线」参照（跨环境不可比） |
| `2301.04883_Tanaka_SlideVQA.pdf` | Tanaka R, Nishida K, Nishida K, Hasegawa T, et al. | AAAI 2023, 37(11):13636-13645；DOI 10.1609/aaai.v37i11.26598 | **必引** | **英文数据集，不是日文**；9 类版面标签（Title/Page-text/Obj-text/Caption/Other-text/Diagram/Table/Image/Figure）；reading order 的任务级定义；JEM/JF1 联合指标；top-3 与 oracle 双设定；**deck 不跨划分**；每图平均 1,488.88 个 OCR token——整页编码不可迁移 |

**本组作用**：垂直领域「本体/图谱 + 问答」的落地样本，用来论证选题的现实需求与系统形态（问题理解→本体映射→查询生成→答案/推理）。真正可借的是朱淑媛的「分段归因 + 深度上限」、刘欣羽的「表头标注 + 表格文本化三指令」、杨宁的「未命中标注 + 核实回填」；宋辉只能引框架、不能引数字。蒲伟 2021 是本组与本文最同构的同课问答系统先例（监督式抽取 + 模板问答 + Neo4j，无先修关系、无系统层评测），是 1.2.4 差异型述评的核心对照。SlideVQA 放在本组，是因为它是「幻灯片作为问答证据」的直接应用形态；但它对本课题的主要价值仍在切片与评测协议。

## 4. 中文 18 篇全文级评级（保留 v2 证据）

**取证方式**：18/18 用 PyMuPDF 抽全文（498,881 字符、229 页，带 `<<<PAGE N>>>` 页锚）。6 路只读子代理做全文精读，另 8 篇（王鑫林、吴璇、张浩然、陈旭海、刘欣羽、朱淑媛、杨宁、宋辉）的关键页由本人直读。所有进入本节的数字与引句都标注页码，且经归一化 grep（NFKC + 去空白与逗号）逐条回原文验证：**909 条数字/著录主张 → 883 条命中（97.1%），另抽 175 条引句复核命中 163 条**。判为伪造并整份拒用的 24 条、未取证的 2 条列在本节末「复核与拒用」。

**评级三轴**：**选题同构**（问题域是否同类）/ **方法可借**（能否落到本体、切片、检索、评测四个环节之一）/ **可引度**（著录稳定性：正式卷期=高，`[J/OL]` 网络首发=中，正文页码未印=中偏低）。

**分布**：A 1（OntRAG）/ B+ 4（王鑫林、于尚仟、朱淑媛、田炜）/ B 8（张浩然、陈旭海、任飞亮、刘耀、鲍婷婷、董梦如、王思丽、赵呈领）/ B- 3（吴璇、刘欣羽、张善庄）/ C+ 1（杨宁）/ D 1（宋辉）。

| # | 论文 | 综合 | 选题 | 方法 | 可引 | 关键证据（页码） |
|---|---|---|---|---|---|---|
| 1 | OntRAG（周志洪） | **A** | 高 | 高 | 中[J/OL] | 类型准确率 0%→98.52%→100%、完整系统 99.93%，TDR 100%→0.07%（页17）；2 名资质专家分层抽样标注、Kappa=0.82（页16）；OntoKG 后置对齐仅 1 次调用且全合法短路（页9）；变异测试 8 母本+3 纯净、注入 36 处缺陷（页18）；文档隔离使 CDC 18.3%→0%、IA 81.7%→100%、延迟 12s→10s（页18） |
| 2 | 王鑫林（RAG 综述） | **B+** | 低 | 高 | 中(卷期已印) | 分块族谱 7 法与「无需分块 / 动态分块」二分（页4）；VGC 用视觉特征+三层标题+**表格行独立分块**+CONTINGUES 标记、每批 4 页（页4）；表1 把「实体消歧、多跳推理、专业领域问答」判给图谱类（页8）；表2 数据集清单 + 3.2 的 EM/ACC/P/R/F1/MRR/NDCG/BLEU/METEOR 公式（页9—10） |
| 3 | 于尚仟（学术长文本MAR） | **B+** | 中 | 高 | 中[J/OL] | 「固定长度切块易破坏语义与版面关联，增加检索错配和事实性幻觉风险」（页2）；以完整段落或独立表格为最小单元（页5）；θ=0.7 路由门控、τ=0.85 审查阈值、k=10（页6—7）；F2=73.63%、MAR Overall ETS 79.75%、Hard 57.69%（页9—10）；失败归因「审查无法补足未召回的全局最优事实」（页13） |
| 4 | 朱淑媛（本体自动问答） | **B+** | 高 | 高 | 高(99—105) | 表3 解析层：疾病 40/36/26、P 72.22/R 90.0/F 80.14，平均 72.91/80.6/76.42（页7）；表4 答案层：SPARQL 生成率平均 90.07%、答案 F 75.27%（页7）；推理机开启使 F 75.27%→80.6%（页8）；**「扩展的深度在一定程度上会导致问题的意图的偏移」**（页8）；「影响识别的原因主要是领域本体知识的缺失」（页7） |
| 5 | 田炜（工业本体自动化） | **B+** | 中 | 高 | 高(58(10):1106-1112) | Re-Judge 三标准：与核心本体连贯（勿重复定义同名同义类）/ 句法有效与逻辑一致性（推理机）/ 命名清晰度，存疑转人类专家（页4）；四维分 IORAG 4.26 vs EDC 4.15、LKD-KGC 4.20、KBTE 4.18，换基座复测（页5）；类覆盖率阈值 ≥0.55（页5）；自评闭环风险：出题与评分同由大模型（页5） |
| 6 | 张浩然（PRG-RAG） | **B** | 中 | 中高 | 中(53(8)未印页码) | 表5 主实验 EM：Adaptive-RAG 35.2/67.4/34.7/35.0 vs PRG-RAG 39.0/71.3/41.4/38.8（页9）；三张消融表逐模块数值（页11）；τ 从 0.4 扫到 0.8，τ=0.8 重规划频率峰值 1.6 并陷入「规划—重新规划」死循环（页9）；「双重检索往往会造成响应时间延长」（页11）；4×V100/128GB + SFT+PPO + Qwen3-14B 微调（页8—9） |
| 7 | 陈旭海（AgenticRAG 情报） | **B** | 低 | 高 | 中[J/OL] | 双轨 RACE 0.5247±0.0470 / FACT 0.6821±0.0905，Friedman p<0.001、Wilcoxon+Bonferroni、Cohen's dz≥0.37；Baseline RAG 与 WebSearch 在 RACE 上 p=0.626 无显著差异（页8）；消融 A1 子问题分解 −0.0422、A3 多轮检索 −0.0315、A4 上下文压缩 −0.0131（最小）（页9—10）；人工一致性报精确/相邻一致率、Pearson、Spearman、线性与二次加权 κ（页7）；父子文档 200~400 / 800~1200 词元（页5） |
| 8 | 任飞亮（本体构建综述） | **B** | 中 | 中高 | 高 | 手工法「成本高、效率低下、主观性强、移植不便」（页1）；概念抽取准确率约 70.8%、关系抽取 F1 约 50%，且「当数据规模增加时，系统的性能将迅速下降」（页12—13）；Text2Onto 用上下文相似度判 Equivalence（页13）；「基于应用的评价：比较使用/不使用本体的性能变化」（页12）与 M0–M5 同构 |
| 9 | 刘耀（本体文本分割） | **B** | 中 | 中高 | 高(45(1)) | 准确率 0.85、召回 0.90、F 0.88；基线 0.54/0.47/0.71 **取自文献[28-30]、非同环境复现**（页5 表1 注）；权重 0.52/0.15/0.13/0.20、Q=1.5、P=0.024、Y 有标题 0.549 / 无标题 0.054（页4—5）；「分割颗粒度不需要细分到句子级别」（页3）；「长度过短的段落通常缺失属性和属性词」（页5）；Pk 与 WindowDiff 已给公式（页5） |
| 10 | 鲍婷婷（教育领域本体） | **B** | 中高 | 高 | 高(39—45) | 非层次关系人工标注：先对 2 名研究者做编码训练与一致性检验，**Kappa=0.905（p<0.001，N=441）**，得 202 个非分类关系概念对（页3）；细化度 1868 概念对→阈值过滤→1121 条上下位关系（页3）；1001 概念 / K=9 聚类 / Neo4j 1001 节点 1395 连边（页2—3）；关系口径 1323 与 1395 并存（页3—4，须注明含双向连边） |
| 11 | 董梦如（本体模型集成） | **B** | 低 | 高 | 高(31(10)) | 同名 REQ-2 歧义的正解：各建实例 + 注释属性 Name/Identifier + 对象属性 `equal_to` 回指规范条目（页12—14）；OntoQA 六式与表4 数值 RR 0.57、AR 1.334、IRS 1.320、CR 0.230、P 9.205、Coh 1（页15—16）；效率实验 4 人×A/B/C/D 组×每组 3 次、计时扣除工具加载（页16—17，数值只在柱状图） |
| 12 | 王思丽（语料与分词） | **B** | 中 | 中高 | 中(刊名已定页码未印) | 七工具分词实测：MSR 集 F1 最高 NLPIR 0.890、LTP 0.883、THULAC 0.878、HanLP 0.846；PKU 集 LTP 0.953、THULAC 0.944、NLPIR 0.942、HanLP 0.849；OOVR（新词召回）HanLP 0.615 居前（页8）；耗时 Jieba 0.864s…LTP 351.28s，「相同语料工具方法至少重复 3 次，取最小耗时」（页8）；词典字段 Y/D/S/F/C/Z 与 0.95 匹配阈值、未匹配判新词（页6）；语料 1,953 篇网络 + 23,403 篇文献、词典 35,197 词（页10） |
| 13 | 赵呈领（初中物理本体库） | **B** | 高 | 中高 | 高(2014年第8期:64—70) | 人工标注协议：三位教师多数表决，全不一致则面对面讨论至一致，另邀学科专家检测（页7）；关系三分类且**「基础关系」与「前驱后继关系」分档**，正是 PrerequisiteOf strong/weak 的同类分层（页4—5）；属性字段含关键字、难易程度、重要程度、知识点类型（页4—5）；表3 术语汇总 27 类 1,819（162）个（页4）；「关系标注尚无成熟方法、多靠人工」（页5） |
| 14 | 吴璇（RAG 技术综述） | **B-** | 低 | 中高 | 高(61(20):19起) | 分块四类：固定大小（含重叠字符）/递归/文档特定/语义分块，加前沿三种 proposition 粒度、LumberChunker、Meta-Chunking（页5）；「还没有一个能适用于任何场景的完美的分块方法」（页5）；表1 十四条优化策略各给「适用/不适用」判据（页8）；第 4 章三质量得分 + 四基本能力 + 框架清单含中文 CRUD-RAG（页11—12）；「现有研究大多将检索和生成阶段分离评估」（页12） |
| 15 | 刘欣羽（GraphRAG 水利） | **B-** | 中 | 中高 | 中[J/OL] | 表格处理：红色矩形框人工标注表头→喂大模型做模式训练，按「简单型/复杂型」二元分类分别生成键值对文本或逐层展开，生成后人工逐一对标（页4—5）；三条硬指令「0 值也要明确写出」「请逐字照抄数值」「负值请写负号」（页4—5）；图谱自检：完整性 <0.3 触发 max_gleanings；name 与 description 向量余弦 <0.6 判冲突实体（页6）；规模 24 份资料、855,752 字符、6,163 节点、12,715 关系，平均响应时间 −48.3%（58s→30s）（页7—9）；「通用大模型评估指标难以衡量专业数据的准确性」（页6） |
| 16 | 张善庄（领域顶层本体） | **B-** | 中 | 中 | 高(43(7):112—121) | 关系四字段（来源/关系名/定义域/值域）与「两两结合设计关系 + 考虑可逆性定义反义关系」（页7）；术语→父类的 0-LLM 路径：BERT-wwm 向量化 + Kmeans + 轮廓系数定最优类别数（页5）；C_TOM=(C,R,P,A) 四元组（页3）；概念以学名为标识符并「对具有别名的概念增加别名概念和英文概念」（页7）；全程无任何准确率/召回数字（页9） |
| 17 | 杨宁（野生菌 KG+RAG） | **C+** | 低 | 中 | 中[J/OL] | 表4 七行全量：BiLSTM+CRF 81.68/84.63/83.13 → CBG-TG 91.59/86.37/88.90（页7）；逐模块可读 GlobalPointer 换来 P +5.70 / R −4.07，加 Self-Attention 反而 F1 −1.58（页7）；表3 参数全披露（768/300 维、lr 3e-4、adamw、batch 32、epoch 20、dropout 0.5、最大长度 150）（页7）；关系抽取选规则模板的成本论证（页7）；图谱未命中时明确标注「该内容为模型自主生成，未参考知识图谱」，核实后回填（页9）；问答层零指标 |
| 18 | 宋辉（档案编研图谱） | **D** | 低 | 低 | 高(2025(6):86—89) | 四层框架数据/概念/抽取/图谱（页2）；OCR 识别+格式转换+内容拆分+校对成标准化 TXT（页2）；五核心类、事件十类、组织机构按 GB/T 20091—2021 划分（页2—3）；选本地部署 Qwen2.5-14B-Chat（页3）；**无定量实验**：语料规模、三元组数、基线、指标、标注一致性一律未给（页4） |

### 复核与拒用（本节质量声明）

- **协议**：先把全文与主张串同时做 NFKC 归一化并去空白/逗号（CAJ 转的 PDF 大量使用全角数字与竖排页码，不归一化会假阴性），再逐条 grep 原文。
- **计数**：数字与著录主张 **909 条 → 883 条命中（97.1%）**；另抽 **175 条原文短句/术语串**，**163 条命中（93.1%）**；12 条未命中均为中文转述与原词序不一致（探针串问题），不构成事实错误。
- **已拒用（原文不存在，判为伪造，绝不进本节与论文）共 24 条**：OntRAG 逐方法抽取质量表的 16,752 / 85.6% / 2,043 / 348 / 22,553 / 6,505 / 4,960；张善庄「表5 实例数与概念数」的全部 10 个计数；赵呈领「表1/表2 概念与关系数」的 1,351、1,041、714、741、1,042；王鑫林「表2」的 610、446 行。另有 2 条未取证（OntRAG 本体规模中的「12 个数据属性」「100 个命名个体」）——本节未使用，也不得引用。
- **归因与处置**：这些伪造条目全部来自中途被中断或网关 503 的两路子代理输出（它们报出的表号在原文里根本不存在）。处置是整份弃用，改由完成态子代理 + 本人自读重做；弃用稿留在 `/tmp/netqa_refs/`，不进毕设材料。
- **未取证项（写论文时不得当作证据）**：于尚仟的复杂度公式 O(n²)→O(αn·m²)（公式为图片，文本层无）；张浩然的正文页码 286—297 未在文本层印出；宋辉表4 的对象属性清单表体未文本化；董梦如效率实验的具体秒数只在柱状图内；任飞亮「608 概念基准中抽到 150 个」的口径存疑（原文有 608 与 150 两个数，绑定关系未能确证），本节只保留「概念抽取准确率约 70.8% / 关系 F1 约 50%」。
- **判断归属**：A/B/C/D 与三轴打点全部是本人判断，不是作者主张；B 与 B+、B- 之差只表示可借的直接程度，不代表论文质量高低。

## 5. 外文六篇精读要点（全文级）

六篇最相关外文（Liang 2018、HippoRAG、SlideVQA、Docling×2、LightRAG、RAPTOR）已按 A–H 模板全文精读并逐条 grep 复核，档案见 [`外文精读档案与引用定稿.md`](外文精读档案与引用定稿.md)：六篇合计 **101 页 / 379,730 字符**；HippoRAG 105/105、SlideVQA 132/132、Docling 61/61、RAPTOR 139/139、LightRAG 78/78、Liang 46/52（6 条图内刻度判为不可引用并剔除）。

| 文献 | 为什么值得读 | 可借（直接落到论文） | 不可借 / 边界 | 挂哪节 |
|---|---|---|---|---|
| Liang 2018 | 把「概念先修」形式化为**严格偏序**，与本课题 Kahn 消环 + 传递约简数学同构 | Def 1 传递性与反对称（页2）；DAG 表示（页5）；Def 6 传递约简唯一且是子图，引 Aho 1972（页11）；Theorem 2 查询数上下界（页11） | 全文无 Kahn/拓扑排序（实测 0）；oracle 是二值 ±1，无 strong/weak；无别名/等价类合并；指标 AUC 与 recall/token 不可比 | 05 图护栏、01 评测方案 |
| HippoRAG | 图检索里最接近「先修回溯」的外文锚，且给了 0-LLM 权重 | node specificity（按 passage 数取倒数，页5）；同义边 τ=0.8（页6）；节点→passage 两级聚合（页5）；AR@k 与成本表（页8、页28） | PPR **不设最大跳数**，0.5 是重启概率（页6），不能替代深度上限；OpenIE 无 schema 开放图与 5 类实体/5 类关系方向相反；AR@k 需段落级金标，408 题没有 | 01/05 检索对照、评测设计 |
| SlideVQA | 幻灯片作为问答证据的最直接英文同类；给了 reading order 与联合指标 | 9 类版面标签（页3）；reading order 定义（页3）；`(task: question: page: context:)` 与 `[R]` 区域标签（页5）；JEM/JF1（页6）；deck 不跨划分（页4） | 英文数据集（筛选项明写 English，页3）；整页图像 + 8×V100 + 云 OCR；每图 1,488.88 OCR token，是 128 窗口的 11.6 倍；版面检测 AP 偏弱（Caption 24.9、Obj-text 33.4） | 创新点 2、01 评测 |
| Docling 两篇 | 回答「为什么不直接用现成工具」，且结论对我们有利 | TR：72 dpi 版面、TableFormer 2–6 秒/表、EasyOCR 216 dpi、CPU 每页 30 秒以上（页3–5）；自陈图内文字丢弃、跨栏拆断、表头逐列重复（页7–9）。Toolkit：PPTX 支持只能引这条；非 PDF 走 simple pipeline，底层 python-pptx（页2） | TR v1.0 只覆盖 PDF（PPTX 0 次），不能引它证明支持 PPTX；不暴露可回映原文的字符偏移，与 `content == unit.text[start:end]` 不兼容；自身不做 chunking | 07「为什么自研」、延迟/内存测量 |
| LightRAG | OntRAG 是在它上面改的；字段设计与增量并图可直接借 | 节点/边字段（Entity/Type/Description/**Original Chunks ID**；Source/Target/**Keywords**/Description/Original Chunks ID，页3）；关系挂全局主题键（页3）；一跳邻域扩展（页5）；增量并图（页4）；成本 610 次调用 vs <100 token、1 次调用（页9） | chunk size=1200（页6），是 128 的 9 倍多，成本要重算；消融中去掉原文只用摘要反而不掉分（页8），与「span 可回溯」主张相反，必须讲清差异；全流程依赖 GPT-4o-mini 裁判 | 创新点 1 对照表、评测章 |
| RAPTOR | 切片与预算截断的最贴外文句；评测控制变量可直接照抄 | 整句溢出规则（页3）；collapsed tree 预算停止（页5、算法2 页19）；同一阅读器 ± 结构（页6）；压缩比与 4% 摘要幻觉（页17）；附录 H 逐条披露脚本改动（页20–21） | 叶块 100 / 窗口 7 按英文 token 计，中文 128 窗口下「6.7 子 ≈131 token」已越界；父节点是 gpt-3.5-turbo 摘要，破坏可回溯；层级消融方向不一致；无 Recall@k/nDCG | 07 切片、01 评测 |

**这轮精读必须写进论文的四条结论**：

1. **图护栏有学理出处**：PrerequisiteOf 应当是严格偏序（Liang 页2 Def 1），DAG 表示（页5）与传递约简唯一性（页11 + Aho 1972）可直接引；但 **Kahn 算法本身不在该文里**，实现出处另找，strong/weak 双层关系与别名归一必须自证。
2. **先修回溯的深度上限不能拿 PPR 顶替**：HippoRAG 不设最大跳数、0.5 是重启概率而非层数（页5–6），且其 PPR 类错误占 24%（页26）；深度上限的理由仍落在朱淑媛 2019 页8 的「意图偏移」上。PPR 只作为 M4 的对照臂。
3. **创新点 2 从「无同类」变成「有同类、差异清楚」**：RAPTOR 的整句不切 + 预算停止、SlideVQA 的 reading order 与 9 类版面标签、Docling 的版面/表格通路、LAD-RAG 的符号文档图，构成可对话的文献群；而「自研 vs Docling」的答案是干净的——**两者底层同为 python-pptx**，我们多做了递归 group 变换、绝对 bbox 行聚类、OCR 与 span 回映，Docling 的非 PDF 通路（simple pipeline）不做这些。
4. **评测章拿到三个可照抄的协议**：RAPTOR 的「同一阅读器 ± 结构」（页6）、SlideVQA 的 JEM/JF1 + oracle 设定 + deck 不跨划分（页4、6）、HippoRAG 的成本表（在线分钟数/API 成本，页28）。加上 Liang 的 300 次随机初始化报均值与 95% 置信区间（页6），M0–M5 的报法已不缺模板。

### 5.1 本轮补读的五篇（2 篇全文 + 3 篇仅摘要）

| 文献 | 获取情况 | 读法 | 结论 |
|---|---|---|---|
| Stavrinides & Zuev 2023《Course-Prerequisite Networks…》 | arXiv:2210.01269v3 已下载（25 页 / 113,643 字符）；正式版 Applied Network Science 2023, 8(1):19，DOI 10.1007/s41109-023-00543-w | **全文精读**，带页锚 | **必引**。CPN 必为 DAG（课程时间序），拓扑排序不唯一；**拓扑分层**按「移除零入度层」把课程分成拓扑等价层（Caltech 7 层），能发现未写进目录的隐藏先修；入度=专业化、出度=基础性、PageRank 偏基础课、中介=桥梁课。可用于把本课题的「章节层 / 强先修 / 弱先修」写成有定义的层次，而不是一条随手拓扑序 |
| Zuev & Stavrinides 2025《Breadth, Depth, and Flux…》 | arXiv:2506.23510v1 已下载（11 页 / 46,576 字符）；正式版 Network Science 2025, 13: e17，DOI 10.1017/nws.2025.10013 | **全文精读**，带页锚 | **可引**。提出三个对传递约简不变的全局指标：广度 B=n/T、深度 D=汇点平均层号、流量 Φ=逐层（出边−入边）/层大小；CIT 为 B=110.14 / D=2.37 / Φ=−0.35。可直接算本课题 208 概念 / 458 候选边的层数、宽度与知识流，作为本体图的宏观结构指标 |
| Mazumder, Paik & Basu 2023《A Graph Neural Network Model for Concept Prerequisite Relation Extraction》 | ACM CIKM 2023, pp.1787-1796，DOI 10.1145/3583780.3614761；ACM 页面 403（Cloudflare 人机验证），**未取得 PDF**；摘要经 Semantic Scholar API 取到 | 摘要级 | **可引（仅摘要级）**。异构图上做 node attention 抽先修概念，作者称「almost always」大幅超基线；没有全文就无法核具体数据集、指标与数值，正文只能引方法与结论，不能引数字 |
| Cao 2023《Scaffolding CS1 Courses with a LLM-Powered ITS》 | ACM IUI Companion 2023, pp.229-232，DOI 10.1145/3581754.3584111；ACM 页面 403，**未取得 PDF**；摘要经 Semantic Scholar API 取到 | 摘要级 | **可引（仅摘要级，已从「必引候选」降级）**。4 页 companion，包含形成性研究、原型用户研究、模拟研究三个阶段，结论是「GPT-3 增强的游戏化支架有潜力降低焦虑、提升归属感」，属初步发现；没有可核的完整实验数值，不足以支撑「教学有效性」的强主张 |
| Qin, French & Liu 2026《LMS-Retrieval》 | ICDAR 2026, LNCS 16974, pp.123-139，DOI 10.1007/978-3-032-36039-7_8；Springer 标记 **closed**，只取到摘要 | 摘要级 | **可引（仅摘要级）**。ColBERT 骨干 + 细粒度空间特征融合 + 可选结构路径编码；MMDocIR 上 Laws Recall@1=56.8、News=48.4，优于 ColBERT/ColPali。文本-only + 128 token 窗口的路线与它不同，只能作「版面/结构感知」同类对照，不能引其全文细节 |

> 获取边界说明：三篇「仅摘要级」不是没读，而是**正版全文取不到**——ACM 两篇被 Cloudflare 403 拦截，Springer 一篇 closed。正文若要用它们的数字，需先用学校账号下载 PDF 放进本目录；在此之前只引方法与作者结论。

## 6. 外文参考文献定稿（GB/T 7714）

### 6.1 核心 12 条（可直接粘贴；5 条带 DOI）

1. LEWIS P, PEREZ E, PIKTUS A, et al. Retrieval-augmented generation for knowledge-intensive NLP tasks[EB/OL]. (2020-05-22)[2026-10-27]. https://arxiv.org/abs/2005.11401. —— arXiv 核验，页1 标 "Accepted at NeurIPS 2020"（正式出处如要写 [C]//NeurIPS 2020 需另核 proceedings）。
2. EDGE D, TRINH H, CHENG N, et al. From local to global: A graph RAG approach to query-focused summarization[EB/OL]. (2024-04-24)[2026-10-27]. https://arxiv.org/abs/2404.16130. —— arXiv 核验；无 DOI、无见刊信息。
3. GUO Z, XIA L, YU Y, et al. LightRAG: Simple and fast retrieval-augmented generation[EB/OL]. (2024-10-08, v3 2025-04-28)[2026-10-27]. https://arxiv.org/abs/2410.05779.
4. GUTIÉRREZ B J, SHU Y, GU Y, et al. HippoRAG: Neurobiologically inspired long-term memory for large language models[C]//Advances in Neural Information Processing Systems (NeurIPS 2024): 59532-59569. DOI 10.52202/079017-1902. —— **DOI 直连核验**（含页码）。
5. SARTHI P, ABDULLAH S, TULI A, et al. RAPTOR: Recursive abstractive processing for tree-organized retrieval[EB/OL]. (2024-01-31)[2026-10-27]. https://arxiv.org/abs/2401.18059. —— arXiv 核验；页眉印 "Published as a conference paper at ICLR 2024"，若写 [C]//ICLR 需另核。
6. TANAKA R, NISHIDA K, NISHIDA K, et al. SlideVQA: A dataset for document visual question answering on multiple images[C]//Proceedings of the AAAI Conference on Artificial Intelligence, 2023, 37(11): 13636-13645. DOI 10.1609/aaai.v37i11.26598. —— **DOI 直连核验**。
7. AUER C, LYSAK M, NASSAR A, et al. Docling technical report[EB/OL]. (2024-08-19, v5 2024-12-09)[2026-10-27]. https://arxiv.org/abs/2408.09869.
8. LIVATHINOS N, AUER C, NASSAR A, et al. Docling: An efficient open-source toolkit for AI-driven document conversion[EB/OL]. (2025-01-27)[2026-10-27]. https://arxiv.org/abs/2501.17887. —— 页1 印 "Accepted to AAAI 25 Workshop"；**"支持 docx/pptx" 的表述以这一条为准**。
9. LIANG C, YE J, ZHAO H, et al. Active learning of strict partial orders: A case study on concept prerequisite relations[EB/OL]. (2018-01-19)[2026-10-27]. https://arxiv.org/abs/1801.06481.
10. WOOD D, BRUNER J S, ROSS G. The role of tutoring in problem solving[J]. Journal of Child Psychology and Psychiatry, 1976, 17(2): 89-100. DOI 10.1111/j.1469-7610.1976.tb00381.x. —— **DOI 直连核验**（"脚手架"原始出处）。
11. SWELLER J. Cognitive load during problem solving: Effects on learning[J]. Cognitive Science, 1988, 12(2): 257-285. DOI 10.1207/s15516709cog1202_4. —— **DOI 直连核验**。
12. VANLEHN K. The relative effectiveness of human tutoring, intelligent tutoring systems, and other tutoring systems[J]. Educational Psychologist, 2011, 46(4): 197-221. DOI 10.1080/00461520.2011.611369. —— **DOI 直连核验**。

> 第 10–12 条是教学理论原始文献，本目录**没有 PDF**（Wiley / Taylor 付费墙），著录已 Crossref 直连核验。`01/05/03` 里约 13 处「支架 / 最近发展区 / 认知负荷」全部挂这三条；Vygotsky 1978 的 ZPD 原始出处未核到权威记录，正文暂不出现该引注。

### 6.2 补充 16 条（本次逐篇评估后新增）

13. PAL S, ARORA V, GOYAL P. Finding prerequisite relations between concepts using textbook[EB/OL]. (2020)[2026-10-27]. https://arxiv.org/abs/2011.10337. —— 必引；教材→先修，最贴「课件→先修」。
14. AROYEHUN S T, ANGEL J, GELBUKH A. NLP-CIC @ PRELEARN: Mastering prerequisites relations, from handcrafted features to embeddings[C]//Proceedings of EVALITA 2020. 2020. arXiv:2011.03760. —— 必引；先修对可评测（F1 0.887 / 0.690）。
15. CHENG X, WANG J, HE C, et al. ProPRL: Property-aware prerequisite relation learning in educational knowledge graphs[EB/OL]. (2026)[2026-10-27]. https://arxiv.org/abs/2608.03006. —— 必引；反称正则对应 Liang 的反对称公理。
16. QU R, TU R, BAO F. Is semantic chunking worth the computational cost?[EB/OL]. (2024)[2026-10-27]. https://arxiv.org/abs/2410.13070. —— 必引；语义分块不划算的负结果。
17. KREILEDER V J J, REISINGER J, FISCHER A. Evaluating chunking strategies for retrieval-augmented generation on academic texts[EB/OL]. (2026)[2026-10-27]. https://arxiv.org/abs/2607.01852. —— 必引；AQS 与分块对照范式。
18. SOURATI Z, WANG Z, LIU M M, et al. LAD-RAG: Layout-aware dynamic RAG for visually-rich document understanding[EB/OL]. (2025)[2026-10-27]. https://arxiv.org/abs/2510.07233. —— 必引；版面感知动态检索。
19. GAO Y, XIONG Y, GAO X, et al. Retrieval-augmented generation for large language models: A survey[EB/OL]. (2023)[2026-10-27]. https://arxiv.org/abs/2312.10997. —— 必引；Naive/Advanced/Modular 三范式。
20. ROY S, MADHYASTHA M, LAWRENCE S, et al. Inferring concept prerequisite relations from online educational resources[EB/OL]. (2018)[2026-10-27]. https://arxiv.org/abs/1811.12640. —— 可引；先修定义句。
21. LI I, FABBRI A R, TUNG R R, et al. What should I learn first: Introducing LectureBank for NLP education and prerequisite chain learning[EB/OL]. (2018)[2026-10-27]. https://arxiv.org/abs/1811.12181. —— 可引；先修链数据集与「该先学什么」任务。
22. LI I, YAN V, LI T, et al. Unsupervised cross-domain prerequisite chain learning using variational graph autoencoders[C]//Proceedings of ACL-IJCNLP 2021: 1005-1011. DOI 10.18653/v1/2021.acl-short.127. —— 可引；跨域先修链。
23. QU X, SHANG X, ZHANG Y. Concept prerequisite relation prediction by using permutation-equivariant directed graph neural networks[EB/OL]. (2023)[2026-10-27]. https://arxiv.org/abs/2312.09802. —— 可引；监督式对照。
24. JEONG S, BAEK J, CHO S, et al. Adaptive-RAG: Learning to adapt retrieval-augmented large language models through question complexity[EB/OL]. (2024)[2026-10-27]. https://arxiv.org/abs/2403.14403. —— 可引；按复杂度分道。
25. ASAI A, WU Z, WANG Y, et al. Self-RAG: Learning to retrieve, generate, and critique through self-reflection[EB/OL]. (2023)[2026-10-27]. https://arxiv.org/abs/2310.11511. —— 可引；反思闭环的训练代价。
26. KAUR P, POLYZOU A, KARYPIS G. Causal inference in higher education: Building better curriculums[C]//Proceedings of LAK 2019. arXiv:1906.04698. —— 备选；课程级因果依赖，只作弱先修讨论。
27. STAVRINIDES P, ZUEV K M. Course-prerequisite networks for analyzing and understanding academic curricula[J]. Applied Network Science, 2023, 8(1): 19. DOI 10.1007/s41109-023-00543-w. —— **DOI 直连核验**；PDF 为 arXiv:2210.01269v3；拓扑分层与隐藏先修。
28. ZUEV K M, STAVRINIDES P. Breadth, depth, and flux of course-prerequisite networks[J]. Network Science, 2025, 13: e17. DOI 10.1017/nws.2025.10013. —— **DOI 直连核验**；PDF 为 arXiv:2506.23510v1；图级广度/深度/流量指标。

### 6.3 留档不引（2 条）

29. PIECH C, SPENCER J, HUANG J, et al. Deep knowledge tracing[EB/OL]. (2015)[2026-10-27]. https://arxiv.org/abs/1506.05908. —— 不采纳：需学习行为序列，本课题不做学习者建模。
30. XU M, WANG Z, CAI H, et al. A multi-granularity retrieval framework for visually-rich documents[EB/OL]. (2025)[2026-10-27]. https://arxiv.org/abs/2505.01457. —— 不采纳：3 页挑战赛系统描述，多模态路线超出范围。

## 7. 已核著录但未取得全文的重点候选（11 条）

> 这些条目来自 2026-10-26 的 Crossref / arXiv 两轮补查，著录已核验但**未取得全文**；其中 CIKM / LMS-Retrieval / Scaffolding CS1 已取到摘要并在 5.1 判级，其余只到著录级。不要把它们与上面的 51 篇混为一谈；引用具体方法或数字前必须先下载精读。原两轮工作稿已删除，完整台账见 [`补充文献候选清单.md`](补充文献候选清单.md)。

| 候选 | 出处 / 标识 | 结论 | 用途 |
|---|---|---|---|
| R-VGAE: Relational-variational Graph Autoencoder | COLING 2020；DOI 10.18653/v1/2020.coling-main.99 | 可引 | 无监督先修链，有正式 DOI；与 Li VGAE 2021 同族 |
| A Graph Neural Network Model for Concept Prerequisite Relation Extraction | CIKM 2023: 1787-1796；DOI 10.1145/3583780.3614761 | 可引（仅摘要级；ACM 403） | 异构图 + node attention 抽先修概念；只可引方法与「超基线」结论，具体数字未核 |
| Learning Concept Prerequisite Relations from Educational Data via Multi-Head Attention | WSDM 2022: 1377-1385；DOI 10.1145/3488560.3498434 | 可引 | 用成绩/选课数据反推先修；弱先修信号的外文依据 |
| ConLearn: Contextual-knowledge-aware Concept Prerequisite Relation Learning | SIAM SDM 2022: 118-126；DOI 10.1137/1.9781611977172.14 | 备选 | 上下文知识感知；对照「定义句/协议栈页」这类语境证据 |
| LMS-Retrieval: Layout-Aware, Modality-Aware, Structure-Aware Document Retrieval | LNCS 2026: 123-139；DOI 10.1007/978-3-032-36039-7_8 | 可引（仅摘要级；Springer closed） | 版面/模态/结构三感知；ColBERT + 空间特征 + 结构路径；MMDocIR Recall@1 56.8（Laws）/48.4（News）；文本-only 路线不同 |
| Optimizing Context Retrieval via Heading-Aware Chunking and Hierarchical… | IEEE ISCI 2025: 456-461；DOI 10.1109/isci65687.2025.1116762 | 可引 | 标题层级感知切块 + 层级检索，对应 `section_path` / `table_header` 前置 |
| VDocRAG: Retrieval-Augmented Generation over Visually-Rich Documents | CVPR 2025；arXiv:2504.09795 | 可引 | 视觉富文档图文融合 RAG；多模态路线，与本课题文本-only 有差异 |
| TableRAG: Million-Token Table Understanding with Language Models | NeurIPS 2024；arXiv:2410.04739 | 可引 | 表格一等公民；大 token 路线 vs 本课题 128 窗口小表分块 |
| Benchmarking Large Language Models in Retrieval-Augmented Generation | AAAI 2024；arXiv:2309.01431 | 可引 | RAG 基准与指标设计标准参照；Net-Eval 构造章 |
| Scaffolding CS1 Courses with a Large Language Model-Powered Intelligent Tutoring System | ACM L@S 2023: 229-232；DOI 10.1145/3581754.3584111 | 可引（仅摘要级；4 页 companion） | CS1 + LLM + 脚手架；三阶段研究、初步发现；不足以支撑强教学有效性主张 |
| Retrieval-augmented generation for medical question answering: a multi-metric evaluation | PeerJ Computer Science 2026: e4053；DOI 10.7717/peerj-cs.4053 | 可引 | 多指标 RAG 评测的正规期刊实证；与陈旭海、王鑫林并列 |

## 8. 同领域中文先例（必须改写新颖性）

> 这一节推翻了旧结论「计算机网络课程本体问答无先例」。旧 README 曾把新颖性押在「没人做过」上，现已改为差异型论证：**同课先例做的是「课程知识体系可视化与教学流程改造」；本课题做的是「面向 408 考题与薄弱学生的先修支架与对比消歧，并把关系带证据切片、可评测、可消融」。**

| 候选 | 出处 / 标识 | 状态 | 用途 |
|---|---|---|---|
| 知识图谱驱动的《计算机网络》课程教学改革研究（耿海军等） | 创新教育研究 2025, 13(10):311-320；DOI 10.12677/ces.2025.1310794 | **全文已取得并入 1 组（2026-10-29）**；DOI 解析至汉斯官网有效；作者顺序以 PDF 首页为准：耿海军、郭之萱、程晨、曹学飞（初稿 [1] 写成「曹学飞, 等」次序错，须改） | **条件必引**：同课程、同对象；半自动抽取 + BERT-BiLSTM-CRF + 对照实验与统计检验（均分 78.6 vs 70.3、优秀率 30% vs 12%、问卷 α=0.89），证明现实需求比野生菌论文强；能否引用最终看学院对汉斯 OA 刊物的认定 |
| Design, Development and Practical Research of an Intelligent Question Generation System for Interdisciplinary Learning（潘炯） | **2026-10-31 核到**：《教育创新与实践》2026, Vol.02 No.01, 起始页 4；ISSN 3079-3599/3080-0803；西北师范大学；DOI 不存在 | **不采纳（原"暂缓"已解）**：刊物为 2026 年新办边缘 OA 刊，份量低于汉斯；且与本文重合度全库最高（同课 + successor + RAG + Least-to-Most 出题）。**改走答辩问答稿**：知道这篇、差异是关系仅 contains+successor、不面向检索期认知编排、无先修边检出率评测 | 与本项目重合度最高的一篇，答辩一定被问——问答稿必须准备 |
| 基于知识图谱的计算机网络课程问答系统设计与实现（蒲伟，硕士学位论文） | 宁夏大学专业硕士，完成 2021-04；DOI 10.27257/d.cnki.gnxhc.2021.001477 | **全文已取得并入 3 组（2026-10-29）**；封面著录：蒲伟，导师王恒/田程，计算机技术，信息工程学院；DOI 已解析至中国 DOI 中心；CNKI 收录年（2021 vs 2022）待下载页确认 | 「别人做过」的最直接证据且可全文核验；与本文差异：监督式抽取、无先修关系、模板问答、无系统层评测 |
| 基于知识图谱的计算机网络课程教学改革与探索（李钰卓） | 中国电子商情 2026(17): 22-24；DOI 10.3969/j.issn.1006-6675.2026.17.08 | **全文已取得并入 1 组（2026-10-29）**；DOI 解析至万方，ISSN 1006-6675 已对应该刊 | 同课教学改革先例：学习通模板导入 + 人工前驱后继 + 过程性评价；零定量实验，只作述评佐证 |
| 知识图谱在计算机网络课程教学中的应用设想 | 文章编号 1009-3044(2025)05-0132-03 | 待核（`1009-3044` 对应刊名未确认） | 低优先；内容偏教学设想、无实验，只作应用需求辅助引证 |

## 9. 覆盖矩阵（v3）

| 课题环节 | 全文级 / 抽读级支撑 | 剩余缺口 |
|---|---|---|
| 本体与关系构建 | 中文：任飞亮、田炜、张善庄、鲍婷婷、赵呈领、王思丽、宋辉、耿海军、李钰卓、OntRAG；外文：Liang、Roy、LectureBank、Li VGAE、Pal、Qu GNN、Aroyehun、ProPRL、Stavrinides-Zuev 2023/2025 | 教学拓扑关系（PrerequisiteOf/ContrastsWith）的**同形制**文献仍缺，但先修关系识别已有 3 篇中文硕士论文（钱文琛/田沐阳/蒋润宇，均监督/半监督）构成方法学谱系；拓扑分层与 B/D/Φ 指标可直接用于本课题图结构体检 |
| 别名归一与实体同一性 | OntRAG、董梦如、任飞亮、王思丽、刘欣羽；LightRAG 的字段模板 | 无中文课件术语上的实证，阈值需自扫 |
| 切片 / 版面 / OCR | 王鑫林（VGC）、于尚仟、吴璇、刘耀、宋辉；RAPTOR、SlideVQA、Docling×2、LAD-RAG、Qu 2024、Kreileder 2026；LMS-Retrieval（摘要级） | 仍无「PPTX 递归 group 变换 + 绝对 bbox 行聚类 + span 不变式」的同类；这是自证边界，不是「没人做过」 |
| 检索与消歧 | OntRAG、张浩然、陈旭海、朱淑媛、王鑫林、吴璇、杨宁；HippoRAG、LightRAG、AdaptiveRAG | 无中文课程语料上的 hybrid/zhparser 实证（本项目须自测） |
| 评测与消融 | 陈旭海、于尚仟、王鑫林、吴璇、OntRAG、朱淑媛、张浩然、刘耀、刘欣羽、王思丽、董梦如；Aroyehun、Kreileder、Gao | 仍缺「课程/考试类 RAG 题集」直接同类；Net-Eval 必须自建，但协议已有模板 |
| 领域问答落地 | 朱淑媛、刘欣羽、杨宁、宋辉、蒲伟、OntRAG、陈旭海；SlideVQA、Scaffolding CS1（摘要级） | 同课先例已 3 条且全文在库（耿海军/蒲伟/李钰卓，见第 8 节）；蒲伟是最同构的一条 |
| 教学理论（支架 / 认知负荷 / 辅导有效性） | Wood-Bruner-Ross 1976、Sweller 1988、VanLehn 2011（DOI 已核，无 PDF） | Vygotsky 1978 的 ZPD 原始出处未核到权威记录；正文暂不引 |
| 先修关系的学理定义 | Liang 2018、Roy 2018、Pal 2020、Qu GNN 2023、ProPRL 2026、Aroyehun 2020、Stavrinides-Zuev 2023（拓扑分层）；中文：钱文琛 2024、田沐阳 2024、蒋润宇 2021 | strong/weak 分层、别名归一、Kahn 实现出处仍须自证 / 另找 |

## 10. 待办

1. 起止页码待回 CNKI 核 4 篇：`任飞亮`（计算机学报 42(3) 未印区间）、`董梦如`（竖排 3643/3660）、`王鑫林`（竖排 101—117）、`张浩然`（正文页码未在文本层印出）。`刘耀` 已由任务书补为 130-132,156。
2. 5 篇 `[J/OL]` 网络首发（OntRAG、于尚仟、陈旭海、刘欣羽、杨宁）临稿前逐条复查是否已见刊，统一按当期 CNKI 著录定格式。
3. 观点核查记录仍缺：18 篇全文已读完且数字逐条复核，但除 OntRAG、田炜外，其余 16 篇没有按 `06-FACTCHECK` 那种「逐条断言 + 核查结论」的成文记录；B+ 级四篇（王鑫林、于尚仟、朱淑媛、田炜）优先补。
4. 与任务书/开题引用清单做一次对表：任务书 6 篇 + 本目录 16 项外文必引 + 3 条教学理论，明确哪些进正式参考文献、哪些只作背景。
5. **外文进正文**（当前最大瓶颈：文献已够厚，但还没写进稿子）：按第 0 节最小集挂章——第 1 章 Lewis/Edge/Gao；第 2 章 Liang/Pal/Aroyehun/ProPRL + Wood/Sweller/VanLehn；第 3 章 Liang/ProPRL/Stavrinides-Zuev 2023；第 4 章 HippoRAG/LightRAG/RAPTOR/LAD-RAG/Docling×2/SlideVQA/Qu 2024/Kreileder；第 5 章 Aroyehun/Kreileder/Gao；讨论章可用 Zuev-Stavrinides 2025 的 B/D/Φ 做图结构体检。
6. 重点候选补读状态：**2210.01269 与 2506.23510 已下载并全文精读**；LMS-Retrieval、CIKM 2023、Scaffolding CS1 因 ACM Cloudflare 403 / Springer closed 只到摘要级——需要你用学校账号下载 PDF 放进本目录，才能引它们的全文字段与数字。
7. 同领域先例改写：`01/06` 中「没人做过」的表述全部改为差异型论证；潘炯 2026 **已核到著录但决定不引**（刊物边缘 + 重合度最高），改走答辩问答稿。**（2026-10-29 更新：同课先例已 3 条全文入库——耿海军/蒲伟/李钰卓，差异型素材已足；另查出初稿 [1] 作者顺序须改为「耿海军, 郭之萱, 程晨, 等」。）**
8. Liang 的边界写清楚：全文无 Kahn/拓扑排序（实测 0），Kahn 实现出处另找；拓扑分层可直接引 Stavrinides-Zuev 2023，strong/weak 双层关系与 376 条别名归一仍须自证。
9. 新增外文（若后续再补）直接进 `1/2/3` 三组，不再建「外文」目录；文件名继续用 `arXiv编号_作者_短题名.pdf`。
10. 新增 6 篇中文文献的著录收尾（2026-10-29）：3 篇硕士论文（钱文琛/田沐阳/蒋润宇）的 CNKI 收录年、DOI 与田沐阳学校所在地待核；蒲伟的 CNKI 收录年（2021 vs 2022）待下载页确认；耿海军刊物（汉斯 OA《创新教育研究》）能否引用待学院口径（与全局待办「问学院参考文献口径」联动）。

## 11. 本次整理的回读与边界

- **27 篇外文**全部打开核过题名/页数；其中 **9 个文件（8 项工作）** 是全文级精读（原六篇 7 文件 + 本轮 2210.01269 与 2506.23510），**18 篇**是「摘要 + 结论/限制段 + 关键数字 grep」抽读，**3 篇**（CIKM 2023、LMS-Retrieval、Scaffolding CS1）只到摘要级。
- 18 篇候选的读法：**摘要 + 结论/限制段 + 关键数字 grep**（逐篇抽读），不是六篇那种全文 A–H 精读。2210.01269 / 2506.23510 是全文精读；3 篇仅摘要的条目，引用具体数字前必须补 PDF。
- 已核到的具体数字举例：DKT AUC 0.86（BKT* 0.69 / 标准 BKT 0.67）；Aroyehun F1 0.887 / 0.690；ProPRL F1 相对提升 1.96%–6.11%；GraphRAG comprehensiveness 胜率 72%–83%（p<.001）；AdaptiveRAG 三类耗时 0.35 / 3.08 / 27.18 秒；SlideVQA 1,488.88 OCR token/图；Xu 2025 总分 65.56；Stavrinides-Zuev 2023 的 Caltech CPN 771 节点/772 边、LCC 436/747、平均入/出度 1.70、74% 课程 1–2 门先修、63% dead end、γ=2.48、ρ_in,out=−0.13；Zuev-Stavrinides 2025 的 CIT 广度 110.14 / 深度 2.37 / 流量 −0.35。
- 本次未做：没有为新增 18 篇补 A–H 档案，没有改任何 PDF 内容，没有把外文数字写进 `01/05/07` 正文；`08-ACTUAL-PROGRESS.md` 只同步路径与新增整理记录。
- 文件数验证：`find 参考论文 -name '*.pdf' | wc -l` = **51**；三组计数 **25 / 20 / 6**；`du -sh` 实测约 **119M**（中文 24 篇 + 外文 27 篇）。

## 12. 必引外文的章节落点表（写作直接用）

> 这张表只覆盖 16 项必引外文；可引 7 项按需插在 Related Work。每行给的是「这一节要写的论断 → 引哪条 → 引什么 → 不要怎么写」，避免把文献写成流水账。新增中文 6 篇的落点见 12.1。

| 章节 | 要写的论断 | 引哪条 | 引什么（可直接落笔） | 不要怎么写 |
|---|---|---|---|---|
| 第 1 章 研究背景 | RAG 的定义与动机 | Lewis 2020 | 参数记忆 + 非参数向量索引；provenance 与知识更新；两类 formulation | 不要把 RAG 说成「把文档塞进 prompt」 |
| 第 1 章 研究背景 | GraphRAG 解决全局问题，本课题只做局部先修 | Edge 2024 | 实体图 + 社区摘要；comprehensiveness 胜率 72%–83%；本课题不做全局摘要 | 不要说 GraphRAG 是「更好的 RAG」；它是全局 sensemaking |
| 第 1 章 相关工作 | RAG 三范式与三支柱 | Gao 2023 | Naive / Advanced / Modular；retrieval / generation / augmentation | 不要只按时间线罗列 |
| 第 2 章 先修关系 | 先修 = 严格偏序 | Liang 2018 | Def 1 传递性与反对称；DAG 表示；传递约简唯一；查询数上下界 | 不要写「Liang 提出 Kahn」；全文没有 |
| 第 2 章 先修关系 | 教材/课件顺序可作弱先修信号 | Pal 2020 | 教材文本→显式/隐式先修；统计法优于 RefD；无需人工标注 | 不要说「教材顺序等于先修」 |
| 第 2 章 先修关系 | 先修边可评测 | Aroyehun 2020 | PRELEARN 二分类；in-domain F1 0.887 / cross-domain 0.690 | 不要把这组 F1 当作本课题基线 |
| 第 2 章 先修关系 | 反称约束 | ProPRL 2026 | 反称正则惩罚双向高置信；ACC/F1/AUC 超基线 1.96%–6.11% | 不要说它是「本体构建」；它是关系学习 |
| 第 2 章 教学理论 | 支架 / 认知负荷 / 辅导有效性 | Wood 1976、Sweller 1988、VanLehn 2011 | 脚手架原始出处；认知负荷；ITS 有效性 | 未核 Vygotsky 1978 前不要写 ZPD 引注 |
| 第 3 章 本体图 | CPN 必为 DAG；拓扑排序不唯一；拓扑分层 | Stavrinides-Zuev 2023 | 时间序→DAG；拓扑分层（Caltech 7 层）；隐藏先修；中介=桥梁 | 不要用一条拓扑序给概念硬排名 |
| 第 3 章 本体图 | 图级结构指标 | Zuev-Stavrinides 2025 | 广度 B=n/T、深度 D、流量 Φ；CIT 110.14 / 2.37 / −0.35；传递约简不变 | 不要把 B/D/Φ 当「检索质量」指标 |
| 第 3 章 本体构建 | 关系校准协议 | 鲍婷婷、赵呈领、田炜、OntRAG | Kappa=0.905（N=441）；三人多数表决；Re-Judge 三标准；分层抽样 κ=0.82 | 不要只写「人工校验」不报一致性 |
| 第 3 章 别名归一 | 别名/同一性 | 董梦如、王思丽、刘欣羽、LightRAG | `equal_to` 四字段；词典 Y/D/S/F/C/Z + 0.95；余弦 <0.6 判冲突；Original Chunks ID / Keywords | 不要把 376 条别名当平铺列表 |
| 第 4 章 切片 | 固定窗口 + 表格原子化是合理取舍 | Qu 2024、Kreileder 2026 | 语义分块成本未被稳定增益证明；cluster 未胜固定/递归；AQS | 不要写「语义分块一定更好」 |
| 第 4 章 切片 | 整句不切 + 预算停止 | RAPTOR 2024 | 100 token 整句溢出；collapsed tree；4% 摘要幻觉 | 不要照搬 100 token / 7 节点（英文 token） |
| 第 4 章 版面 | 幻灯片 reading order 与版面标签 | SlideVQA 2023 | 9 类版面标签；reading order 定义；JEM/JF1；deck 不跨划分 | 不要写成日文数据集；不要照搬整页图像 |
| 第 4 章 版面 | 现成工具的边界 | Docling 2024/2025 | v1.0 只覆盖 PDF；非 PDF 走 simple pipeline + python-pptx；图内文字丢失、跨栏拆断 | 不要引 2408.09869 证明「支持 PPTX」 |
| 第 4 章 检索 | 图检索的 0-LLM 权重与两级聚合 | HippoRAG 2024 | node specificity；同义边 τ=0.8；节点→passage；PPR 不设跳数 | 不要用 PPR 替代深度上限 |
| 第 4 章 检索 | 关系字段与增量并图 | LightRAG 2024 | Original Chunks ID / Keywords / Description；集合并集；610 次调用 vs <100 token | 不要照搬 1200 chunk size |
| 第 5 章 评测 | 先修边 P/R/F1 + 统计链 | Aroyehun 2020、陈旭海 2026 | PRELEARN F1；Friedman + Wilcoxon + Bonferroni + dz + 加权 κ | 不要只报均值不报显著性 |
| 第 5 章 评测 | 分块/生成质量指标 | Kreileder 2026、Gao 2023、王鑫林 2026、吴璇 2025 | AQS；EM/ACC/P/R/F1/MRR/NDCG；检索与生成分离 | 不要用 LLM 胜率当唯一指标 |

### 12.1 新增中文 6 篇的章节落点（2026-10-29，写作直接用）

| 章节 | 要写的论断 | 引哪条 | 引什么（可直接落笔） | 不要怎么写 |
|---|---|---|---|---|
| 1.2.4 现状述评 | 同课先例已有 3 条且路线各不同 | 耿海军 2025、蒲伟 2021、李钰卓 2026 | 耿：对照实验（均分 78.6±8.2 vs 70.3±9.5、优秀率 30% vs 12%、问卷 98 份 α=0.89）；蒲：监督式抽取 + 模板问答、全文无先修关系；李：平台模板导入、人工前驱后继、零定量 | 不要写「没人做过」；三篇指标互不可比，也不与本课题比 |
| 2.2.3 先修识别 | 国内已有三条技术路线 | 钱文琛、田沐阳、蒋润宇 | ITRGM 半监督（GNN+RoBERTa+变分）；CE-RGPA 规则+图传播（F1 0.538/0.487）；多源信息 BiLSTM+交叉注意力（55.67） | 不要写「优于国内方法」；跨数据集不可比 |
| 3.4.2 弱信号 | 课件结构信号的同类与差异 | 田沐阳、蒋润宇、Pal 2020 | 候选规则+图传播排序；多源信息融合；教材顺序弱信号 | 不要说它们做了「关系带证据切片」——都没有 |
| 5.2 先修边评测 | 先修边可做检出率 | 蒲伟、蒋润宇、Aroyehun | 蒲实体 F1 88.47 / 关系 91.72（监督式路线参照）；PRELEARN F1 0.887/0.690 | 不要把蒲的数字当基线；跨环境不可比 |

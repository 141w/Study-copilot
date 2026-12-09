# 通道 G2 评审方法留痕

## 协议名称
AI 评审通道 G2：两道门禁 + 证据动词法（与“按类型列判据”的流程不同）。

## 输入边界
- 仅依据 `blind_packet_rest.md` 中的端点、关系类型与教材片段；端点类型前缀取自 `review_manifest.json` 的 `source_id` / `target_id`。
- 关系语义以 `backend/app/experimental/netqa/llm_extractor.py` 的 `EXTRACTOR_SYSTEM_PROMPT` 为唯一权威；不使用学科常识补证。

## 两道门禁顺序（门禁不过直接落判定，不再下推）

### 门禁一：端点类型门禁
- 先按 manifest 前缀判定：`NET_HW_`=物理器件，`NET_STATE_`=状态，`NET_ALG_`=算法，`NET_DS_`=数据结构/报文格式，`NET_CON_`=抽象概念，`NET_V2_`=教材抽出概念节点。
- ImplementedBy：target 为 `NET_HW_` 或名称是路由器/交换机/多播路由器 → **wrong**；target 为 `NET_CON_`（协议/概念）→ **uncertain**（除非片段明确写“用该协议实现”这类实现动词）。
- SolvesProblem：target 非 `NET_STATE_` → **wrong**。
- PartOf：source 若为“协议/机制”、target 为“更宽泛的协议/体系”→ **uncertain**（is-a 或容器关系过松）。

### 门禁二：证据动词门禁
在片段内搜索关系动词/结构的原文，而非概念共现：
- PrerequisiteOf：需“先学/必须先/在学习……之前/基础是”等表述或明确知识依赖句；仅“推导、等于、从而、于是、随后”→ **uncertain**（推导/时序非先修）。
- ContrastsWith：需“区别/对比/不同/而……则”等对比结构；仅分两段介绍 → **uncertain**。
- PartOf：需“由……组成/分为……两部分/其中的字段/包含”等组成结构；仅“属于/是……的一种”→ **wrong 或 uncertain**。
- ImplementedBy：需“实现/采用/通过……完成/由……执行”；仅“使用/查找/依据/存放”→ **uncertain**。
- SolvesProblem：需“解决/缓解/避免/应对……（异常状态）”；仅“调整/设置/增大”→ **uncertain**。

两道门禁都过且证据动词明确、方向正确 → **correct**。片段整体不可读或与端点无关 → **uncertain**，`evidence_readable=0`。

## 判定执行
- 逐边单次判定，无采样；每条边独立过门禁一→门禁二，不回看其它边结论。
- uncertain 一律 `evidence_readable=0`；note 固定句式 `证据：“<≤20字原文引文或 无>”；<门禁几/缺什么动词>；依据：<图号/式号/小节>`，≤80 字。
- 评判顺序：按 edge_id 升序 E001…E086 逐条过两道门禁；本批共 48 条，全判无遗漏。

## 声明
AI 评审通道，逐边单次判定，无采样，temperature=0 等价。

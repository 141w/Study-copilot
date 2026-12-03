# 通道 G1 评审方法留痕

## 协议与范围
- 评审对象：`blind_packet_rest.md` 中 48 条候选边（source → target），仅依据所给教材片段判定，不补充学科常识，不参考任何既有评审结论。
- 关系语义唯一权威：`backend/app/experimental/netqa/llm_extractor.py` 的 `EXTRACTOR_SYSTEM_PROMPT`。
- 判定取值：`correct` / `uncertain` / `wrong`；`uncertain` 一律 `evidence_readable=0`。

## 按类型判据清单（类型内统一口径）
1. **PrerequisiteOf（28 条）**：判据句为“学 target 之前必须先掌握 source，无 source 则 target 难以理解/推演”。推导关系、时序先后、同段共现、参数被使用、分层相邻均不算先修；片段未体现知识依赖即判 uncertain。
2. **PartOf（8 条）**：判据句为“source 是 target 的组成部分（字段属于首部、首部属于报文段）”。is-a 子类、协议由某部分构成的松泛表述、规则参数、设备维护的内部表均不算组成；证据不足判 uncertain，边界错位/类型冲突判 wrong。
3. **SolvesProblem（5 条）**：判据句为“source 解决 target 所描述的异常/故障状态”。target 必须是 STATE；target 为协议/算法/概念/攻击类别/位置一律 wrong；仅述算法调整参数而未说解决异常状态判 uncertain。
4. **ContrastsWith（5 条）**：判据句为“二者同类易混，片段有横向辨析/对比句”。分述两套体系但无对比句、两端片段无关或缺失判 uncertain。
5. **ImplementedBy（2 条）**：判据句为“source 机制由被登记的 ALGORITHM 或 DATASTRUCTURE 节点实现”。物理器件/安全系统不算实现端；仅使用/查找/承载判 uncertain 或 wrong。

## 决策步骤
1. 读取 SPEC.md、blind_packet_rest.md、RUBRIC.md、EXTRACTOR_SYSTEM_PROMPT，固化上述判据。
2. 逐边：先写出该类型判据要求的句子，再比对片段是否具备；不具备则 uncertain，出现反证或结构性冲突则 wrong。
3. 按 edge_id 升序写回 CSV，note 固定句式 `证据：“<≤20字引文或无>”；<理由>；依据：<图号/式号/小节>`，≤80 字。
4. 自检：行数、id 一致性与升序、CSV 可解析、无违禁字样、note 长度。

## 声明
AI 评审通道，逐边单次判定，无采样，temperature=0 等价。

## 评判顺序与耗时
- 顺序：按 blind_packet_rest.md 打乱次序逐边判定，输出时按 edge_id 升序排列；本批 48 条一次性判完，未做二轮复核采样。

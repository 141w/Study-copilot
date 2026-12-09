# 通道 C 评审方法留痕

## 协议与输入
- 评审协议：SPEC.md §3–§4（输出契约与判定纪律）+ RUBRIC.md §2 / §2.1（关系类型边界，以修正后口径为准）。
- 关系语义权威：`backend/app/experimental/netqa/llm_extractor.py` 的 `EXTRACTOR_SYSTEM_PROMPT`（实体类别与五类关系定义）。
- 输入证据：`blind_packet.md` 中 24 条候选边（端点、关系类型、教材片段，顺序已打乱）。
- 未读取任何既有判定文件或其他通道产物；未引入学科常识补证。

## 决策步骤（规则清单逐项核对法）
对每条边按固定顺序核对五项清单：
1. **方向**：source→target 是否符合关系定义方向（PartOf=组成；ImplementedBy=机制→算法/数据结构，物理器件不算；SolvesProblem=target 必须为 State；PrerequisiteOf=先修；ContrastsWith=对称易混）。
2. **节点类型兼容**：端点是否落在该关系允许的类型上（HARDWARE 不得作为 ImplementedBy 目标；非 State 不得作为 SolvesProblem 目标）。
3. **直接支持句**：能否从片段逐字摘出一句说明该关系；仅“同时出现 / 相关 / 使用 / 并列”不计为支持。
4. **反证排查**：方向相反、器件当实现、协议/算法当问题状态、并列当先修、is-a 误作组成或实现。
5. **落判**：③成立且④不成立 → correct；③不成立且④不成立 → uncertain；④成立 → wrong。片段读不通、OCR 严重乱码、与端点无关 → uncertain 且 evidence_readable=0。

## 判定顺序与耗时
- 顺序：按 blind_packet.md 内出现顺序逐条核对，最终按 edge_id 升序落盘（E005 … E078）。
- 耗时：单轮顺序评审，24 条边一次性判定，无回看改判、无二次采样。

## 声明
AI 评审通道，逐边单次判定，无采样，temperature=0 等价。

## 本批计数
- correct 9；uncertain 10；wrong 5（详见 `channel_C_review.csv`）。

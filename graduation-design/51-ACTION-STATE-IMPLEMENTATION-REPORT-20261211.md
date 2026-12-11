# 动作/状态/整题通过率改造实施报告（2026-12-11）

| 属性 | 内容 |
|---|---|
| 依据 | 49 号改造清单；庾朝富等（2026）五类语义/四层架构/整题全通过率 |

## 一、已完成
| 项 | 结果 |
|---|---|
| P0 Action/State 模型 | `metamodel.py` 增 `ActionSpec/StateAssertion`；新表 `ontology_action_specs/runs/state_assertions` 已迁移（`a7c8d9e0f1a2`） |
| P0 状态字段 | `ontology_relations` / `exp_netqa_relations` / `quizzes` / `course_spaces` 增 `valid_from/valid_to/version/status`（`a8d9e0f1a2b3`） |
| P1 动作卡/API | `action_semantics.py` 5 个动作卡；`/api/ontology/actions/catalog|preview|execute`；execute 复用既有 publish_quiz/submit_quiz/weak_alerts/tbox/export 服务 |
| P2 状态语义 | `state_semantics.py` 状态断言有效期 + 状态转移校验；表已建；**检索过滤尚未接入**（下一步） |
| P3 TaskPass | `scripts/task_pass_eval.py`；G0′ **0.34** vs G3+ **0.65**（100题） |
| P4 OCR | `document_sources.read_pdf_source` 增低文本页 Vision OCR 兜底（`[OCR]` 标记）；`scripts/ocr_audit.py`；**本机 OCR 引擎不可用**（Vision 未安装），仅验证原生文本页 |

## 二、验收数据
- 动作/状态单测：3 passed；mypy 0；ruff 0；
- 数据库：动作/状态表已创建，C1–C3/CQ 未因新增列改变；
- TaskPass：G0′ 0.3400、G3+ 0.6500（见 50 号）；
- OCR：3 页审计原生文本 1241/977/1592 字符，`ocr_available=false`，未伪造 OCR 结果。

## 三、未完成/风险
1. **状态过滤未接检索**：`exp_netqa_relations.valid_to` 尚未加入 `retrieval.search` 的 WHERE；下一步在关系查询处加 `status=active AND (valid_to IS NULL OR valid_to > now())`；
2. **OCR 引擎缺失**：macOS Vision/pyobjc 或 tesseract 未安装；代码有兜底但本机不能做真实 OCR，需安装后再跑 `ocr_audit.py`；
3. **动作执行只做基础接线**：`tbox_extend`/`export_ontology` 依赖现有服务，尚未补齐所有失败回滚/幂等测试；
4. **TaskPass 是工程规则口径**，不是人工审阅；CITE 仅报告、不作硬门槛。

## 四、复现
- 迁移：`python -m alembic upgrade head`；
- 单测：`pytest tests/test_ontology_action_state.py -q`；
- TaskPass：`python scripts/task_pass_eval.py --out ...`；
- OCR 审计：`python scripts/ocr_audit.py --pdf ... --pages 30 100 200 --out ...`。
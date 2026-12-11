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
| P2 状态语义 | `state_semantics.py` 状态断言有效期 + 状态转移校验；表已建；**PostgreSQL 检索已加 valid_to 过滤**（SQLite 测试兼容跳过） |
| P3 TaskPass | `scripts/task_pass_eval.py`；G0′ **0.34** vs G3+ **0.65**（100题） |
| P4 OCR | `document_sources.read_pdf_source` 增低文本页 Vision OCR 兜底（`[OCR]` 标记）；`scripts/ocr_audit.py`；**本机 OCR 引擎不可用**（Vision 未安装），仅验证原生文本页 |

## 二、验收数据
- 动作/状态单测：3 passed；mypy 0；ruff 0；
- 数据库：动作/状态表已创建，C1–C3/CQ 未因新增列改变；
- TaskPass：G0′ 0.3400、G3+ 0.6500（见 50 号）；
- OCR：3 页审计原生文本 1241/977/1592 字符，`ocr_available=false`，未伪造 OCR 结果。

## 三、未完成/风险
1. ~~状态过滤未接检索~~ **已完成**：PostgreSQL 下 `retrieval.search` 已加 `valid_to` 过滤；SQLite 测试兼容跳过；
2. **OCR 引擎缺失**：macOS Vision/pyobjc 或 tesseract 未安装；代码有兜底但本机不能做真实 OCR，需安装后再跑 `ocr_audit.py`；
3. **动作执行只做基础接线**：`tbox_extend`/`export_ontology` 依赖现有服务，尚未补齐所有失败回滚/幂等测试；
4. **TaskPass 是工程规则口径**，不是人工审阅；CITE 仅报告、不作硬门槛。

## 四、复现
- 迁移：`python -m alembic upgrade head`；
- 单测：`pytest tests/test_ontology_action_state.py -q`；
- TaskPass：`python scripts/task_pass_eval.py --out ...`；
- OCR 审计：`python scripts/ocr_audit.py --pdf ... --pages 30 100 200 --out ...`。
## 五、OCR Review 发现与修复（2026-12-11）

用 `ocr-review` 对本改造 commit `d1c7b70` 做代码评审：**0 critical / 2 high / 4 medium**，已全部修复：

- **HIGH 迁移 nullable 漂移**：新增 `a9c0d1e2f3a4`，回填 `quizzes.status/version`、`course_spaces.version`、`ontology_relations/exp_netqa_relations.version` 并设 `NOT NULL + server_default`；
- **HIGH TaskPass aliases**：`task_pass_eval.py` 对 JSONB 字符串 `json.loads`，避免字符串被逐字符拆开；
- **MEDIUM OCR audit 空报告**：无 OCR 引擎时 `ocr_audit.py` 现在 **exit 2**，不再产出“看似完成”的假审计；
- **MEDIUM `[OCR]` 标记位置**：改为 OCR 文本末尾，避免覆盖真实标题；
- **MEDIUM API 异常**：`HTTPException` 不再被 broad except 吞成 500；
- **MEDIUM `_get_or_create_spec` 竞态**：捕获 `IntegrityError` 后回查。

> 真实 OCR 仍未执行：本机无可用 OCR 引擎；`ocr_audit_sample.json` 已删除，避免把它当 OCR 证据。

### 第二轮 OCR Review（`5c9266e`）

第二轮评审：0 critical / 0 high / 3 medium；已继续修复：
- aliases 解码后再校验 `list` 类型；
- ORM 增加 `server_default`，与迁移 `a9` 对齐；
- `_get_or_create_spec` 改用 savepoint，避免回滚调用方事务。
第三轮评审 `8911ca3`：**0 critical / 0 high / 0 medium**。

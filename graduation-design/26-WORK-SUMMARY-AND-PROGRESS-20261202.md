# 阶段工作总结与进度快照（2026-12-02）

| 属性 | 内容 |
|---|---|
| 报告日期 | 2026-12-02 |
| 代码 | `master` @ `1729bc8`（工作区干净） |
| 数据库 | PostgreSQL 单头 `c2d3e4f5a6b7`；当前为**纯净 v1 基线**（20 文档 / 2820 切片 / 1767 units） |
| 覆盖范围 | 最近 14 个提交（Phase A-1 收口 → Phase B → ed8 全链路 → Phase C 工程） |
| 总体进度 | **约 76%**（Stage 任务 31/41）；另有 Phase B/C 工程工具链 100% 就绪 |

---

## 一、最近几轮施工总结（14 个提交，均通过门禁）

| 轮次 | 主题 | 代表提交 |
|---|---|---|
| **A-1 工程收口** | 修 `/netqa/ask` 流式首包漏 `llm_config_source`；抽 `_persist_qa_log`+conftest 守卫堵单测写穿真实 PG；补双端/streaming/ingest/actions/teacher 覆盖（目标模块≥70%）；第8版教材小样质检；收口文档漂移+`.gitignore` | `02eb399` `a242546` `5aa3ce3` |
| **Phase B 寒假前置** | G0–G3 生成层评测框架（四维 KR/SC/CA/HR + 断点续跑）、第8版入库固化配置、双人盲审模板；ed8 接线（`--profile ed8/--page-offset/--qa-isolation`）+ Judge 校准 `--calibrate` | `98e9f2d` `a8a1e41` |
| **ed8 全链路** | ed8 接入教师上传接口 `POST /teacher/ingest`（profile 参数）→ 前端上传弹窗 ed8 开关/页偏移/QA隔离；3 页小样校准 **page_offset=0**（锚点 12/455/456/472/483 全对齐） | `09f8476` `d610415` `568cd05` |
| **Phase C 工程** | 一键编排脚本（基线留证→入库→零漂移→v2评测）；首跑发现；**回滚 v2**；**确定性精确评测**（关 ANN，逐位可复现）+ 确定性基线；空跑端到端验证；`--preflight` 自检 | `49515db` `d39e24c` `5e978b1` `429c264` `6313bf0` `2d2a0cd` |

> 关键实测结论：v1 指标在 HNSW 近似索引下不可逐位复现 → 已加 `--exact-search`（`SET LOCAL enable_indexscan=off`）实现确定性评测，实测连跑两次 **42/42 指标逐位一致**；确定性问题从“阻塞”转为“已解决（待正式批次复核）”。

---

## 二、实际进度表（16 号跟踪表）

| 阶段 | 时间窗 | 任务数 | 完成 | 进度 | 状态 |
|---|---|---:|---:|---:|---|
| 准备期 | 11-25 | 8 | 8 | 100% | ✅ |
| Stage 0 开题门禁 | 11-25~12-06 | 5 | 5 | 100% | ✅ 已提前 |
| Stage 1 语料+构建 | 01-11~02-05 | 9 | 6 | 67% | 🔶 卡 B4 素材 |
| Stage 2 OWL+Neo4j | 02-06~02-25 | 7 | 7 | 100% | ✅ |
| Stage 3 工作台+评测 | 02-26~03-21 | 7 | 5 | 71% | 🔶 双端前后端完成，待 G0–G3 实测 |
| Stage 4 论文+答辩 | 03-22~05-03+ | 5 | 0 | 0% | ⏸️ |
| **合计** | — | **41** | **31** | **约 76%** | — |

> 附加：**Phase B/C 工程工具链 100% 就绪**（不计入上表任务分母，属“实验/工具”层）。

---

## 三、按 18 号计划 Wave 看

| Wave | 状态 |
|---|---|
| Wave 0 开题+阻塞清零 | 🔶 W0-1 开题已定稿待签；**W0-2 素材(B4)缺**、W0-3 模型(B5)待冻结 |
| Wave 1 双端鉴权/桥接/落库 | ✅ 完成（提前） |
| Wave 2 第8版语料+本体v2+评测 | ⏸️ 0%，等 B4/B5（脚本已就绪） |
| Wave 3 动能层+前端原生融入 | ✅ 完成（提前） |
| Wave 4 应用层验证+中期 | ⏸️ 0% |
| Wave 5 论文+答辩 | ⏸️ 0% |

---

## 四、当前状态与阻塞

- **代码库**：`master` 干净；最近提交 `1729bc8`。
- **DB**：纯净 v1 基线（20 文档 / 2820 切片 / 1767 units）；确定性基线存档 `_derived/phase_c/deterministic_baseline.json`。
- **质量门禁**：pytest **1185 passed**（4 例仅 SQLite 缺 `pg_ts_config`，连 PG 通过）/ mypy 0 / ruff 0 / vue-tsc 0 / vitest 518 / build 成功。
- **待用户提供（P0，截止 12-02）**：
  - **B4** v2 五源素材：`00-教学大纲/`、`04-在线资源/` 仍缺（第8版正书+释疑已在盘）；
  - **B5** 主力模型冻结：余额/RPM/TPM/连通性 + 冻结 Model ID（G0–G3 与真实流式验收所需）。
- **其余**：B6 金标子图+双人盲审待组织；开题报告待签字；工程债 #18 `/ask` 真实流式验收。
- **确定性议题(#39)**：已实现确定性评测+确定性基线，待正式批次用 exact 复核 v1 零漂移闭环。

---

## 五、Phase C 工具链已就绪清单

| 交付 | 文件 | 说明 |
|---|---|---|
| 生成层评测核心 | `backend/app/experimental/netqa/gen_eval.py` | G0–G3 + 四维 KR/SC/CA/HR + 断点续跑 + 校准统计 |
| 生成层评测 CLI | `backend/scripts/netqa_gen_eval.py` | `--mock/--calibrate/--user` |
| 第8版入库固化 | `backend/app/experimental/netqa/ed8_ingest_config.py` | 页范围/跳过附录A/QA 隔离/`DEFAULT_PAGE_OFFSET=0` |
| 确定性检索 | `retrieval.search(exact_search=True)` / `netqa_eval --exact-search` | 关 ANN 精确检索，逐位可复现 |
| 一键编排 | `backend/scripts/netqa_phase_c.py` | 基线留证→五源入库→零漂移→v2 评测→可选 G0–G3；`--preflight/--dry-run/--strict/--skip-*` |
| 编排核心 | `backend/app/experimental/netqa/phase_c.py` | 文件选择/作业计划/指标比对/preflight 汇总 |
| 双人盲审模板 | `graduation-design/23-BLIND-REVIEW-TEMPLATE.md` | 金标子图 + Cohen κ 工作表 |

---

## 六、下一步（素材到位后一键执行）

```bash
cd backend
PYTHONPATH=. python scripts/netqa_phase_c.py --preflight      # 全绿再开跑
PYTHONPATH=. python scripts/netqa_phase_c.py --with-gen-eval --user <账号>
```

执行内容：v1 确定性留证 → 第8版五源入库 → v1 零漂移 → v2 评测 → G0–G3 生成层评测。

---

## 七、一句话总结

双端产品（教师端/学生端）与评测工具链已全部就绪并经真机验证；真正的剩余瓶颈只剩**两类外部资源（语料素材 + 模型冻结）**，它们决定 Phase C 能否产出论文核心数据。

# Phase 3 双端彩排清单（6 步闭环）

> 目标：答辩前按此顺序在标准端口完成一次“教师端→学生端→分析→问答→导出”全链路彩排并截图留证。
> 状态说明：接口/数据链路已由自动化脚本验证；**界面截图需真机执行**（本清单待执行）。

| # | 步骤 | 操作 | 预期结果 | 证据（截图命名） | 状态 |
|---|---|---|---|---|---|
| 1 | 教师登录与课程 | 教师账号 admin 登录 → 课程列表 | 看到「计算机网络（第8版）」公共课，五源统计正确 | 01-teacher-course.png | ⏳ 待真机 |
| 2 | 发布班级测验 | 教师端 → 测验 → 选择 18 题 → 发布到 23计科1班 | 学生端出现「班级待办测验」 | 02-assign-quiz.png | ⏳（题目已入库） |
| 3 | 学生答题 | 学生账号（sim_stu01 或真实同学）→ 答题并提交 | 提交成功，quiz_results 落库 | 03-student-quiz.png | ⏳（模拟数据已落库） |
| 4 | 薄弱点分析 | 教师端 → 分析/预警 | 错误率×提问频次双维预警（Top 概念） | 04-weak-alerts.png | ⏳（服务已验证） |
| 5 | 本体问答与 G0 对比 | 学生/教师 → 聊天 → 课程本体增强 vs 纯大模型 | 双栏流式回答，来源可点，qa_logs 落库 | 05-chat-g0.png | ⏳ 待真机 |
| 6 | 图谱联动与导出 | 分析→薄弱点→点击跳转课程图谱；教师端导出 OWL/同步 Neo4j | 图谱定位概念；OWL/TTL 与 Neo4j 节点可见 | 06-kg-export.png | ⏳（OWL/Neo4j 已验证） |

## 彩排前置
- 后端 8000（或占用时用 8010）；前端 3000；Neo4j 7687（容器 study-copilot-neo4j）。
- 教师 admin / 学生可注册或使用 sim_stu01..20（模拟）。

## 已完成（非截图部分）
- 班级测验 18 题入库 + 20 名模拟学生 360 份作答 + 105 条问答日志；
- 薄弱点预警服务返回 26 个概念预警（Top：快恢复算法 85%、CIDR 70%、拥塞窗口 67.5%）；
- OWL/TTL 已导出、Neo4j 已同步 959 概念/991 关系。

> 注：第 3/5 步若要“真实学生”证据，需至少 5–10 名同学实操；当前为模拟数据，论文须标注来源与样本构成。

## 本次真机执行结果（2026-12-04 23:43–23:46）
- 后端 8000 / 前端 3000 均启动成功（/health healthy），admin 登录成功。
- 已自动截图（graduation-design/phase3/screenshots/）：
  - 01-home-authed.png（教师登录后首页）
  - 02-course-governance.png（课程空间：计算机网络（第8版））
  - 03-quiz-management.png（测验管理页）
  - 04-class-analytics.png（班级学情看板：提问 79 / 概念 8 / 错题 18 / 预警 26，Top 快恢复85%、CIDR70%、拥塞窗口67.5%）
  - 05-students.png（学生与班级管理：48 名学生，累计答题 376/错题 201，可见 sim_stu01–20）
  - 06-ai-qa.png（AI 问答页：问答/课程本体/讨论三模式与快速/深度研究）
- 待补：学生端“班级待办测验”截图（需 sim_stu01 登录）、图谱联动与 OWL/Neo4j 导出的界面截图；问答实际作答因元素定位未完成（接口链路此前已验证）。

## 补充执行（2026-12-04 23:47–23:55）
- 课程文档关联：创建 8 条 Document 记录并绑定到公共课（教材正书/释疑/大纲/5 篇在线），课程卡现显示 8 份文档（02-course-governance.png 已更新）。
- 学生端待办测验：sim_stu01 登录成功（学生学习视角/23计科1班），quiz 页显示「班级待办测验（23计科1班）」18 题且均“已完成”（模拟已作答）→ 08-student-quiz.png。
- Neo4j 图库可视化：Neo4j Browser 登录成功（09/10 截图），执行 MATCH (n:Concept) RETURN n LIMIT 25 返回 25 个 Concept 节点 → 11-neo4j-graph.png；12-neo4j-relations.png 为关系查询界面截图。

## 补充执行（2026-12-04 23:56–00:10）
- **问答作答（API 触发）**：用 sim_stu01 登录取 JWT，调用 POST /api/experimental/netqa/ask（mode=full、corpus_version=netqa_v2_ed8、course_space_id=公共课），15.1s 返回答案（命中概念：慢开始/快恢复，含易混矩阵；答案 2355 字，明确说明“资料未直接介绍快恢复，以下为一般性原理”）。页面写为 chat_answer_api.html 并截图 14-chat-api-answer.png（含来源卡片与耗时/tokens）。
- **Neo4j 关系图**：Browser 执行 MATCH p=(a:Concept)-[r]->(b:Concept) RETURN p LIMIT 25 → **35 节点 / 25 关系**，截图 13-neo4j-relations.png。
- 截图合计 **14 张**。

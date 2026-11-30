# 第 8 版教材 page_offset 校准（3 页小样 + 全量锚点复核）

| 项 | 内容 |
|---|---|
| 日期 | 2026-12-01 |
| 对象 | `谢希仁 - 计算机网络（第8版）(2021 电子工业出版社)`（485 页） |
| 目标 | 校准 `page_offset`，使 `book_page = physical_page - page_offset` 与印刷书页一致，从而正确套用 `ed8_ingest_config` 的正文/附录范围 |
| 结论 | **page_offset = 0**（PDF 物理页 == 印刷书页） |

## 一、方法
1. 全量扫描 485 页 `get_text()`，抽取页尾纯数字作候选印刷页码（本书文字层页码稀疏，单独用不可靠）；
2. 以章节/附录锚点为主证据：定位 `第1章`、`第9章末习题`、`附录A`、`附录B`、`附录C/参考文献` 的物理页；
3. 用 3 页小样（正文起始 / 附录A / 附录B）交叉验证映射一致。

## 二、锚点证据（物理页 == 书页，offset=0）
| 物理页 | 内容（get_text 首行） | 对应书页 | 与 ed8 配置一致 |
|---|---|---|---|
| 12 | 第 1 章 概述 | p.12（CONTENT 起点） | ✅ |
| 455 | 第9章习题 9-25/9-26 | p.455（CONTENT 终点） | ✅ |
| 456 | 附录A 部分习题的解答 | p.456（APPENDIX_A 起点，跳过） | ✅ |
| 472 | 附录B 英文缩写词 | p.472（APPENDIX_B 起点，跳过） | ✅ |
| 483 | 附录C 参考文献与网址 | p.483（TAIL 起点，跳过） | ✅ |

> 四个边界（12 / 455 / 456 / 472 / 483）与 `ed8_ingest_config` 完全对齐，故 offset=0。

## 三、套用 ed8 过滤器后的页统计（offset=0）
- 总页数：**485**；保留（正文）：**444 页**（12–455）；跳过：**41 页**（1–11 前置页 + 456–485 附录/索引）。
- 跳过的首尾页抽样：[1..11, 456, …, 480, 481, 482, 483, 484, 485]。

## 四、固化
- `ed8_ingest_config.DEFAULT_PAGE_OFFSET = 0`（并写入 `main_corpus_config()["default_page_offset"]`）。
- CLI `netqa_ingest.py --profile ed8` 与教师接口 `POST /api/teacher/ingest?profile=ed8` 的 `page_offset` 默认值为 0，**即已对齐校准结果**，无需额外传参。
- 若更换 PDF 版本/扫描件（排版不同），重跑本校准即可更新该常量。

## 五、复核命令
```bash
cd backend
PYTHONPATH=. python - <<PY
import glob, fitz
from app.experimental.netqa import ed8_ingest_config as ed8
p = glob.glob("../graduation-design/netqa_corpus/01-教材/*第8版*电子工业*.pdf")[0]
d = fitz.open(p)
print("kept", sum(1 for i in range(1, d.page_count+1) if not ed8.should_skip_for_main(i)))
print("phys12:", d[11].get_text().splitlines()[0][:20])
print("phys456:", d[455].get_text().splitlines()[0][:20])
PY
```

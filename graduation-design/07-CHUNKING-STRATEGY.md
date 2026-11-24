# NetQA 切片策略：现状、关键代码与改造方案（v3）

> 版本：v3（2026-10-25）。v2 吸收 7 项评审意见；v3 再补 5 项跨模块咬合修正（SourceUnit 字段对齐、按单元类型扩展、408 单选/综合、PDF 跨页缝合、source_unit_text 唯一定义）。**本版用于冻结 `chunks.jsonl` 哈希前的最终设计**。  
> 适用对象：`graduation-design/netqa_corpus/` 下的 9 份 PPTX（谢希仁《计算机网络》第 7 版课件）。  
> 证据口径：改造前数字为本机对 9 份 PPTX 实测；改造后数字标为「目标值 / 待复测」。  
> 代码基准：仓库 `backend/` 当前 `master` 工作区。

---

## 0. 结论摘要

1. **当前 PPTX 已经走「固定分块」**：`select_chunking_chain()` 对 `.pptx` 返回 `["fixed"]`；`FixedChunker.chunk_document()` 按 page 循环，一张幻灯片天然是一块，不跨页。
2. **改造前实测**：1,668 张幻灯片 → 1,660 个原始块 → 去重后 1,575 块；中位块长 104–155 字，最大 531 字；15 张页 0 块；42 张重复页。
3. **三个原有硬缺陷**：组合形状漏抽 22.1% 字符（第 04 章 24.0%）；`chunk_overlap` 对 fixed 是空操作；去重与坐标是全文级，重复页会跨页合并/指错位置。
4. **v2 新增 7 项修正**（缺一不可）：
   - 组合形状按视觉坐标排序，表格转 Markdown 行；
   - 单元内切分改为「原文 span 切片」，不再字符串拼接 + `find()`；
   - 向量化输入注入 `section_path | slide_title`，`content` 仍存纯正文；
   - 断句优先级改为「换行 > 句末标点 > 逗号/空格 > 硬切」，适配恢复后的图表文本；
   - `duplicate_of` / `subsumed_by` 记录一律 `embedding = NULL`，不参与检索；
   - 检索采用 `top_k=5` + 同 `section_path` 的相邻单元扩展（`slide/page/section` 允许 ±1，`question` 固定 0），并在 `chunk_config.yaml` 冻结；
   - 验收 #3 改为「单元全覆盖 + 总块数下限」，不再用 `chunks + low_text = 1,668`。
5. **v3 新增 5 项跨模块咬合**：
   - `exp_` 表字段统一为 `unit_type/unit_ordinal/unit_title/unit_char_*` + `locator JSONB`；
   - `±1` 扩展只作用于连续语篇，`question` 不扩展；
   - 408 区分 `mcq` 与 `comp`，题号单调递增，综合题整题一个单元且每个子块带共享题干；
   - PDF 物理分页造成的跨页断句/断表，用 `continuation_of` + ±1 页窗口缝合；
   - 明确 `SourceUnit.text` 是页眉页脚剔除、几何排序、表格转 MD 后的最终规范化文本，span 切片只在这份文本上做。
6. **主链路零破坏**：不改 `pgvector_store.search()` 签名，不写 `document_chunks`；实验走 `experimental/netqa/` 与 `exp_` 表。
7. **执行状态（2026-10-25）**：PPTX v1 已落地并入库，**2,623 块 / 2,474 条向量**；OCR 尝试 6 页、保留 3 页共 545 字；PDF/DOCX/408 仍按 §11 待实现。详见 §13。

---

## 1. 当前策略的完整调用链

```
document_service.process_document()
  └─ document_parser.extract_pages()
       └─ PPTXParser：一张幻灯片 = 一个 page
  └─ profile_document() + select_chunking_chain()
       └─ .pptx → ["fixed"]
  └─ run_chunking_chain()
       ├─ FixedChunker.chunk_document(pages)      # 按 page 循环
       ├─ deduplicate_chunks(..., 0.85)           # 全局相邻模糊去重
       ├─ validate_chunks(...)                    # 5 条宽松校验
       ├─ enrich_chunk_breadcrumbs()              # context_header
       └─ attach_source_coords()                  # 全文 char_start/char_end
  └─ PgVectorStore.add_chunks()
       ├─ embed_text = context_header + "\n\n" + body
       └─ document_chunks（主表）
```

### 1.1 参数与行为

| 项 | 当前值 | 说明 |
|---|---|---|
| 分块策略 | `fixed` | `.pptx` 强制固定分块，不参与自适应链 |
| `chunk_size` | 500 | **字符**，不是 token |
| `chunk_overlap` | 50 | **字符**；且对 fixed 实际未生效（§4 P1-1） |
| `min_chunk_size` | 100 | 小于 100 字的相邻块会被合并 |
| Markdown 感知 | 开启 | 只识别 `#` 标题与 `---` 分隔线；PPTX 正文通常没有，等于不拆 |
| 分块单位 | 一个 page（一张幻灯片） | 外层按 page 循环，不跨页 |
| 页内切分 | 句子滑窗 | 单页超过 500 字才切；按句号/问号/分号切句 |
| 去重 | Jaccard ≥ 0.85 | 相邻块合并，保留较长文本；**可跨页** |
| 坐标 | 全文 `find()` | `char_start/char_end` 指向拼接后全文，不是页内坐标 |
| `source_content` | 每块一份全文 | 严重冗余（§4 P0-7） |
| 入库 | `document_chunks` | 与主系统共用表，不是实验隔离表 |

### 1.2 改造前实测（9 份 PPTX）

| 文件 | 幻灯片 | 解析字符 | 原始块 | 去重后 | 中位块长 | 最大块长 | 被切多块页 | 0 块页 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 第01章 | 157 | 18,107 | 155 | 155 | 104 | 354 | 0 | 2 |
| 第02章 | 84 | 13,101 | 84 | 83 | 151 | 533 | 1 | 1 |
| 第03章 | 186 | 23,645 | 183 | 170 | 128 | 283 | 0 | 3 |
| 第04章 | 339 | 55,856 | 338 | 330 | 155 | 531 | 4 | 5 |
| 第05章 | 239 | 35,309 | 238 | 229 | 138 | 449 | 0 | 1 |
| 第06章 | 305 | 45,096 | 307 | 273 | 138 | 469 | 2 | 0 |
| 第07章 | 138 | 20,030 | 138 | 131 | 136 | 324 | 0 | 0 |
| 第08章 | 113 | 17,331 | 110 | 97 | 148 | 304 | 0 | 3 |
| 第09章 | 107 | 17,210 | 107 | 107 | 149 | 443 | 0 | 0 |
| **合计** | **1,668** | **245,685** | **1,660** | **1,575** | — | **531** | **7** | **15** |

补充：

- 递归遍历组合形状后，9 份 PPTX 实际字符 **315,380**；当前解析器少 **69,695 字（22.1%）**。
- 中文字符：递归口径 **148,348**，当前解析器 **145,683**，少 **2,665 字（1.8%）**。丢失以英文术语、标注、公式周边文本为主。
- 第 04 章单章：55,856 → 73,637 字，少 **24.0%**；中文少 **8.5%**。
- `chunk_overlap` 对照（第 04 章）：500/50 与 500/200 均为 338 原始块、330 去重块，确认参数未传入。
- 去重 1,660 → 1,575，少 85 块；文本哈希重复页 42 张，其余约 43 块来自相邻短块/重叠合并。

> **注意**：以上是「修复前」基线。找回 22.1% 字符后，块长、块数、token 分布都会变，必须按 §7 重新验收，不能沿用上表做冻结。

---

## 2. 关键代码

### 2.1 PPTX 被强制走 fixed

`backend/app/core/chunk_strategy.py:140-148`

```python
def select_chunking_chain(profile: DocProfile, filename: str = "") -> list[str]:
    fn = filename.lower()
    # Presentations preserve slide boundaries best via fixed chunking
    if fn.endswith((".pptx", ".ppt")):
        return ["fixed"]
```

### 2.2 固定分块器参数

`backend/app/core/chunker.py:198-208`

```python
def __init__(
    self,
    chunk_size: int = 500,
    chunk_overlap: int = 50,
    min_chunk_size: int = 100,
    respect_markdown: bool = True,
):
    self.chunk_size = chunk_size
    self.chunk_overlap = chunk_overlap
    self.min_chunk_size = min_chunk_size
    self.respect_markdown = respect_markdown
```

### 2.3 按页循环：PPTX 天然不跨页

`backend/app/core/chunker.py:351-380`

```python
async def chunk_document(self, pages, source_name="doc"):
    chunks = []
    chunk_id = 0
    for page in pages:
        page_text = page.get("text", "")
        page_num = page.get("page", 0)
        if not page_text or not page_text.strip():
            continue
        for chunk_text in self.split_text(page_text):
            if not chunk_text or len(chunk_text.strip()) < 10:
                continue
            chunks.append({
                "id": f"{source_name}_{chunk_id}",
                "text": chunk_text,
                "source": source_name,
                "page": page_num,
                "char_count": len(chunk_text),
                "chunking_method": "fixed",
            })
            chunk_id += 1
    return chunks
```

要点：外层 `for page in pages` 保证不跨页；`< 10` 字块被丢弃（15 张 0 块页的直接原因）；`id` 是「文件名_序号」，不稳定。

### 2.4 页内句子滑窗

`backend/app/core/chunker.py:322-331`

```python
for sent in sentences:
    sz = len(sent)
    if size + sz > self.chunk_size and size >= self.min_chunk_size:
        chunks.append(" ".join(current))
        current = self._build_overlap_sentences(current)
        size = sum(len(s) for s in current)
    current.append(sent)
    size += sz
```

要点：先判断后加句，单句可让块超限（最大 531 > 500）；无 token 计数；`" ".join()` 会改变原文空白，为坐标回查埋雷。

### 2.5 全局相邻去重

`backend/app/core/chunking_pipeline.py:91-95`

```python
chunker = create_chunker(method=method, **_chunker_kwargs(method, extra))
candidate_chunks = await chunker.chunk_document(pages, source_name)
candidate_chunks = deduplicate_chunks(
    candidate_chunks, similarity_threshold=0.85
)
```

`backend/app/core/chunker.py:760-790` 对「相邻」块做 Jaccard，不区分 page；合并后把不同页码塞进 `pages` 列表。

### 2.6 `chunk_overlap` 对 fixed 是空操作

`backend/app/core/chunking_pipeline.py:150-165`

```python
def _chunker_kwargs(method: str, extra: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if "chunk_size" in extra:
        ...
    if "chunk_overlap" in extra and method == "fixed":
        # FixedChunker currently has no overlap ctor arg; keep hook for future
        pass
    return out
```

注释不准确：`FixedChunker.__init__` 有 `chunk_overlap`，只是没传。

### 2.7 全文级字符坐标与全文冗余

`backend/app/core/chunking_pipeline.py:214-232`

```python
cursor = 0
for c in chunks:
    text = c.get("text") or ""
    c["source_content"] = full_text
    ...
    idx = full_text.find(text, cursor)
    if idx < 0:
        idx = full_text.find(text)
    ...
    cursor = idx + max(1, len(text) - 20)
```

要点：`full_text` 是全文档拼接；重复页 `find()` 可能命中别处；每块存一份 `source_content`，存储冗余。

### 2.8 PPTX 解析器不递归组合形状

`backend/app/core/document_parser.py:587-605`

```python
for slide_num, slide in enumerate(prs.slides):
    slide_text = []
    for shape in slide.shapes:
        if hasattr(shape, "text") and shape.text.strip():
            slide_text.append(shape.text.strip())
        if shape.has_table:
            for row in shape.table.rows:
                for cell in row.cells:
                    if cell.text_frame.text.strip():
                        slide_text.append(cell.text_frame.text.strip())
    if slide_text:
        text_content.append({"page": slide_num + 1, "text": "\n".join(slide_text), "images": []})
    else:
        text_content.append({"page": slide_num + 1, "text": "", "images": []})
```

要点：`slide.shapes` 顶层遍历，不进入 group shape；表格单元格直接 `"\n".join()`，行列语义丢失；没有标题/章节/低文本标记。

### 2.9 主链路 embedding 已经支持 breadcrumb

`backend/app/core/pgvector_store.py:107-112`

```python
for c in chunks:
    header = c.get("context_header") or (c.get("metadata") or {}).get("context_header") or ""
    body = c.get("text") or ""
    embed_texts.append(f"{header}\n\n{body}" if header else body)
```

这说明主链路的向量化文本是「breadcrumb + 正文」。实验摄入必须复刻这一行为，不能只对裸正文编码。

### 2.10 入库到主表

`backend/app/services/document_service.py:269-275`

```python
from sqlalchemy import delete as sa_delete
await spans.start_stage("embed")
await db.execute(sa_delete(DocumentChunk).where(DocumentChunk.document_id == doc_id))
store = PgVectorStore(user_id=user.id)
await store.add_chunks(chunks, doc_id, db=db)
await spans.end_stage("embed", "vectors written")
```

`document_chunks` 字段见 `backend/app/db/database.py:325-341`。

---

## 3. 当前策略的问题归因

| # | 现象 | 根因 | 影响 |
|---|---|---|---|
| 1 | 整库少 22.1% 字符 | PPTX 解析器不递归 group shape | 术语/表头/公式标注丢失 |
| 2 | `chunk_overlap` 改不动 | `_chunker_kwargs` 对 fixed 直接 `pass` | API/前端参数形同虚设 |
| 3 | 15 张页 0 块 | `chunk_document` 丢弃 `<10` 字块 | 图片页/封面静默消失 |
| 4 | 42 张重复页被跨页合并 | 全局相邻 Jaccard 去重 | 两张幻灯片塌成一块 |
| 5 | 坐标可能错位 | 全文 `find()` + 重复文本 | 引用/证据链指错位置 |
| 6 | 块最大 531 > 500 | 先判断后加句 | 无硬上限，可能超模型窗口 |
| 7 | 没有 token 概念 | 全链路按字符 | 与「模型 token 窗口」口径不一致 |
| 8 | 实验数据写主表 | 复用 `document_chunks` | 污染 analysis/progress 统计 |
| 9 | 组合形状文本顺序乱 | 按 XML 树/创建顺序 | 两条并排的协议栈文本可能交错 |
| 10 | 表格语义坍塌 | 单元格 `"\n".join()` | 路由表/首部字段失去行列对应 |
| 11 | 页内 `join` 与坐标冲突 | 拼接改变空白，再 `find()` | 验收 #6 可能直接失败 |
| 12 | 页内去重叠与滑窗矛盾 | v1 同时要求「保留 50 token 重叠」和「页内去重叠」 | 设计自相矛盾 |
| 13 | 向量缺章节/标题语义 | 仅对正文编码 | 短要点页召回率下降 |
| 14 | 恢复字符后断句失效 | 图表文本靠换行分隔，无中文句末标点 | 整页被当超长单句，频繁软切 |
| 15 | 重复页仍参与检索 | `duplicate_of` 未定义是否建向量 | 浪费 top_k 名额 |
| 16 | 动画递增页识别不了 | 仅 sha256 精确去重 | 前缀/真子集页重复召回 |
| 17 | 验收 #3 公式错误 | `chunks + low_text = 1,668` 忽略一页多块 | 单测必挂 |

---

## 4. v2 目标设计

### 4.1 总原则

- **主链路零破坏**：不改 `pgvector_store.search()` 签名，不写 `document_chunks`，不改其他文档类型的自适应链。
- **PPTX 解析器修 bug 属于共享底座修复**：递归 group shape、视觉排序、表格 Markdown、标题/章节/低文本标记，加单测后合入。
- **NetQA 分块/检索/入库放实验目录**：`backend/app/experimental/netqa/`，表前缀 `exp_`。
- **切块与检索后处理一次冻结**：`chunk_config.yaml` + `chunks.jsonl` 哈希，M0–M5 共用。

### 4.2 P0-1：组合形状按视觉顺序展开，表格转 Markdown

**问题**：按 XML 树顺序递归，会把并排的协议栈、分组交换图按创建顺序交错；表格按单元格换行拼接，行列语义丢失。

**做法**：

1. 递归展开 group shape，计算每个叶子形状的绝对包围盒。组内子形状坐标是子坐标系，需要按组的 `a:xfrm`（`off/ext` 与 `chOff/chExt`）做一次仿射变换；嵌套组逐层复合。
2. 收集叶子节点后按「行聚类 + 行内左到右」排序：
   - 先按 `top` 排序；
   - 若两个形状的垂直中心差小于行高阈值（如中位高度的一半），视为同一行；
   - 行内按 `left` 排序；
   - 用 `(top, left, xml_order)` 做稳定 tie-breaker，保证两次运行顺序一致。
3. 表格不要 `"\n".join()`，转为 Markdown：

```python
def table_to_markdown(table) -> str:
    rows = []
    for r in table.rows:
        cells = []
        for c in r.cells:
            # 合并单元格：被覆盖的格子填空，避免重复文本
            cells.append("" if getattr(c, "is_spanned", False) else c.text.replace("\n", " ").strip())
        rows.append("| " + " | ".join(cells) + " |")
    if len(rows) >= 2:
        sep = "| " + " | ".join(["---"] * len(table.columns)) + " |"
        rows.insert(1, sep)
    return "\n".join(rows)
```

4. 幻灯片标题单独提取：优先 `slide.shapes.title`，否则取排序后的第一个非页眉文本行；章节从文件名与 `第 N 章` / `N.M` 行解析，写入 `slide_title / section_path`。
5. `low_text = len(clean_text.strip()) < 30`；图片页也保留记录。

**目的**：找回 22.1% 字符，同时保证文本顺序与投影仪上看到的一致；表格行保留列对位，供本体抽 `PartOf` / 首部字段关系。

### 4.3 P0-2：span 切片，彻底解决坐标回查与单元内重叠矛盾

**问题**：v1 先断句再 `" ".join()`，改变空白；再用 `find()` 回查，验收 `source_unit_text[start:end] == content` 必挂。v1 还同时要求「保留 50 token 重叠」和「单元内去重叠」，自相矛盾。

**做法**：

1. 对清洗后的 `source_unit_text` 先做「带下标的断句」，得到 `units = [(start, end, kind), ...]`，不拼接字符串。
2. 断句优先级（适配恢复后的图表文本）：

```
段落/换行（\n\n、\n）
  > 句末标点（。！？；.!?;）
  > 逗号/顿号/空格（，,、 ）
  > 字符硬切
```

   PPTX 的每条项目符号通常是一行，换行必须作为第一优先级；否则整页流程图会被当成一个超长单句。**换行是断句单位，不是强制的一块一行**：组块时仍按 token 预算把相邻 unit 合并，直到接近模型 token 上限（当前 128）。

3. 组块时只记录 `chunk_start / chunk_end`，最终 `content = source_unit_text[chunk_start:chunk_end]`。**不做任何 `join` 或 `strip` 后再查找**；首尾空白通过调整 `chunk_start/end` 到第一个/最后一个非空白字符来去掉。
4. **保留单元内 50 token 重叠**：下一块的起始 unit 回退到累计约 50 token 的位置；重叠部分仍是原文 slice。
5. **取消「单元内去重叠」**：单元内不再做模糊去重。重叠是设计的一部分，不是要清理的脏数据。
6. 单句/单行超过 `max_tokens` 时，在该 unit 内部按逗号/空格/字符切出子 span，保证每一块仍然是连续 slice。

**伪代码**：

```python
units = split_units_with_spans(source_unit_text)  # [(start, end), ...]

i = 0
while i < len(units):
    start = units[i][0]
    j = i
    while j < len(units):
        end = units[j][1]
        if count_tokens(source_unit_text[start:end]) > max_tokens:
            break
        j += 1
    if j == i:  # 单个 unit 就超限
        sub_units = soft_split_span(units[i], max_tokens)
        ...  # 拆成子 span 后逐个产出
        i += 1
        continue
    emit(start, units[j - 1][1])
    # 计算下一块的回退起点：累计约 overlap_tokens
    i = max(i + 1, find_overlap_start(units, i, j, overlap_tokens))
```

**目的**：`source_unit_text[start:end] == content` 恒成立，坐标回查不需要 `find()`；50 token 重叠真实存在；重复页也不会指错位置。

### 4.4 P0-3：断句与 token 口径

- 分块器初始化时从 `Embedder` 取一次 `max_seq_length` 与 `count_tokens`。
- `count_tokens` 必须 **含特殊 token**，与模型 `max_seq_length` 对齐：

```python
def count_tokens(self, text: str) -> int:
    return len(
        self.model.tokenizer.encode(text, add_special_tokens=True, verbose=False)
    )

@property
def max_seq_length(self) -> int:
    return int(self.model.max_seq_length)
```

- 硬上限取 `embedder.max_seq_length`；**text2vec-base-chinese 实测为 128 token（含 `[CLS]/[SEP]`）**，不是 512。单句/单行超限时按 §4.3 的软切处理。
- 恢复组合形状后，英文缩写、IP、端口会被 WordPiece 拆成更多子词；**不要再以「500 字」估算 token**，一切以 tokenizer 实测为准。
- 如果模型未加载，回退到 120 字符并记录 `tokenizer_fallback=true`，不得静默。

**目的**：入库前就保证不超过模型窗口，避免 embedding 阶段静默截断；换行优先保证图表文本不被拦腰切断。

### 4.5 P0-4：向量化文本注入章节与标题

**问题**：短要点页（如标题「慢开始算法」，正文只有一句「每经过一个传输轮次，拥塞窗口 cwnd 加倍」）只对正文编码，向量缺少主题语义，召回率低。

**做法**：

- `content` 仍存纯正文，保证坐标不变量。
- 向量化文本单独构造：

```python
context_header = " | ".join(x for x in (section_path, slide_title) if x)
embed_text = f"{context_header}\n{content}" if context_header else content
```

- `exp_netqa_chunks` 同时存 `context_header`，便于审计；不存完整 `embed_text`，只存 `embed_text_hash`（可选）。
- 主链路 `PgVectorStore.add_chunks` 已经按 `context_header + "\n\n" + body` 编码（§2.9）；实验摄入必须复刻同一规则，避免两套口径。

**目的**：向量同时编码「章节 + 标题 + 正文」，短页也能被主题词召回；`content` 保持纯正文，坐标验收不受影响。

### 4.6 P0-5：跨单元去重与动画递增单元

**问题**：`duplicate_of` 记录如果照常建向量，检索 top_k 会同时召回主块与重复块；sha256 识别不了「第 N 个单元是第 N+1 个单元的真子集」的动画递增页。

**做法**：

1. **精确重复**：`content_hash` 相同 → 后者 `duplicate_of = 前者 chunk_id`，`embedding = NULL`。
2. **相邻单元真子集**：同 `section_path`、相邻单元、规范化空白后，若 `lines(N) ⊂ lines(N+1)` 且 `len(N)/len(N+1) >= 0.7` → 前者 `subsumed_by = 后者 chunk_id`，`embedding = NULL`。**仅对 `slide/page/section` 生效；`question` 不做子集检测**，因为相邻题号在知识点上互不连续。
3. 两类记录都保留 `unit_type/ordinal` 与正文，只用于证据链/定位映射，不进入向量索引。
4. 检索过滤统一为：

```sql
WHERE low_text = FALSE
  AND duplicate_of IS NULL
  AND subsumed_by IS NULL
  AND embedding IS NOT NULL
```

**目的**：避免重复块浪费 top_k；动画页只保留最终完整页做检索，前序页仍可追溯。

### 4.7 P0-6：单元文本只存一份

**问题**：v1 沿用 `source_content`，每块存一份全文，2,600 块 × 全文，严重冗余。

**做法**：

- 新增 `exp_netqa_units`：`document_id / unit_type / ordinal / text / text_hash / unit_title / section_path / locator / low_text / char_count`。
- `exp_netqa_chunks` 只存 `unit_type / unit_ordinal / unit_char_start / unit_char_end / content`；需要原文时按 `(document_id, unit_type, ordinal)` 回查 units 表。
- 不再存 `source_content`。

**目的**：存储从「每块一份全文」降到「每单元一份」，同时保留完整坐标回查能力。

### 4.8 P0-7：实验表、HNSW 索引与检索函数

**字段命名从 PPTX 视角改为 SourceUnit 视角**：不用 `page` / `slide_title` / `page_char_*`，统一为 `unit_type / unit_ordinal / unit_title / unit_char_*`，避免第 2 步接入 PDF 与 408 时二次迁移。

```sql
CREATE TABLE exp_netqa_documents (
    id VARCHAR(36) PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL,
    filename VARCHAR(255) NOT NULL,
    source_type VARCHAR(32) NOT NULL,       -- textbook | slides | exam
    corpus_version VARCHAR(32) NOT NULL,
    file_sha256 CHAR(64) NOT NULL,
    page_count INT NOT NULL,
    char_count INT NOT NULL,
    status VARCHAR(16) DEFAULT 'ready'
);

CREATE TABLE exp_netqa_units (
    document_id VARCHAR(36) NOT NULL REFERENCES exp_netqa_documents(id) ON DELETE CASCADE,
    unit_type VARCHAR(16) NOT NULL,          -- slide | page | section | question
    ordinal INT NOT NULL,                    -- 幻灯片号 / PDF 页码 / 章节序号 / 题号
    text TEXT NOT NULL,                      -- 最终规范化文本（span 切片唯一基准）
    text_hash CHAR(64) NOT NULL,
    unit_title VARCHAR(255),
    section_path VARCHAR(255),
    locator JSONB NOT NULL DEFAULT '{}',     -- {"slide":45} / {"pdf_page":123} / {"year":2023,"qno":47,"qtype":"comp"}
    low_text BOOLEAN DEFAULT FALSE,
    char_count INT NOT NULL,
    metadata JSONB DEFAULT '{}',             -- has_formula / ocr / continuation_of / qtype ...
    answer TEXT,                             -- 仅 408：答案，不进入检索
    analysis TEXT,                           -- 仅 408：解析，不进入检索
    PRIMARY KEY (document_id, unit_type, ordinal)
);

CREATE TABLE exp_netqa_chunks (
    id VARCHAR(96) PRIMARY KEY,             -- {document_id}:{unit_type}:{ordinal}:{seq}
    document_id VARCHAR(36) NOT NULL REFERENCES exp_netqa_documents(id) ON DELETE CASCADE,
    unit_type VARCHAR(16) NOT NULL,
    unit_ordinal INT NOT NULL,
    seq INT NOT NULL,
    unit_title VARCHAR(255),
    section_path VARCHAR(255),
    locator JSONB NOT NULL DEFAULT '{}',     -- 反规范化副本，供检索/证据直接读取
    context_header VARCHAR(512),
    content TEXT NOT NULL,
    token_count INT NOT NULL,
    unit_char_start INT NOT NULL,
    unit_char_end INT NOT NULL,
    content_hash CHAR(64) NOT NULL,
    embedding vector(768),
    low_text BOOLEAN DEFAULT FALSE,
    duplicate_of VARCHAR(96),
    subsumed_by VARCHAR(96),
    chunking_policy VARCHAR(32) NOT NULL,
    metadata JSONB DEFAULT '{}',
    UNIQUE (document_id, unit_type, unit_ordinal, seq)
);

CREATE INDEX ix_exp_netqa_chunks_unit
    ON exp_netqa_chunks(document_id, unit_type, unit_ordinal);
CREATE INDEX ix_exp_netqa_chunks_hash ON exp_netqa_chunks(content_hash);
CREATE INDEX ix_exp_netqa_chunks_embedding
    ON exp_netqa_chunks USING hnsw (embedding vector_cosine_ops)
    WHERE low_text = FALSE
      AND duplicate_of IS NULL
      AND subsumed_by IS NULL
      AND embedding IS NOT NULL;
```

实验专用检索函数放 `backend/app/experimental/netqa/retrieval.py`：

```python
class NetqaVectorStore:
    async def search(self, query: str, top_k: int = 5, doc_ids=None):
        qvec = await embedder.embed_query(query)
        # 只查 exp_netqa_chunks，带 low_text/duplicate/subsumed 过滤
        ...
```

主 `pgvector_store.search()` 签名不动。

**目的**：2,600 行级别用 HNSW 足够；部分索引只包含可检索块；实验检索与主检索解耦。

### 4.9 P1：修 `chunk_overlap` 空操作

`backend/app/core/chunking_pipeline.py:162-164` 改为：

```python
if "chunk_overlap" in extra and method == "fixed":
    out["chunk_overlap"] = int(extra["chunk_overlap"])
```

**目的**：让 API/前端传入的重叠参数真正生效；默认值不变，主链路行为不变。

### 4.10 P1：低文本页保留

- `chunk_document` 不再直接丢弃 `<10` 字页；实验分块器为每个空/低文本单元产出一条 `low_text=true` 记录，`embedding = NULL`。
- 图片页标题仍进入 `exp_netqa_units`，供本体做概念链接；不进入向量检索。
- 后续可选 OCR：`scripts/ocr_low_text_slides.py`，先标记后处理。

**目的**：15 张页不再静默消失；单元覆盖可审计；不污染检索。

---

## 5. 检索：top_k=5 + 相邻页窗口扩展

### 5.1 拍板结论

选 **方案 2：`top_k=5` + 同 `section_path` 的相邻单元扩展**，不把 `top_k` 拉到 8–10。

- `slide / page / section`：连续语篇，允许 `ordinal ± 1`；
- `question`：离散题目，**固定 window = 0**；
- 综合题（`qtype=comp`）不靠邻题补上下文，而是在题内用「共享题干背景」作为每个子块的前缀。

理由：课件与教材的知识点天然跨连续 2–3 页（定义页 → 图示页 → 总结页），单页中位约 118 字不足以支撑 CQ；而 408 第 35 题与第 34/36 题在知识点上互不连续，邻题扩展只会引入噪声。

### 5.2 冻结规则（写入 `chunk_config.yaml`）

```yaml
retrieval:
  top_k: 5
  window_expansion:
    enabled: true
    radius: 1
    unit_types: [slide, page, section]   # question 不扩展
    question_window: 0
    same_section_only: true
    fallback_same_document: true
    max_tokens: 1500
    exclude_low_text: true
    exclude_duplicate: true
    exclude_subsumed: true
  order: ordinal_asc
```

### 5.3 行为

1. 先按向量检索得到 top_k 命中；
2. 命中 `unit_type in (slide, page, section)` 时，取同 `section_path` 的 `ordinal ± 1` 单元；
3. 命中 `unit_type=question` 时不做邻题扩展；综合题只在题内拼接「共享题干背景 + 当前小问」；
4. 按 `unit_ordinal` 升序拼接，按 `content_hash` 去重；
5. 超过 1,500 token 时从最远单元开始截断；
6. 低文本、重复、被包含单元不参与扩展；
7. 若命中的 `section_path` 为空，退化为「同文档相邻单元」，不跨文档；
8. M0–M5 全组使用同一规则，消融只改变检索/增强，不改变上下文组装。

**目的**：在不牺牲 top_k 精度的前提下补足上下文；规则冻结，避免实验间口径漂移。

---

## 6. 文件与改动面

### 6.1 修改（共享底座）

- `backend/app/core/document_parser.py`：`PPTXParser` 递归组合形状、视觉排序、表格 Markdown、标题/章节/`low_text`；加单测。
- `backend/app/core/chunking_pipeline.py`：`_chunker_kwargs` 传递 `chunk_overlap`（P1，独立 bug fix）。

### 6.2 新增（实验竖井）

- `backend/app/experimental/netqa/chunking.py`：`PageAwareChunker`（span 切片、换行优先、token 上限、单元内重叠、单元内坐标）。
- `backend/app/experimental/netqa/ingest.py`：解析 → 切块 → 向量化 → 写 `exp_` 表；负责 `duplicate_of / subsumed_by` 标记。
- `backend/app/experimental/netqa/retrieval.py`：`NetqaVectorStore.search()` + 按 `unit_type` 决定的窗口扩展。
- `backend/app/experimental/netqa/models.py`：`ExpNetqaDocument / ExpNetqaUnit / ExpNetqaChunk`。
- `backend/alembic/versions/xxxx_exp_netqa.py`：三张表 + HNSW 部分索引。
- `backend/tests/test_netqa_chunking.py`：视觉顺序、表格、span 坐标、重叠、token 上限、重复/子集页、扩展窗口。
- `graduation-design/netqa_corpus/chunk_config.yaml`：策略、tokenizer、检索规则、语料哈希。

### 6.3 不改

- `pgvector_store.search()` 签名与主检索逻辑；
- `document_chunks` 的读写；
- `FixedChunker` 默认参数（500/50/100）；
- PDF/DOCX 的自适应链选择；
- 前端上传与预览接口（除 overlap 参数修复外）。

---

## 7. 验收标准（v3）

| # | 检查 | 通过标准 |
|---|---|---|
| 1 | 组合形状文本恢复 | raw 口径：第 04 章 ≥ 73,000 字、9 章 ≥ 315,000 字；cleaned 入库口径：第 04 章 ≥ 67,000 字、9 章 ≥ 285,000 字 |
| 2 | 中文恢复 | raw ≥ 148,000 字；cleaned ≥ 148,000 字（实测 148,240） |
| 3 | 单元全覆盖（PPTX） | `COUNT(DISTINCT (document_id, unit_type, unit_ordinal)) = 1,668`（`unit_type='slide'`）；总块数 `>= 1,668`；每单元至少一条记录（含 low_text） |
| 4 | token 上限 | 所有块 `token_count <= embedder.max_seq_length`；当前 text2vec 为 128（含特殊 token） |
| 5 | 不跨单元 | 每个块只属于一个 `(unit_type, unit_ordinal)`，无 `pages=[...]` |
| 6 | 坐标回查 | 对每个块：`source_unit_text[unit_char_start:unit_char_end] == content` |
| 7 | 重叠真实存在 | 相邻块按 token 计重叠约 50；单元内无模糊去重 |
| 8 | 重复/子集单元 | `duplicate_of` / `subsumed_by` 记录 `embedding IS NULL` |
| 9 | 检索过滤 | `NetqaVectorStore.search()` 的 SQL 含 `low_text/duplicate/subsumed` 过滤；`EXPLAIN` 使用 HNSW 索引 |
| 10 | 窗口扩展 | `slide/page/section` 同 section ±1；`question` window = 0；按 ordinal 升序；去重；≤1,500 token |
| 11 | 隔离 | 只写 `exp_` 表；`document_chunks` 行数不变 |
| 12 | 确定性 | 同一输入两次运行，`chunks.jsonl` 哈希一致 |
| 13 | 回归 | 主系统测试全绿；`search()` 签名未变 |
| 14 | 408 答案隔离 | 对含答案/解析的查询，命中数 = 0；答案字段不在 `exp_netqa_chunks.content` 中 |
| 15 | 综合题上下文 | 第 47 题等 `qtype=comp` 的每个子块都带「共享题干背景」前缀；子问间不丢拓扑/表格背景 |
| 16 | PDF 跨页缝合 | 页末残句/断表由 ±1 页扩展或下一页首段前缀补齐；各页 locator 仍独立可回查 |

> 验收 #3 不再是 `chunks + low_text = 1,668`：一个单元可能切成多块，总数必然 ≥ 单元数；正确口径是「单元全覆盖 + 总块数下限」。多格式时按 `unit_type` 分别验收：PPTX 对 `slide`，PDF 对 `page`，408 对 `question`。

---

## 8. 实施顺序与估时

1. **解析器修复 + 单测**：1 天。先量第 04 章字符数，确认 ≥73k；检查并排文本顺序与表格 Markdown。
2. **`PageAwareChunker` + 单测**：1–1.5 天。先跑第 04 章，检查 span 坐标、token 上限、单元内重叠。
3. **`exp_` 三表与迁移 + HNSW 部分索引**：0.5 天。
4. **摄入通道 + 重复/子集单元标记**：1 天。
5. **`NetqaVectorStore.search()` + 窗口扩展**：0.5–1 天。
6. **9 章全量试跑 + 验收报告 + 冻结哈希**：1 天。
7. 之后才进入 20 CQ、Schema、词表与金标子图。

---

## 9. v2 修订对照（对应 7 项评审意见）

| # | v1 问题 | v2 修正 | 落在本文 |
|---|---|---|---|
| 1 | 组合形状按 XML 顺序、表格换行拼接 | 视觉坐标行聚类排序；表格 Markdown 行 | §4.2 |
| 2 | 拼接 + `find()`；页内去重叠与滑窗矛盾 | 原文 span 切片；保留 50 token 重叠；取消页内去重 | §4.3 |
| 3 | 仅对裸正文编码 | `section_path \| slide_title` 注入 embedding；content 仍纯正文 | §4.5 |
| 4 | 断句规则不适配图表文本 | 换行 > 句末标点 > 逗号/空格 > 硬切；token 含特殊符 | §4.3 / §4.4 |
| 5 | `duplicate_of` 未定义是否建向量 | `duplicate_of` / `subsumed_by` 一律 `embedding = NULL`；检索过滤 | §4.6 |
| 6 | 验收 #3 公式必挂 | 改为单元全覆盖 + 总块数下限 | §7 |
| 7 | §5.1 待拍板 | 拍板 `top_k=5` + 同章节 ±1 页扩展；新增 `NetqaVectorStore.search()` + HNSW 部分索引 | §5 / §4.8 |

---

## 10. 复现命令

改造前基线（当前代码）：

```bash
cd backend
PYTHONPATH=. python3 - <<'PY'
import asyncio, glob, os, statistics
from app.core.document_parser import PPTXParser
from app.core.chunker import FixedChunker, deduplicate_chunks

for f in sorted(glob.glob("../graduation-design/netqa_corpus/02-课件/*.pptx")):
    pages = asyncio.run(PPTXParser().extract_pages(f))
    raw = asyncio.run(
        FixedChunker(chunk_size=500, chunk_overlap=50, min_chunk_size=100)
        .chunk_document(pages, source_name=os.path.basename(f))
    )
    ded = deduplicate_chunks(raw, 0.85)
    lens = [len(x["text"]) for x in ded]
    print(os.path.basename(f), len(pages), len(raw), len(ded),
          statistics.median(lens) if lens else 0, max(lens) if lens else 0)
PY
```

改造后验收（`PageAwareChunker` 落地后替换第一段）：

```sql
-- 单元全覆盖（PPTX：slide）
SELECT COUNT(*) FROM (
  SELECT DISTINCT document_id, unit_type, unit_ordinal
  FROM exp_netqa_chunks
  WHERE unit_type = 'slide'
) t;  -- 期望 1668

-- 总块数下限
SELECT COUNT(*) FROM exp_netqa_chunks;  -- 期望 >= 1668

-- 不可检索块必须无向量
SELECT COUNT(*) FROM exp_netqa_chunks
WHERE (low_text OR duplicate_of IS NOT NULL OR subsumed_by IS NOT NULL)
  AND embedding IS NOT NULL;  -- 期望 0

-- 坐标回查（抽样）
SELECT COUNT(*) FROM exp_netqa_chunks c
JOIN exp_netqa_units u
  ON u.document_id = c.document_id
 AND u.unit_type = c.unit_type
 AND u.ordinal = c.unit_ordinal
WHERE substring(u.text FROM c.unit_char_start + 1 FOR c.unit_char_end - c.unit_char_start) <> c.content;
-- 期望 0
```

---

## 11. 其他格式的切片策略（v3 多格式扩展）

### 11.1 现状：当前落地只覆盖 PPTX

当前验收数字（1,668 页、286,766 cleaned 字、2,623 块）全部是 PPTX 口径，原因是当前中文主库只有 9 份 PPTX：

- PDF 只有一份 Dordal 英文教材，已决定不进主检索库；
- 408 真题尚未入库；
- DOCX/TXT/MD/URL 是产品通用能力，不是本课题主库。

但「只做 PPTX」不能当成最终方案。下面按格式给出边界；**PPTX 是第一个冻结样本，不是全部**。

### 11.2 各格式当前的实际行为（代码事实）

| 格式 | 解析器 | 「页」是什么 | 分块链 | 主要风险 |
|---|---|---|---|---|
| PPTX | `PPTXParser` | 一张幻灯片 | `fixed` 500 字/50 字 | 组合形状漏抽、无标题/章节、坐标全文级 |
| PDF（小文本件，≤30 页） | Docling → Markdown | 30k 字以内为 1 页；超过则按 `##/###` + 8k 字切伪页 | `hierarchical/semantic/fixed` | 伪页 ≠ 真实页码；表格/公式；页眉页脚 |
| PDF（大文本件，>30 页） | PyMuPDF → 拼接全文 | 同上，8k 字伪页 | 同上 | **真实页码丢失**；967 页教材会变成几百个伪页 |
| PDF（扫描件） | Docling OCR（<10 页） | 按 OCR 结果分页 | 同上 | ≥10 页直接拒绝，需先转可搜索 PDF |
| DOCX | python-docx | **每 20 段一个伪页**；表格追加到所有段落之后 | `hierarchical/semantic/fixed` | 伪页、表格位置丢失、无真实页码 |
| TXT/MD/URL | `TextParser` | **每 2,000 字一个伪页** | `hierarchical/fixed` | 无真实页码；标题层级依赖 Markdown |
| 408 真题 | 无专用解析器 | 按页/段，题目边界不保留 | 同上 | 题干/选项/答案/解析会混在一起，答案可能泄漏进检索 |

关键代码事实：

- `PDFParser.LARGE_DOC_THRESHOLD = 30`、`OCR_THRESHOLD = 10`（`document_parser.py:101/104`）。
- 大 PDF 走 `_convert_fallback()`，把每页文本用 `"\n\n"` 拼成一个 Markdown 字符串（`:262`），再由 `_split_markdown_pages()` 按 30k/8k 切伪页（`:286-338`）。
- `extract_pages()` 只有在「解析结果只有 1 页且 metadata 页数 >1」时才用 PyMuPDF 按真实页重排（`:460-480`）；大 PDF 已经产生多个伪页，不会触发这条修复。
- `DOCXParser` 每 20 段合成一个 page（`:521-526`），表格在所有段落之后单独追加成 page（`:534-543`）。
- `TextParser.CHARS_PER_PAGE = 2000`（`:636`）。

### 11.3 统一的 SourceUnit 契约

不要为每种格式写四套分块器。先定义统一的「源单元」，解析器只负责把文件变成 `SourceUnit`，分块器只认这个契约：

```python
@dataclass
class SourceUnit:
    doc_id: str
    unit_type: str          # slide | page | section | question
    ordinal: int            # 幻灯片号 / PDF 真实页码 / 章节序号 / 题号（单调递增）
    text: str               # 最终规范化文本：完成页眉页脚剔除、几何排序、表格转 MD 后的唯一基准
    title: str              # 幻灯片标题 / 章节标题 / 题干首行或共享背景摘要
    section_path: str       # 第 4 章 / 4.2 路由选择
    locator: dict           # {"slide":45} / {"pdf_page":123} / {"year":2023,"qno":47,"qtype":"comp"}
    low_text: bool
    order: int              # 同一单元内的视觉顺序
    answer: str | None = None      # 仅 408：不进 content / 不建向量
    analysis: str | None = None    # 仅 408：不进 content / 不建向量
```

分块器统一为 `PageAwareChunker`，按 `unit_type` 决定切分粒度；其余不变量（span 切片、模型 token 上限、单元内重叠、breadcrumb 注入、去重、HNSW 过滤）全部复用。

**`source_unit_text` 的定义**：它是完成页眉页脚剔除、几何排序、表格转 Markdown、Docling 表格/公式替换之后的**最终规范化文本**，一旦交给分块器就不再改写。分块器只在这个最终文本上计算 span，因此 `source_unit_text[start:end] == content` 恒成立。Docling 的补充结果必须在入库前合并完，不能等切完块再回填表格。

### 11.4 各格式的适配策略

#### PDF 教材（谢希仁第 8 版，若补）

- **真实页码优先**：用 PyMuPDF 逐页提取作为 canonical text；Docling 只用来补表格/公式/OCR，并把结果映射回真实页码。不要用 8k 字伪页做证据坐标。
- `unit_type=page`、`locator={"pdf_page": N}`、`section_path` 从目录/标题解析。
- 表格转 Markdown；公式标记 `has_formula=true`；扫描页标记 `ocr=true`。
- **跨页断句/断表**：保持每页文本纯净、不跨页合并，各页 locator 独立。页末无句末标点或表格未完时，在下页 `metadata` 记 `continuation_of=上一页`；检索命中后用 §5 的 `±1 page` 窗口自动缝合。若窗口扩展被关闭，生成阶段需显式补上 `continuation_of` 的页末残段。
- 模型 token 上限（当前 128）、单元内重叠、单元内坐标，与 PPTX 同一套不变量。
- 英语 PDF（Dordal）仍不进主索引；只作为 `canonical_name` 对照。

#### DOCX（408 若为 Word）

- 不再每 20 段切伪页，改为按标题层级切 `section`；表格保留在原位置，不追加到文末。
- `unit_type=section`、`locator={"section_path": ..., "paragraph_range": [start, end]}`。
- 没有真实页码就不要假装有；需要页码时先转 PDF。
- 章节内再按模型 token 上限（当前 128）切，保留段内坐标。

#### 408 真题（PDF 或 DOCX）

这是**题型单元**，不是页单元；必须区分单选与综合：

- **单选（约 33–40 题）**：`qtype=mcq`。题干 + A/B/C/D 选项为一个 `SourceUnit`；`locator={"year":2023,"qno":35,"qtype":"mcq"}`。
- **综合应用题（第 47 题）**：`qtype=comp`。把「共享网络拓扑/表格背景 + 全部小问」作为**一个** `SourceUnit`，不能按 (1)(2)(3) 拆成互不相干的题；`locator={"year":2023,"qno":47,"qtype":"comp"}`。
- **题号单调约束**：题号切分不能只看 `^\s*(\d{1,3})[.、]`。新题号必须满足 `curr_qno == prev_qno + 1` 或落在该年份合法题号区间，且后面确实跟选择题选项/小问；题干内部的 `1. 主机 H1...`、IP 地址折行、列表编号不得触发切题。
- **长题切分**：单题超过模型 token 上限（当前 128）时在题内切，不跨题；同一题的所有 chunk 共享 `unit_type=question, unit_ordinal=qno`，只是 `seq` 不同。综合题的每个子块都必须前缀「共享题干背景」，避免第 (2)(3) 问丢失拓扑/IP 分配表/路由表。
- **答案隔离**：`answer` / `analysis` 只存独立字段，绝不进入 `content` 或向量索引；否则子集 B/C 的查询会直接召回自己的答案。
- 408 题库存独立表/独立索引，不与教材/课件切片混排；评测时按 `source_type=exam` 过滤。

#### TXT / MD / URL

- 按 Markdown 标题切 `section`；没有标题时按 2,000 字回退。
- 属于产品通用路径，不进本课题主库；不参与 Net-Eval 主实验。

### 11.5 跨格式统一的不变量

1. **不跨单元合并**：slide/page/section/question 各自为界。
2. **坐标可回查**：`content = source_unit_text[start:end]`，locator + 单元内偏移。
3. **向量化注入 breadcrumb**：`section_path | title + "\n" + content`。
4. **重复/子集不建向量**：`duplicate_of` / `subsumed_by` 一律 `embedding = NULL`。
5. **每格式独立验收**：不能拿 PPTX 的 1,668 页去验收 PDF。
6. **语料清单统一**：`manifest.csv` 记录 `format / parser / unit_type / locator / hash`。
7. **按单元类型决定上下文扩展**：`±1` 邻接扩展只对连续语篇（`slide/page/section`）生效；`question` 固定 `window = 0`；综合大题通过题内「共享题干前缀」补齐上下文。
8. **答案/解析不进检索内容**：408 的 `answer` / `analysis` 只存元数据字段，`content` 只含题干+选项，保证答案泄漏查询命中数为 0。

### 11.6 格式级验收补充

| 格式 | 额外验收 |
|---|---|
| PDF 教材 | 真实页码覆盖率 100%（每个 chunk 的 `pdf_page` 能在原 PDF 找到）；伪页数 = 0；表格块可回查；OCR 页有标记；跨页残句/断表有 `continuation_of`，±1 页窗口能缝合 |
| DOCX | 章节覆盖率 100%；表格位置正确（不再全部堆到文末）；伪 20 段页 = 0 |
| 408 单选 | 题号单调递增；题干 + 4 选项完整；答案/解析不在 `content`；题目数守恒 |
| 408 综合题 | 第 47 题等整题为一个单元；每个子块都带共享题干背景；拓扑/IP 表/路由表不丢；子问数守恒 |
| TXT/MD/URL | 标题层级完整；无标题时回退可追溯 |

### 11.7 落地顺序建议

1. **先冻结 PPTX v1**（当前 9 份，2,623 块），作为第一个可复现样本。
2. **补 PDF 教材适配**：真实页码 + 章节路径 + 表格/公式，出 `netqa_v2`。
3. **408 题库存独立索引**：题型切分 + 答案隔离，先做 60 题降级版。
4. DOCX/TXT/URL 只在产品侧需要时补，不阻塞毕设主实验。

### 11.8 v3 跨模块咬合修正（5 项）

| # | v2 潜在冲突 | v3 修正 | 落点 |
|---|---|---|---|
| 1 | `exp_netqa_chunks` 字段是 PPTX 视角（`page/slide_title/page_char_*`） | 统一为 `unit_type/unit_ordinal/unit_title/unit_char_*`，并加 `locator JSONB` | §4.7 / §4.8 |
| 2 | `±1` 扩展无差别作用于所有 `unit_type` | 仅 `slide/page/section` 生效；`question` 固定 `window=0`；综合题用共享题干前缀 | §5.1 / §5.2 / §11.5 |
| 3 | 408 题号正则会在题干内部误切，综合题拆开丢背景 | 区分 `mcq/comp`；题号单调约束；综合题整题一个单元，子块带共享背景 | §11.4 |
| 4 | PDF 物理分页会切断句子/表格 | 保持 page 不合并，记 `continuation_of`，用 ±1 页窗口缝合 | §11.4 / §11.6 |
| 5 | PyMuPDF + Docling 混用后 `source_unit_text` 偏移漂移 | 明确 `SourceUnit.text` 是最终规范化文本，Docling 结果入库前合并完 | §11.3 |

## 12. 一句话

v3 的核心不是再改一次分块器，而是把「顺序、坐标、语义、过滤、扩展、验收」六件事钉死：**视觉顺序决定文本怎么排，span 切片保证坐标可回查，breadcrumb 进入向量，重复/子集单元不建向量，±1 扩展按单元类型开关，验收按单元覆盖计数**。这几件在冻结 `chunks.jsonl` 之前定完，后面的本体与消融才有可信底座。

多格式也不是再写四套分块器：PDF/DOCX/408 共用同一个 `SourceUnit` 契约，差别只在解析适配与单元类型；PPTX 是第一个冻结样本，不是整个语料策略的终点。

落地的第一优先级仍然是 PPTX：先修解析器（视觉顺序 + 表格 Markdown + 组合形状），再用 `PageAwareChunker` 出第一版 span 切片；PDF 与 408 的适配在 `netqa_v1` 冻结后按 §11.7 推进。

---

## 13. 执行结果（2026-10-25，PPTX v1 已落地）

### 13.1 已实现文件

| 文件 | 内容 |
|---|---|
| `backend/app/core/pptx_extract.py` | 递归组合形状、绝对包围盒、行聚类视觉排序、表格 Markdown、标题/章节、图片清单、OCR 注入 |
| `backend/app/core/document_parser.py` | `PPTXParser` 增加 `settings.pptx_parser_v2` 分支，默认关闭 |
| `backend/app/core/chunking_pipeline.py` | 修复 `chunk_overlap` 对 fixed 分块器的空操作（P1） |
| `backend/app/config.py` | 新增 `pptx_parser_v2`、`experimental_netqa_enabled` |
| `backend/app/core/embedder.py` | 新增 `count_tokens()` / `max_seq_length` |
| `backend/app/experimental/netqa/ocr.py` | macOS Vision OCR、图片哈希缓存、置信度/相关性过滤 |
| `backend/app/experimental/netqa/chunking.py` | `PageAwareChunker`、span 断句、单元内重叠、精确/子集去重 |
| `backend/app/experimental/netqa/models.py` | `exp_netqa_documents / units / chunks` |
| `backend/app/experimental/netqa/retrieval.py` | `NetqaVectorStore.search()` + 按 `unit_type` 窗口扩展 |
| `backend/alembic/versions/a3b4c5d6e7f8_exp_netqa.py` | 三表 + HNSW 部分索引 |
| `backend/scripts/netqa_ingest.py` | 语料摄入、OCR、JSONL/CSV/YAML 产物、可选 DB 写入 |
| `backend/tests/test_netqa_*.py` | 抽取器、chunker、OCR 共 7 个用例 |

### 13.2 实测数字

- 语料：9 份 PPTX，**1,668 个 slide unit**。
- 切片：**2,623 块**；`max_tokens = 128`（text2vec-base-chinese 的真实窗口，**不是 512**），`overlap = 16`。
- 长度：块字符中位 **118**，p95 220，最大 469；token 中位 96，最大 **128**。
- 坐标：`source_unit_text[start:end] == content` 失败 **0**；超 token 失败 **0**。
- 去重：精确重复 **120** 块；动画子集 **17** 块；两者均 `embedding = NULL`。
- 低文本：unit 级 **11**（native 低文本 16）；块级 `low_text` **17**（含 tiny 块）。
- OCR：尝试 **6 页 / 6 张图**，实际保留文本 **3 页**（p157 PING、p159 tracert、p8 三网融合），OCR 字符 **545**；其余被置信度/相关性过滤。
- 字符：cleaned **286,766**（CJK **148,240**）；第 04 章 cleaned **67,445**（raw 递归口径 73,637，差额来自页眉/页码/重复行清理）。
- DB：9 documents / 1,668 units / 2,623 chunks / **2,474 embedded**。
- HNSW：`EXPLAIN` 确认使用 `ix_exp_netqa_chunks_embedding`（Index Scan）。
- 产物哈希：`chunks.jsonl` = `239acd6f80baab35299c2220c61115a27639c7ac44c7c15036af59477fc3af87`。

产物目录：`graduation-design/netqa_corpus/_derived/netqa_v1/`（`manifest.csv`、`units.jsonl`、`chunks.jsonl`、`stats.json`、`chunk_config.yaml`）。

### 13.3 检索抽检

| 查询 | Top 命中 |
|---|---|
| 用 PING 测试主机连通性 | p156 ICMP 应用举例、p264 双协议栈、p157 PING 应用举例（OCR） |
| TCP 三次握手为什么需要三次 | p221 TCP 连接建立、p222 三报文握手、p218 运输连接三阶段 |
| 虚电路与数据报服务的区别 | p6 虚电路是逻辑连接、p10 虚电路/数据报对比表（表格 chunk） |

### 13.4 已知边界

1. **本轮只落地 PPTX**。PDF 教材、DOCX、408 真题仍按 §11 的设计待实现；408 的答案隔离与综合题共享题干尚未写代码。
2. OCR 只覆盖 native text < 60 的 raster 图；WMF/EMF 矢量图跳过（其标签多已在原生文本框里）。p5/p6/p16 三页尝试后过滤为 0 字，属预期。
3. 17 个 tiny 块（章节封面/短标题）不建向量；120 个重复块与 17 个动画子集块不建向量。
4. 视觉顺序与表格 Markdown 已用单测覆盖，但仍建议人工抽检 20 个 chunk 与幻灯片对照，尤其是并排协议栈图。

### 13.5 OCR 评审修复（2026-10-25）

两轮 OCR 共 11 条（2 medium / 9 low，无 critical/high）；已修复其中可落地项：

| 来源 | 修复 |
|---|---|
| `pptx_extract.py` | `min_confidence` 真正过滤低置信度 OCR；`chapter_no` 改为每页解析、失败回退上一页；`creator` 改用 `last_modified_by`；复用同一个 `Presentation`；`NATIVE_LOW_TEXT_CHARS/LOW_TEXT_CHARS` 提为命名常量 |
| `models.py` | 显式声明复合索引、hash 索引、HNSW 部分索引；删除与主键重复的 UniqueConstraint；`JSONB` 用 `with_variant(JSON, "sqlite")` 兼容测试；`_Vector` 增加 `load_dialect_impl`/`_PgVector`，`create_all` 现在渲染 `vector(768)` 而不是 `VARCHAR` |
| `db/bootstrap.py` | `experimental_netqa_enabled` 打开时在 `create_all` 前注册 exp models；已版本化库也会补建缺失的 exp 表 |
| 迁移 `b4c5d6e7f8a9` | `CHAR(64)` → `VARCHAR(64)`；约束名统一为 `uq_exp_netqa_chunks_unit_seq`；删除 units 冗余 unique |
| `netqa_ingest.py` | documents/units/chunks 改为单事务写入，失败整体回滚；`.pptx` 改用 `rglob` + `suffix.lower()`；`VisionOCR` 只构造一次；删除未使用导入 |
| `ocr.py` | 缓存键包含 revision + languages；错误结果不再缓存 |

验证：`ruff` 全绿、`mypy` 新增/修改模块 0 错误、全量后端 **914 passed**；重跑摄入后 `chunks.jsonl` 哈希仍为 `239acd6f...`，DB 仍为 9 docs / 1,668 units / 2,623 chunks / 2,474 embedded。

未消项：`chunking.py`、`ocr.py`、`retrieval.py` 的 OCR 三轮均超时，未获得 LLM 评审意见；目前依赖单测、坐标不变量、HNSW `EXPLAIN` 与三组检索抽检。

### 13.6 三文件单文件评审修复（2026-10-25）

`chunking.py` / `ocr.py` / `retrieval.py` 改为单文件 + `OCR_LLM_TIMEOUT=1200` 后全部跑完，合计 14 条（1 high、5 medium、8 low）。处理如下：

| 文件 | 修复 |
|---|---|
| `chunking.py` | 删除未使用的 `_TOKEN_RE`；`min_chars` 默认 20 并真正用于 tiny 判定；删除两个不可达分支；每个 chunk 统一初始化 `embedding=None`；`max_seq_length<=0` 时 `max(1, ...)` 夹紧 |
| `ocr.py` | `_prepare()` 的 `img.save()` 失败时删除临时文件后重抛；`min_width` 改为 `upscale_width`（默认 1000）并真正使用 |
| `retrieval.py` | token 预算改为 `break` 保持页序连续（第一条 hit 豁免并在注释说明）；排序键加入 `document_id/unit_type`；`same_section_only` 改用 `section_path IS NOT DISTINCT FROM :sp`；`is_hit/score` 从 `hit_scores` 集合统一判定；docstring 补 `tokens` |

**未采纳的 high**：OCR 声称 `VNRequestTextRecognitionLevelFast == 0 / Accurate == 1`，建议把 `setRecognitionLevel_(0)` 改为 1。实测 PyObjC 常量为 `Accurate=0`、`Fast=1`，当前代码正确；改为 1 会降级为 fast，故不采纳。

验证：`ruff` 全绿、`mypy` 9 个模块 0 错误、全量后端 **914 passed**；重跑摄入后 `chunks.jsonl` 哈希仍为 `239acd6f...`，三组检索抽检的 hit 标记、排序、token 预算均通过。


### 13.7 抽检修复与 v2 重跑（2026-10-26）

20 块抽检发现两个 P0（详见 `09-CHUNK-SPOT-CHECK.md`），已修复并重跑为 `netqa_v2`：

| 问题 | 修复 | 复核 |
|---|---|---|
| 1–3 位纯数字标签被当页码丢弃（至少 1,874 个形状 / 161 页） | `_clean_lines()` 不再按“纯数字”丢行；只在收集 item 时按位置丢弃底部 10% 的页脚数字 | 1,874 个数字标签全部保留；编码比特串、协议栈层号、TCP 窗口编号、交换机接口号回归 |
| 表格按行切开：表头/数据分离、行重复 | `PageAwareChunker` 增加表格块识别：表头+分隔行+数据行成块；超限时按行分组、行不重叠；表头写入 `metadata.table_header`，每块都带；空数据表只保留表头文本 | 92 个表格 chunk：header-only 0、以 `| ---` 开头 0、缺表头 0；chunk 重叠重复行 0；剩余 2 个 unit 的重复行来自源 PPTX 动画帧（其中完全相同块已被 `duplicate_of` 去重） |
| 表格 chunk 的生成上下文缺列名 | `netqa_ingest.py` 把 `table_header` 追加进 `context_header`；`retrieval._context_text()` 对不含表头的行块前置表头 | 802.11 表命中时上下文为“表头 + 行”；`test_netqa_retrieval.py` 覆盖 |

v2 实测：**2,662 chunks / 2,485 embedded**；`coordinate_invariant_failures=0`、`max_token_failures=0`；`chunks_sha256 = 93152c7f2a38f4e09e9843363e1cffbfd926ecfc18a7a9a246138e6aa76d218a`。
未修项（v2 时点）：P0-3 与 P1-4/P1-5 已在 v3 修复，见 §13.8；仅剩 P2。


### 13.8 抽检 P0-3/P1 修复与 v3 重跑（2026-10-26）

在 v2 基础上继续修复抽检剩下的三个问题：

| 问题 | 修复 | 复核 |
|---|---|---|
| tracert 12 跳缺失、PING 缺超时/Min/Max | ① OCR 缓存键加入版本与参数，淘汰旧缓存；② `_ocr_relevant` 增加终端行特征（`ms`/IP/`Trace complete`/`Reply from`/`hops`）；③ 对两张终端截图增加按图片 sha256 的人工转写覆盖（`_derived/ocr_overrides.json`），并标记 `manual-override` 来源；④ trusted 覆盖保留重复行 | PING 3 条 Reply + `Request timed out.` + Min/Max 齐全；tracert 12 跳 + `Trace complete.` 齐全；OCR 字符 545 → **1,077** |
| 私有区字符（τ/μ/−/+ 等） | 增加 PUA→Unicode 映射（只映射确定语义的数学符号；装饰箭头映射 `→` 或删除；Kerberos 等图的歧义步骤符号直接删除，不误映射成希腊字母） | units/chunks 含 PUA：**0**；`2τ − δ`、`≤ MTU`、`Y = EK(X)` 恢复 |
| 三列协议栈按行交叉、TCP 标志拆字 | ① 只在“3–4 列、每列有对齐短表头、列高重叠”时按列排序，表格式布局（子网掩码图、交换机图）回退按行；② 同一形状内竖排单字母合并 | p123/p3 变为“OSI 列 → TCP/IP 列 → 五层列”；p114/p136 保持按行；`URG/ACK/PSH/RST/SYN/FIN` 恢复为 6 个词 |

v3 实测：**2,661 chunks / 2,489 embedded**；`coordinate_invariant_failures=0`、`max_token_failures=0`；`chunks_sha256 = 58f1da57564e3c34edf1dd5d9f1c7b60c773ada526c7b5a5d1ea89b4ccde0012`。
人工转写文件：`graduation-design/netqa_corpus/_derived/ocr_overrides.json`（按图片 sha256 键控；重跑时自动加载）。未修项只剩 P2（目录页/连续空格）。


### 13.9 OCR 代码评审跟进（2026-10-26）

`open-code-review` 扫了 5 个 NetQA 代码文件，报 4 条（2 medium / 2 low，无 critical/high）：

| 级别 | 问题 | 修复 |
|---|---|---|
| medium | `_make_chunk` 对表格行也套 `len<20 → low_text`，短行会被跳过向量与检索 | `_make_chunk` 增加 `low_text` 覆盖参数；`_table_chunks` 一律传 `low_text=bool(unit.low_text)`，表格行只继承 unit 级判定 |
| medium | 去重只用 `sha256(content)`，不同表头下的相同行会被误判 duplicate | 表格 chunk 的去重键改为 `sha256(table_header + "\n" + content)`；同表头动画重复仍去重，不同表头相同行保留 |
| low | `_TableBlock.header_start/header_end/sep_end` 未使用 | 删除死字段 |
| low | `sep_start` 解包未使用 | 改为 `_` |

复核：`ruff` / `mypy` 全绿，后端 **927 passed**；重新摄入后 `chunks_sha256` 仍为 `58f1da57564e3c34edf1dd5d9f1c7b60c773ada526c7b5a5d1ea89b4ccde0012`，**v3 产物与 DB 不需要重建**（当前语料没有短表格行，也没有不同表头下相同行）。
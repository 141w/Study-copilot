"""Stage 1 阶段一：T-Box 约束下的 LLM 增量候选抽取。

对应新任务书「利用大模型技术自动化构建课程本体」。

设计边界（与纯规则管线互补，不替代）：

* **规则管线**（`ontology.py`）继续负责既有语料的 0-LLM 词表最长匹配与 7 路规则信号，
  M0-M5 检索基线因此保持 100% 确定性可复现；
* **本模块**只处理**增量导入的新文档**（教学大纲、教材小节、在线资源），
  在给定的 5 类实体 + 5 类关系 T-Box 定义与 JSON Schema 约束下，
  让大模型抽取新候选概念与候选关系三元组；
* 抽出的概念经别名表 + 向量相似度与既有概念做**实体对齐**：命中存量概念的
  不新建（只补别名），未命中的才进 `pending` 候选池，等人工终审。

为什么候选一律进 pending 而不是直接 active：本体是论文的核心论据，
自动抽取的结论必须经「原文证据句锚定复判（llm_judge）+ 人工终审」两道关，
否则「大模型自动化构建」会退化成不可信的黑盒产物。
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

#: T-Box 顶层类。A-Box 个体必须落在这 5 类之一（OWL 2 DL 建模要求：
#: 顶层类是 owl:Class，具体知识点是 owl:NamedIndividual）。
CONCEPT_TYPES: tuple[str, ...] = (
    "CONCEPT",
    "ALGORITHM",
    "HARDWARE",
    "DATASTRUCTURE",
    "STATE",
)

#: T-Box 对象属性（关系类型）。
RELATION_TYPES: tuple[str, ...] = (
    "PrerequisiteOf",
    "ContrastsWith",
    "PartOf",
    "ImplementedBy",
    "SolvesProblem",
)

#: 单次抽取的最大 chunk 数（控制 prompt 长度与调用成本）。
MAX_CHUNKS_PER_CALL = 12

#: 概念名长度上下界。过短的无信息量，过长的多是整句误抽。
MIN_CONCEPT_NAME_LEN = 2
MAX_CONCEPT_NAME_LEN = 24


EXTRACTOR_SYSTEM_PROMPT = """你是一名《计算机网络》课程知识工程师，负责在给定教学本体
T-Box 约束下，从课程资料中抽取候选概念与候选关系。

## 实体类别（必须从中归类，不得自造）
- CONCEPT：协议、机制、术语等抽象概念（如 TCP 三次握手、CIDR）
- ALGORITHM：具体算法或计算过程（如 Dijkstra、CRC 计算）
- HARDWARE：物理设备或器件（如 路由器、集线器、网卡）
- DATASTRUCTURE：数据结构或报文格式（如 TCP 首部、转发表）
- STATE：协议状态机中的状态（如 CLOSED、ESTABLISHED）

## 关系类型（必须从中选择，不得自造）
- PrerequisiteOf(source, target)：source 是 target 的先修知识
- ContrastsWith(source, target)：两者常被混淆，需横向辨析
- PartOf(source, target)：source 是 target 的组成部分
- ImplementedBy(source, target)：source 机制由 target 算法实现
- SolvesProblem(source, target)：source 用于解决 target 所描述的异常状态

## 输出要求
只输出 JSON，不要任何解释文字。格式：
{"concepts": [{"name": "...", "type": "CONCEPT", "aliases": ["..."]}],
 "relations": [{"source": "...", "target": "...", "type": "PrerequisiteOf",
               "evidence_quote": "原文中支撑该关系的连续句子"}]}

## 硬约束
1. concepts[].name 必须是资料中真实出现的知识点名称，禁止概括、禁止翻译改写；
2. relations[].source / target 必须能在本次输出的 concepts 或给定已有概念中找到；
3. evidence_quote 必须是原文的连续子串（照抄，不得删改），否则该关系会被判幻觉丢弃；
4. 资料中没有依据的内容不要抽——宁可少抽，不可编造。"""


def _extension_types(
    extensions: dict[str, list[dict[str, Any]]] | None,
) -> tuple[dict[str, str], set[str]]:
    """已审批扩展类名（兼容大写输入）与关系名；不修改核心常量。"""
    classes: dict[str, str] = {}
    relations: set[str] = set()
    for item in (extensions or {}).get("classes") or []:
        name = str(item.get("code_name") or "").strip()
        if name and name != "TeachingEntity" and name.upper() not in CONCEPT_TYPES:
            classes[name] = name
            classes[name.upper()] = name
    for item in (extensions or {}).get("relations") or []:
        name = str(item.get("code_name") or "").strip()
        if name and name not in RELATION_TYPES:
            relations.add(name)
    return classes, relations


def _strip_code_fence(text: str) -> str:
    """剥掉模型偶尔输出的 ```json ... ``` 包裹。"""
    s = (text or "").strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", s, re.DOTALL)
    if m:
        return m.group(1).strip()
    return s


def parse_extractor_response(
    raw: str,
    *,
    extensions: dict[str, list[dict[str, Any]]] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """把模型输出解析成 {concepts: [...], relations: [...]}。

    解析失败或结构不符时返回空结果而不是抛异常——抽取是增强路径，
    不该因为一次模型抽风就让整个入库流程失败。
    """
    try:
        data = json.loads(_strip_code_fence(raw))
    except (ValueError, TypeError):
        logger.warning("extractor response is not valid JSON: %.120s", raw or "")
        return {"concepts": [], "relations": []}
    if not isinstance(data, dict):
        return {"concepts": [], "relations": []}

    extension_classes, extension_relations = _extension_types(extensions)
    concepts: list[dict[str, Any]] = []
    for c in data.get("concepts") or []:
        if not isinstance(c, dict):
            continue
        name = str(c.get("name") or "").strip()
        ctype = str(c.get("type") or "").strip()
        if ctype.upper() in CONCEPT_TYPES:
            ctype = ctype.upper()
        else:
            ctype = extension_classes.get(ctype) or extension_classes.get(ctype.upper(), "")
        if not name or not ctype:
            continue
        if not (MIN_CONCEPT_NAME_LEN <= len(name) <= MAX_CONCEPT_NAME_LEN):
            continue
        aliases = c.get("aliases") or []
        if not isinstance(aliases, list):
            aliases = []
        concepts.append({
            "name": name,
            "type": ctype,
            "aliases": [str(a).strip() for a in aliases if str(a).strip()][:8],
        })

    relations: list[dict[str, Any]] = []
    for r in data.get("relations") or []:
        if not isinstance(r, dict):
            continue
        src_name = str(r.get("source") or "").strip()
        tgt_name = str(r.get("target") or "").strip()
        rtype = str(r.get("type") or "").strip()
        quote = str(r.get("evidence_quote") or "").strip()
        if not src_name or not tgt_name or src_name == tgt_name:
            continue
        if rtype not in RELATION_TYPES and rtype not in extension_relations:
            continue
        # 端点名也要过长度闸：超长的"概念名"多半是整句误抽，
        # 放过去会让本体里出现一个谁也对齐不上的幽灵节点。
        if not (
            MIN_CONCEPT_NAME_LEN <= len(src_name) <= MAX_CONCEPT_NAME_LEN
            and MIN_CONCEPT_NAME_LEN <= len(tgt_name) <= MAX_CONCEPT_NAME_LEN
        ):
            continue
        relations.append({
            "source": src_name,
            "target": tgt_name,
            "type": rtype,
            "evidence_quote": quote,
        })

    return {"concepts": concepts, "relations": relations}


def build_extractor_prompt(
    chunks: list[dict[str, Any]],
    known_concepts: list[dict[str, Any]] | None = None,
    *,
    extensions: dict[str, list[dict[str, Any]]] | None = None,
) -> str:
    """组装 user prompt：待抽取资料 + 既有概念名 + 已审批扩展。"""
    parts: list[str] = []
    extension_classes = (extensions or {}).get("classes") or []
    extension_relations = (extensions or {}).get("relations") or []
    if extension_classes or extension_relations:
        parts.append("【已审批 T-Box 扩展，允许使用；未列出的类型仍不得自造】")
        for item in extension_classes:
            name = str(item.get("code_name") or "").strip()
            if name:
                parts.append(
                    f"- 类 {name}（{item.get('display_name') or name}，"
                    f"父类 {item.get('parent_class') or 'TeachingEntity'}）"
                )
        for item in extension_relations:
            name = str(item.get("code_name") or "").strip()
            if name:
                parts.append(
                    f"- 关系 {name}（{item.get('display_name') or name}，"
                    f"domain={item.get('domain_class')}，range={item.get('range_class')}）"
                )
        parts.append("")
    if known_concepts:
        names = [str(c.get("name") or "") for c in known_concepts if c.get("name")]
        if names:
            parts.append("【已有概念名，关系端点优先使用这些名称】")
            parts.append("、".join(names[:120]))
            parts.append("")
    parts.append("【待抽取的课程资料】")
    for i, c in enumerate(chunks[:MAX_CHUNKS_PER_CALL], 1):
        title = (c.get("unit_title") or "").strip()
        section = (c.get("section_path") or "").strip()
        header = " > ".join(p for p in (section, title) if p)
        body = (c.get("content") or "").strip()
        parts.append(f"--- 片段 {i} {header} ---")
        parts.append(body)
    return "\n".join(parts)


async def extract_candidates_from_chunks(
    llm: Any,
    chunks: list[dict[str, Any]],
    known_concepts: list[dict[str, Any]] | None = None,
    *,
    temperature: float = 0.0,
    extensions: dict[str, list[dict[str, Any]]] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """对一批 chunk 调用 LLM 抽取候选概念与关系。

    temperature 默认 0.0——构建阶段要的是可复现的确定性输出，
    与 G0-G3 生成评测的解码超参冻结是同一理由。
    """
    if not chunks:
        return {"concepts": [], "relations": []}
    messages = [
        {"role": "system", "content": EXTRACTOR_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": build_extractor_prompt(chunks, known_concepts, extensions=extensions),
        },
    ]
    raw = await llm.chat(messages, temperature=temperature)
    return parse_extractor_response(raw, extensions=extensions)


def align_concepts_to_existing(
    extracted: list[dict[str, Any]],
    existing_index: Any,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """把抽出的概念与既有概念做实体对齐。

    Returns:
        (new_concepts, alias_updates)：前者是未命中存量、需新建的候选；
        后者是命中存量概念、只需补别名的更新。

    命中判定用 `existing_index.match(name)`：词表最长匹配能命中，
    说明该知识点已在既有本体里，不重复建，避免同一概念两个 id。
    """
    new_concepts: list[dict[str, Any]] = []
    alias_updates: list[dict[str, Any]] = []
    for c in extracted:
        matched = existing_index.match(c["name"]) if existing_index is not None else {}
        if matched:
            # 取命中次数最多的那个概念作为对齐目标
            cid = max(matched.items(), key=lambda kv: kv[1])[0]
            alias_updates.append({
                "concept_id": cid,
                "new_aliases": [a for a in c["aliases"] if a != c["name"]],
            })
        else:
            new_concepts.append(c)
    return new_concepts, alias_updates

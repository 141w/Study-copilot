"""Stage 2：OWL 2 DL 标准序列化导出。

对应任务书「本体存储：构建好的本体，以 OWL、RDF 等形式文件保存」。

## 建模纪律（计划 §3.3 的核心纠偏）

v2.0 曾把 523 个具体知识点建成 `owl:Class` 再连 `ObjectProperty`——这是
错误的建模：类应该是「概念类别」，不是「概念本身」。正确做法是严格区分
T-Box 与 A-Box：

* **T-Box**（术语公理）：5 个顶层 `owl:Class` + 5 个 `owl:ObjectProperty`，
  携带对称/反对称/传递/值域等公理声明；
* **A-Box**（断言）：523 个知识点建成对应类下的 `owl:NamedIndividual`，
  挂 `rdfs:label` / `skos:altLabel` / `netqa:sectionPath`，关系建成个体间的
  属性断言。

这样建出来的本体才能被 Protégé 打开、被 OWL 推理器正确处理，
也才能在答辩现场通过「图库/本体编辑器核验」这一关。

## 输出

* `ontology.owl`：RDF/XML（Protégé 默认格式，导师最可能用的工具）
* `ontology.ttl`：Turtle（人读友好，diff 友好，适合进 git）

## 不做什么

不在这里跑推理——推理是 `reasoning.py` 的职责（R1–R3）。本模块只做
忠实导出：库里有什么就导出什么，推理边由调用方显式传入并标注来源。
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from rdflib import RDF, RDFS, Graph, Literal, Namespace, URIRef
from rdflib.namespace import OWL, SKOS, XSD

logger = logging.getLogger(__name__)

#: 本体命名空间。前缀 netqa。
NETQA = Namespace("http://study-copilot.org/ontologies/netqa#")

#: T-Box 顶层类：所有教学实体的公共父类。
TOP_CLASS = "TeachingEntity"

#: 5 个互斥子类（A-Box 个体的 concept_type 必须落其中之一）。
CONCEPT_CLASSES: tuple[str, ...] = (
    "Concept",
    "Algorithm",
    "Hardware",
    "DataStructure",
    "State",
)

#: concept_type（DB 里的值）→ OWL 类名。
TYPE_TO_CLASS: dict[str, str] = {
    "CONCEPT": "Concept",
    "ALGORITHM": "Algorithm",
    "HARDWARE": "Hardware",
    "DATASTRUCTURE": "DataStructure",
    "STATE": "State",
}

#: T-Box 对象属性及其公理声明。
#: key = 属性名；value = (domain, range, 公理列表)。
OBJECT_PROPERTIES: dict[str, dict[str, Any]] = {
    "prerequisiteOf": {
        "domain": None,
        "range": None,
        "axioms": [],
        "comment": "源概念是目标概念的先修知识（有向）",
    },
    "strongPrerequisiteOf": {
        "domain": None,
        "range": None,
        "axioms": ["AsymmetricProperty", "IrreflexiveProperty"],
        "comment": "强先修：反对称且非自反（C2 约束的形式化基础）",
    },
    "contrastsWith": {
        "domain": None,
        "range": None,
        "axioms": ["SymmetricProperty", "IrreflexiveProperty"],
        "comment": "易混对比：对称（R1 推理规则的形式化基础）",
    },
    "partOf": {
        "domain": None,
        "range": None,
        "axioms": ["TransitiveProperty"],
        "comment": "组成关系：传递",
    },
    "implementedBy": {
        "domain": None,
        "range": None,
        "axioms": [],
        "comment": "机制由算法实现",
    },
    "solvesProblem": {
        "domain": None,
        "range": "State",
        "axioms": [],
        "comment": "解决异常状态（C1 约束的形式化基础：range 必须是 State）",
    },
}

#: relation_type（DB 值）→ OWL 对象属性名。
RELATION_TO_PROPERTY: dict[str, str] = {
    "PrerequisiteOf": "prerequisiteOf",
    "ContrastsWith": "contrastsWith",
    "PartOf": "partOf",
    "ImplementedBy": "implementedBy",
    "SolvesProblem": "solvesProblem",
}


def _local_id(concept_id: str) -> str:
    """把 DB 概念 id 转成合法的 OWL 个体名。

    DB id 形如 `NET_CON_TCP`，本身就是合法 NCName，直接沿用——
    这样导出的个体名与库内 id 一致，回查时不用查映射表。
    """
    cid = (concept_id or "").strip()
    if not cid:
        return ""
    # 防御：极少数历史 id 可能含非法字符
    return "".join(ch if (ch.isalnum() or ch == "_") else "_" for ch in cid)


def _extension_maps(
    extensions: dict[str, list[dict[str, Any]]] | None,
) -> tuple[dict[str, str], dict[str, str]]:
    """返回扩展类/关系到 OWL 名称的映射；核心类型不可被扩展覆盖。"""
    classes: dict[str, str] = {}
    relations: dict[str, str] = {}
    for item in (extensions or {}).get("classes") or []:
        name = str(item.get("code_name") or "").strip()
        if name and name != TOP_CLASS and name.upper() not in TYPE_TO_CLASS:
            classes[name] = name
            classes[name.upper()] = name
    for item in (extensions or {}).get("relations") or []:
        name = str(item.get("code_name") or "").strip()
        if name and name not in RELATION_TO_PROPERTY and name not in OBJECT_PROPERTIES:
            relations[name] = name
    return classes, relations


def _axiom_uri(axiom: str) -> URIRef | None:
    """公理名 → OWL 词汇 URI。"""
    mapping = {
        "AsymmetricProperty": OWL.AsymmetricProperty,
        "IrreflexiveProperty": OWL.IrreflexiveProperty,
        "ReflexiveProperty": OWL.ReflexiveProperty,
        "SymmetricProperty": OWL.SymmetricProperty,
        "TransitiveProperty": OWL.TransitiveProperty,
        "FunctionalProperty": OWL.FunctionalProperty,
        "InverseFunctionalProperty": OWL.InverseFunctionalProperty,
    }
    return mapping.get(axiom)


def build_tbox(
    graph: Graph,
    *,
    extensions: dict[str, list[dict[str, Any]]] | None = None,
) -> int:
    """往 graph 里写入 T-Box（核心与已审批扩展）。返回写入的三元组数。"""
    before = len(graph)
    extension_classes, extension_relations = _extension_maps(extensions)

    top = NETQA[TOP_CLASS]
    graph.add((top, RDF.type, OWL.Class))
    graph.add((top, RDFS.label, Literal("教学实体", lang="zh")))
    graph.add((top, RDFS.comment, Literal("课程本体的顶层类，所有知识点的公共父类")))

    for cls in CONCEPT_CLASSES:
        c = NETQA[cls]
        graph.add((c, RDF.type, OWL.Class))
        graph.add((c, RDFS.subClassOf, top))
        graph.add((c, RDFS.label, Literal(cls, lang="en")))

    for item in (extensions or {}).get("classes") or []:
        cls = str(item.get("code_name") or "").strip()
        if extension_classes.get(cls) != cls:
            continue
        c = NETQA[cls]
        graph.add((c, RDF.type, OWL.Class))
        graph.add((c, RDFS.subClassOf, NETQA[item.get("parent_class") or TOP_CLASS]))
        graph.add((c, RDFS.label, Literal(item.get("display_name") or cls, lang="zh")))

    for prop, spec in OBJECT_PROPERTIES.items():
        p = NETQA[prop]
        graph.add((p, RDF.type, OWL.ObjectProperty))
        graph.add((p, RDFS.comment, Literal(spec.get("comment") or "")))
        if spec.get("domain"):
            graph.add((p, RDFS.domain, NETQA[spec["domain"]]))
        if spec.get("range"):
            graph.add((p, RDFS.range, NETQA[spec["range"]]))
        for axiom in spec.get("axioms") or []:
            uri = _axiom_uri(axiom)
            if uri is not None:
                graph.add((p, RDF.type, uri))

    for item in (extensions or {}).get("relations") or []:
        prop = str(item.get("code_name") or "").strip()
        if extension_relations.get(prop) != prop:
            continue
        p = NETQA[prop]
        graph.add((p, RDF.type, OWL.ObjectProperty))
        graph.add((p, RDFS.comment, Literal(item.get("display_name") or "")))
        if item.get("domain_class"):
            graph.add((p, RDFS.domain, NETQA[item["domain_class"]]))
        if item.get("range_class"):
            graph.add((p, RDFS.range, NETQA[item["range_class"]]))
        for axiom in item.get("axioms") or []:
            uri = _axiom_uri(axiom)
            if uri is not None:
                graph.add((p, RDF.type, uri))

    # C3：先修与对比不相交（强先修 ∩ 对比 ⊑ ⊥）
    # 用 owl:propertyDisjointWith 表达两个属性互斥
    graph.add(
        (
            NETQA.strongPrerequisiteOf,
            OWL.propertyDisjointWith,
            NETQA.contrastsWith,
        )
    )

    return len(graph) - before


def build_abox(
    graph: Graph,
    concepts: Iterable[dict[str, Any]],
    relations: Iterable[dict[str, Any]],
    *,
    only_active: bool = True,
    extensions: dict[str, list[dict[str, Any]]] | None = None,
) -> dict[str, int]:
    """往 graph 里写入 A-Box（个体断言 + 关系断言）。

    Args:
        concepts: [{id, name, type, aliases, section_path, description}]
        relations: [{source_id, target_id, relation_type, strength,
                    confidence, signal, evidence_chunk_ids, status}]
        only_active: True 只导 active 边（与检索期实际使用的边一致，
           保证「导出的就是检索走的」）；False 连 pending 一起导，
           供人工审核台对照。

    Returns:
        {individuals, skipped_concepts, relations, skipped_relations}
    """
    stats = {"individuals": 0, "skipped_concepts": 0, "relations": 0, "skipped_relations": 0}
    extension_classes, extension_relations = _extension_maps(extensions)
    type_to_class = {**TYPE_TO_CLASS, **extension_classes}
    relation_to_property = {**RELATION_TO_PROPERTY, **extension_relations}
    emitted_ids: set[str] = set()

    for c in concepts:
        cid = _local_id(c.get("id") or "")
        ctype = (c.get("type") or "").strip()
        cls = type_to_class.get(ctype) or type_to_class.get(ctype.upper())
        if not cid or not cls:
            stats["skipped_concepts"] += 1
            logger.warning("skip concept %r (type=%r)", c.get("id"), c.get("type"))
            continue

        ind = NETQA[cid]
        graph.add((ind, RDF.type, NETQA[cls]))
        name = (c.get("name") or "").strip()
        if name:
            graph.add((ind, RDFS.label, Literal(name, lang="zh")))
        for alias in c.get("aliases") or []:
            a = str(alias).strip()
            if a:
                graph.add((ind, SKOS.altLabel, Literal(a, lang="zh")))
        sp = (c.get("section_path") or "").strip()
        if sp:
            graph.add((ind, NETQA.sectionPath, Literal(sp, lang="zh")))
        desc = (c.get("description") or "").strip()
        if desc:
            graph.add((ind, RDFS.comment, Literal(desc[:500], lang="zh")))
        emitted_ids.add(cid)
        stats["individuals"] += 1

    for r in relations:
        if only_active and (r.get("status") or "pending") != "active":
            stats["skipped_relations"] += 1
            continue
        src = _local_id(r.get("source_id") or "")
        tgt = _local_id(r.get("target_id") or "")
        rtype = (r.get("relation_type") or "").strip()
        prop = relation_to_property.get(rtype)
        if not src or not tgt or not prop:
            stats["skipped_relations"] += 1
            logger.warning(
                "skip relation %s->%s (%s)", r.get("source_id"), r.get("target_id"), rtype
            )
            continue
        if src not in emitted_ids or tgt not in emitted_ids:
            # 端点不存在时不能建断言——那会产生悬空引用，Protégé 会报错
            stats["skipped_relations"] += 1
            logger.warning("skip dangling relation %s->%s", src, tgt)
            continue

        s, t = NETQA[src], NETQA[tgt]
        graph.add((s, NETQA[prop], t))

        # 证据与置信度用 owl:Axiom 注解携带，不污染主断言
        conf = r.get("confidence")
        signal = (r.get("signal") or "").strip()
        if conf is not None or signal:
            axiom_node = URIRef(f"{NETQA}axiom_{src}_{prop}_{tgt}")
            graph.add((axiom_node, RDF.type, OWL.Axiom))
            graph.add((axiom_node, OWL.annotatedSource, s))
            graph.add((axiom_node, OWL.annotatedProperty, NETQA[prop]))
            graph.add((axiom_node, OWL.annotatedTarget, t))
            if conf is not None:
                graph.add(
                    (axiom_node, NETQA.confidence, Literal(float(conf), datatype=XSD.double))
                )
            if signal:
                graph.add((axiom_node, NETQA.signal, Literal(signal)))
            evidence = r.get("evidence_chunk_ids") or []
            if evidence:
                graph.add(
                    (
                        axiom_node,
                        NETQA.evidenceChunkIds,
                        Literal(json.dumps(list(evidence)[:20], ensure_ascii=False)),
                    )
                )

        # strongPrerequisiteOf 是 prerequisiteOf 的子属性：
        # strength=strong 的先修边同时断言两个属性，推理器才能据此做 C2 校验
        if prop == "prerequisiteOf" and (r.get("strength") or "") == "strong":
            graph.add((s, NETQA.strongPrerequisiteOf, t))

        stats["relations"] += 1

    return stats


def build_graph(
    concepts: Iterable[dict[str, Any]],
    relations: Iterable[dict[str, Any]],
    *,
    only_active: bool = True,
    extensions: dict[str, list[dict[str, Any]]] | None = None,
) -> tuple[Graph, dict[str, int]]:
    """构建完整本体图（T-Box + A-Box）。"""
    g = Graph()
    g.bind("netqa", NETQA)
    g.bind("owl", OWL)
    g.bind("rdfs", RDFS)
    g.bind("skos", SKOS)
    g.bind("xsd", XSD)

    tbox_n = build_tbox(g, extensions=extensions)
    abox_stats = build_abox(
        g, concepts, relations, only_active=only_active, extensions=extensions
    )
    stats = {"tbox_triples": tbox_n, **abox_stats, "total_triples": len(g)}
    return g, stats


def export_owl(
    concepts: Iterable[dict[str, Any]],
    relations: Iterable[dict[str, Any]],
    out_dir: Path,
    *,
    only_active: bool = True,
    extensions: dict[str, list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """导出 ontology.owl (RDF/XML) + ontology.ttl (Turtle)。"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    g, stats = build_graph(
        concepts, relations, only_active=only_active, extensions=extensions
    )
    owl_path = out_dir / "ontology.owl"
    ttl_path = out_dir / "ontology.ttl"
    owl_path.write_text(g.serialize(format="xml"), encoding="utf-8")
    ttl_path.write_text(g.serialize(format="turtle"), encoding="utf-8")

    return {
        "owl_path": str(owl_path),
        "ttl_path": str(ttl_path),
        "stats": stats,
    }


def load_ontology_from_jsonl(
    concepts_path: Path,
    relations_path: Path,
    *,
    only_active: bool = True,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """从 netqa_ontology_v1/v2 的 jsonl 产物读概念与关系。

    这样导出器不必连库也能跑——CI 里可以直接对归档产物做回归。
    """
    concepts: list[dict[str, Any]] = []
    for line in Path(concepts_path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        d = json.loads(line)
        if only_active and (d.get("status") or "active") != "active":
            continue
        concepts.append(d)

    relations: list[dict[str, Any]] = []
    for line in Path(relations_path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        d = json.loads(line)
        if only_active and (d.get("status") or "pending") != "active":
            continue
        relations.append(d)

    return concepts, relations


def verify_roundtrip(
    owl_path: Path,
    ttl_path: Path,
    *,
    extensions: dict[str, list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """重载两个文件，校验个体/关系计数一致。

    这是 Stage 2 验收门禁「经 rdflib 重载个体与关系计数一致」的实现：
    序列化到反序列化若有信息丢失（如未绑定前缀导致 URI 被改写），这里会抓到。
    """
    g_xml = Graph()
    g_xml.parse(str(owl_path), format="xml")
    g_ttl = Graph()
    g_ttl.parse(str(ttl_path), format="turtle")

    extension_classes, extension_relations = _extension_maps(extensions)
    class_uris = {NETQA[c] for c in CONCEPT_CLASSES} | {
        NETQA[c] for c in extension_classes.values()
    }
    prop_uris = {NETQA[p] for p in RELATION_TO_PROPERTY.values()} | {
        NETQA[p] for p in extension_relations.values()
    }
    extension_class_uris = {NETQA[c] for c in extension_classes.values()}
    extension_property_uris = {NETQA[p] for p in extension_relations.values()}

    def _counts(g: Graph) -> tuple[int, int, int, int]:
        individuals = set()
        rel_triples = 0
        for s, p, o in g:
            if p == RDF.type and o in class_uris:
                individuals.add(s)
            elif p in prop_uris:
                rel_triples += 1
        return (
            len(individuals),
            rel_triples,
            sum((c, RDF.type, OWL.Class) in g for c in extension_class_uris),
            sum((p, RDF.type, OWL.ObjectProperty) in g for p in extension_property_uris),
        )

    xml_counts = _counts(g_xml)
    ttl_counts = _counts(g_ttl)
    return {
        "xml": {
            "individuals": xml_counts[0],
            "relations": xml_counts[1],
            "extension_classes": xml_counts[2],
            "extension_properties": xml_counts[3],
            "triples": len(g_xml),
        },
        "ttl": {
            "individuals": ttl_counts[0],
            "relations": ttl_counts[1],
            "extension_classes": ttl_counts[2],
            "extension_properties": ttl_counts[3],
            "triples": len(g_ttl),
        },
        "consistent": xml_counts == ttl_counts,
    }


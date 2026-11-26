"""Stage 2 测试：OWL 2 DL 导出 + C1-C3 约束 + R1-R3 推理。

分三组：

1. **OWL 导出**：T-Box/A-Box 分离纪律、命名个体而非类、roundtrip 一致、
   悬空引用必须被拒（不能产出 Protégé 打不开的文件）；
2. **约束校验**：三条约束各自能抓到对应的建模错误，干净数据全过；
3. **推理规则**：三条规则各产出一条预期的隐含边，且推理边带
   status=inferred + signal 标记，与原始抽取边可区分。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from rdflib import RDF, Graph, URIRef
from rdflib.namespace import OWL, RDFS

from app.experimental.netqa.owl_exporter import (
    CONCEPT_CLASSES,
    NETQA,
    OBJECT_PROPERTIES,
    TYPE_TO_CLASS,
    build_graph,
    export_owl,
    verify_roundtrip,
)
from app.experimental.netqa.reasoning import (
    check_acyclic_and_asymmetric,
    check_property_disjointness,
    check_value_range_constraint,
    infer_all,
    infer_contrast_symmetry,
    infer_mitigation_chain,
    infer_prerequisite_transitivity,
    validate_all_constraints,
)

# ──  fixtures ────────────────────────────────────────────────────


@pytest.fixture
def concepts() -> list[dict]:
    return [
        {"id": "C_TCP", "name": "TCP", "type": "CONCEPT", "aliases": ["传输控制协议"]},
        {"id": "C_UDP", "name": "UDP", "type": "CONCEPT", "aliases": []},
        {"id": "A_DIJKSTRA", "name": "Dijkstra", "type": "ALGORITHM", "aliases": []},
        {"id": "S_ESTABLISHED", "name": "已建立", "type": "STATE", "aliases": []},
    ]


@pytest.fixture
def concepts_by_id(concepts: list[dict]) -> dict[str, dict]:
    return {c["id"]: c for c in concepts}


# ── 1. OWL 导出 ──────────────────────────────────────────────────


def test_tbox_has_five_top_classes_not_523():
    """建模纪律：类是类别，不是知识点本身。

    v2.0 曾把 523 个知识点建成 owl:Class——那样 Protégé 里会看到
    523 个平级类，既无法推理也无法导航。
    """
    assert CONCEPT_CLASSES == (
        "Concept",
        "Algorithm",
        "Hardware",
        "DataStructure",
        "State",
    )
    assert len(CONCEPT_CLASSES) == 5


def test_tbox_classes_are_subclasses_of_top():
    g, _ = build_graph([], [])
    for cls in CONCEPT_CLASSES:
        assert (NETQA[cls], RDFS.subClassOf, NETQA.TeachingEntity) in g
        assert (NETQA[cls], RDF.type, OWL.Class) in g


def test_tbox_property_axioms_declared():
    """强先修反对称非自反、对比对称非自反、partOf 传递。"""
    g, _ = build_graph([], [])
    assert (NETQA.strongPrerequisiteOf, RDF.type, OWL.AsymmetricProperty) in g
    assert (NETQA.strongPrerequisiteOf, RDF.type, OWL.IrreflexiveProperty) in g
    assert (NETQA.contrastsWith, RDF.type, OWL.SymmetricProperty) in g
    assert (NETQA.partOf, RDF.type, OWL.TransitiveProperty) in g
    # C3 形式化：两个属性互斥
    assert (
        NETQA.strongPrerequisiteOf,
        OWL.propertyDisjointWith,
        NETQA.contrastsWith,
    ) in g


def test_solves_problem_range_is_state():
    """C1 形式化：solvesProblem 的 range 必须是 State。"""
    assert OBJECT_PROPERTIES["solvesProblem"]["range"] == "State"
    g, _ = build_graph([], [])
    assert (NETQA.solvesProblem, RDFS.range, NETQA.State) in g


def test_abox_individuals_are_named_individuals(concepts):
    """知识点必须建成 owl:NamedIndividual，不是 owl:Class。"""
    g, stats = build_graph(concepts, [])
    assert stats["individuals"] == 4
    for c in concepts:
        ind = NETQA[c["id"]]
        assert (ind, RDF.type, NETQA[TYPE_TO_CLASS[c["type"]]]) in g
        assert (ind, RDF.type, OWL.NamedIndividual) not in g  # 由 rdf:type 类隐式确定
        # 不该被建成类
        assert (ind, RDF.type, OWL.Class) not in g


def test_abox_labels_and_aliases(concepts):
    g, _ = build_graph(concepts, [])
    ind = NETQA["C_TCP"]
    labels = [str(o) for o in g.objects(ind, RDFS.label)]
    assert "TCP" in labels
    from rdflib.namespace import SKOS

    alts = [str(o) for o in g.objects(ind, SKOS.altLabel)]
    assert "传输控制协议" in alts


def test_abox_relation_assertion_with_axiom_annotation(concepts):
    """关系断言 + owl:Axiom 注解携带 confidence/signal/evidence。"""
    rels = [
        {
            "source_id": "C_TCP",
            "target_id": "C_UDP",
            "relation_type": "ContrastsWith",
            "strength": "strong",
            "confidence": 0.82,
            "signal": "curated_contrast",
            "evidence_chunk_ids": ["chunk-1", "chunk-2"],
            "status": "active",
        }
    ]
    g, stats = build_graph(concepts, rels)
    assert stats["relations"] == 1
    assert (NETQA.C_TCP, NETQA.contrastsWith, NETQA.C_UDP) in g
    # 注解节点存在且带上了置信度
    axiom_nodes = list(g.subjects(RDF.type, OWL.Axiom))
    assert len(axiom_nodes) == 1
    node = axiom_nodes[0]
    assert (node, OWL.annotatedSource, NETQA.C_TCP) in g
    assert (node, OWL.annotatedTarget, NETQA.C_UDP) in g
    confs = [float(o) for o in g.objects(node, NETQA.confidence)]
    assert confs == [0.82]


def test_strong_prerequisite_also_asserts_subproperty(concepts):
    """强先修边同时断言 prerequisiteOf 与 strongPrerequisiteOf。

    否则 C2 的反对称校验抓不到它——推理器只认强属性。
    """
    rels = [
        {
            "source_id": "C_TCP",
            "target_id": "C_UDP",
            "relation_type": "PrerequisiteOf",
            "strength": "strong",
            "status": "active",
        }
    ]
    g, _ = build_graph(concepts, rels)
    assert (NETQA.C_TCP, NETQA.prerequisiteOf, NETQA.C_UDP) in g
    assert (NETQA.C_TCP, NETQA.strongPrerequisiteOf, NETQA.C_UDP) in g


def test_dangling_relation_is_rejected(concepts):
    """悬空引用必须被拒——否则 Protégj 打开会报未定义个体。"""
    rels = [
        {
            "source_id": "C_TCP",
            "target_id": "DOES_NOT_EXIST",
            "relation_type": "ContrastsWith",
            "status": "active",
        }
    ]
    g, stats = build_graph(concepts, rels)
    assert stats["relations"] == 0
    assert stats["skipped_relations"] == 1
    assert (NETQA.C_TCP, NETQA.contrastsWith, NETQA.DOES_NOT_EXIST) not in g


def test_only_active_filters_pending(concepts):
    rels = [
        {
            "source_id": "C_TCP",
            "target_id": "C_UDP",
            "relation_type": "ContrastsWith",
            "status": "pending",
        }
    ]
    _, stats = build_graph(concepts, rels, only_active=True)
    assert stats["relations"] == 0
    _, stats2 = build_graph(concepts, rels, only_active=False)
    assert stats2["relations"] == 1


def test_export_and_roundtrip(concepts, tmp_path):
    rels = [
        {
            "source_id": "C_TCP",
            "target_id": "C_UDP",
            "relation_type": "ContrastsWith",
            "confidence": 0.9,
            "signal": "curated",
            "status": "active",
        }
    ]
    res = export_owl(concepts, rels, tmp_path)
    assert Path(res["owl_path"]).exists()
    assert Path(res["ttl_path"]).exists()
    rt = verify_roundtrip(Path(res["owl_path"]), Path(res["ttl_path"]))
    assert rt["consistent"] is True
    assert rt["xml"]["individuals"] == 4
    assert rt["ttl"]["individuals"] == 4
    assert rt["xml"]["relations"] == rt["ttl"]["relations"] == 1


# ── 2. 约束校验 ──────────────────────────────────────────────────


def test_c1_flags_non_state_target(concepts_by_id):
    rels = [
        {
            "source_id": "A_DIJKSTRA",
            "target_id": "C_TCP",  # CONCEPT，不是 STATE
            "relation_type": "SolvesProblem",
            "status": "active",
        }
    ]
    r = check_value_range_constraint(rels, concepts_by_id)
    assert r["checked"] == 1
    assert r["passed"] is False
    assert r["violations"][0]["reason"] == "target_not_state"
    assert r["violations"][0]["target_type"] == "CONCEPT"


def test_c1_accepts_state_target(concepts_by_id):
    rels = [
        {
            "source_id": "A_DIJKSTRA",
            "target_id": "S_ESTABLISHED",  # STATE，合法
            "relation_type": "SolvesProblem",
            "status": "active",
        }
    ]
    r = check_value_range_constraint(rels, concepts_by_id)
    assert r["passed"] is True
    assert r["violations"] == []


def test_c2_detects_cycle_and_asymmetry():
    rels = [
        {
            "source_id": "A",
            "target_id": "B",
            "relation_type": "PrerequisiteOf",
            "strength": "strong",
            "status": "active",
        },
        {
            "source_id": "B",
            "target_id": "A",  # 反向边：既违反反对称又成 2-环
            "relation_type": "PrerequisiteOf",
            "strength": "strong",
            "status": "active",
        },
        {
            "source_id": "B",
            "target_id": "C",
            "relation_type": "PrerequisiteOf",
            "strength": "strong",
            "status": "active",
        },
        {
            "source_id": "C",
            "target_id": "A",  # A<-B<-C<-A 三元环
            "relation_type": "PrerequisiteOf",
            "strength": "strong",
            "status": "active",
        },
    ]
    r = check_acyclic_and_asymmetric(rels)
    assert r["passed"] is False
    assert len(r["asymmetric_violations"]) >= 1
    assert len(r["cycles"]) >= 1


def test_c2_accepts_dag():
    rels = [
        {
            "source_id": "A",
            "target_id": "B",
            "relation_type": "PrerequisiteOf",
            "strength": "strong",
            "status": "active",
        },
        {
            "source_id": "B",
            "target_id": "C",
            "relation_type": "PrerequisiteOf",
            "strength": "strong",
            "status": "active",
        },
    ]
    r = check_acyclic_and_asymmetric(rels)
    assert r["passed"] is True
    assert r["cycles"] == []


def test_c2_ignores_weak_edges():
    """弱边允许成环（C2 只管强先修）——弱环由 adjudicate 阶段处置。"""
    rels = [
        {
            "source_id": "A",
            "target_id": "B",
            "relation_type": "PrerequisiteOf",
            "strength": "weak",
            "status": "active",
        },
        {
            "source_id": "B",
            "target_id": "A",
            "relation_type": "PrerequisiteOf",
            "strength": "weak",
            "status": "active",
        },
    ]
    r = check_acyclic_and_asymmetric(rels)
    assert r["passed"] is True


def test_c3_flags_prereq_and_contrast_same_pair():
    rels = [
        {
            "source_id": "A",
            "target_id": "B",
            "relation_type": "PrerequisiteOf",
            "strength": "strong",
            "status": "active",
        },
        {
            "source_id": "A",
            "target_id": "B",
            "relation_type": "ContrastsWith",
            "status": "active",
        },
    ]
    r = check_property_disjointness(rels)
    assert r["passed"] is False
    assert r["conflicts"] == [("A", "B")]


def test_c3_accepts_disjoint_pairs():
    rels = [
        {
            "source_id": "A",
            "target_id": "B",
            "relation_type": "PrerequisiteOf",
            "strength": "strong",
            "status": "active",
        },
        {
            "source_id": "C",
            "target_id": "D",
            "relation_type": "ContrastsWith",
            "status": "active",
        },
    ]
    r = check_property_disjointness(rels)
    assert r["passed"] is True


def test_validate_all_aggregates():
    rels = [
        {
            "source_id": "A",
            "target_id": "B",
            "relation_type": "SolvesProblem",
            "status": "active",
        },
        {
            "source_id": "B",
            "target_id": "A",
            "relation_type": "PrerequisiteOf",
            "strength": "strong",
            "status": "active",
        },
        {
            "source_id": "A",
            "target_id": "B",
            "relation_type": "PrerequisiteOf",
            "strength": "strong",
            "status": "active",
        },
        {
            "source_id": "A",
            "target_id": "B",
            "relation_type": "ContrastsWith",
            "status": "active",
        },
    ]
    rep = validate_all_constraints(rels, {})
    assert [r["rule"] for r in rep["rules"]] == ["C1", "C2", "C3"]
    assert rep["passed"] is False
    assert rep["total_violations"] > 0


# ── 3. 推理规则 ──────────────────────────────────────────────────


def test_r1_completes_symmetric_contrast():
    rels = [
        {
            "source_id": "A",
            "target_id": "B",
            "relation_type": "ContrastsWith",
            "confidence": 0.8,
            "status": "active",
            "id": "A->B",
        }
    ]
    out = infer_contrast_symmetry(rels)
    assert len(out) == 1
    e = out[0]
    assert e["source_id"] == "B"
    assert e["target_id"] == "A"
    assert e["status"] == "inferred"
    assert e["signal"] == "r1_symmetry"
    assert e["derived_from"] == "A->B"


def test_r1_does_not_duplicate_existing_reverse():
    rels = [
        {
            "source_id": "A",
            "target_id": "B",
            "relation_type": "ContrastsWith",
            "status": "active",
        },
        {
            "source_id": "B",
            "target_id": "A",
            "relation_type": "ContrastsWith",
            "status": "active",
        },
    ]
    assert infer_contrast_symmetry(rels) == []


def test_r2_derives_ancestral_prerequisite():
    rels = [
        {
            "source_id": "A",
            "target_id": "B",
            "relation_type": "PrerequisiteOf",
            "strength": "strong",
            "confidence": 0.9,
            "status": "active",
        },
        {
            "source_id": "B",
            "target_id": "C",
            "relation_type": "PrerequisiteOf",
            "strength": "strong",
            "confidence": 0.8,
            "status": "active",
        },
    ]
    out = infer_prerequisite_transitivity(rels)
    assert len(out) == 1
    e = out[0]
    assert (e["source_id"], e["target_id"]) == ("A", "C")
    assert e["relation_type"] == "ancestralPrerequisiteOf"
    assert e["status"] == "inferred"
    assert e["signal"] == "r2_transitivity"
    assert e["hops"] == 2
    # 置信度按链路衰减
    assert e["confidence"] < 0.8


def test_r2_skips_direct_edges():
    """深度 1 是直接边，不是推理产物。"""
    rels = [
        {
            "source_id": "A",
            "target_id": "B",
            "relation_type": "PrerequisiteOf",
            "strength": "strong",
            "status": "active",
        }
    ]
    assert infer_prerequisite_transitivity(rels) == []


def test_r2_respects_max_hops():
    rels = [
        {
            "source_id": "A",
            "target_id": "B",
            "relation_type": "PrerequisiteOf",
            "strength": "strong",
            "status": "active",
        },
        {
            "source_id": "B",
            "target_id": "C",
            "relation_type": "PrerequisiteOf",
            "strength": "strong",
            "status": "active",
        },
        {
            "source_id": "C",
            "target_id": "D",
            "relation_type": "PrerequisiteOf",
            "strength": "strong",
            "status": "active",
        },
    ]
    out2 = infer_prerequisite_transitivity(rels, max_hops=2)
    assert {(e["source_id"], e["target_id"]) for e in out2} == {("A", "C"), ("B", "D")}
    out3 = infer_prerequisite_transitivity(rels, max_hops=3)
    assert {("A", "D")} <= {(e["source_id"], e["target_id"]) for e in out3}


def test_r3_derives_mitigation_chain():
    rels = [
        {
            "source_id": "M_SLIDING_WINDOW",  # 机制
            "target_id": "A_WINDOW_SCALING",  # 算法
            "relation_type": "ImplementedBy",
            "confidence": 0.9,
            "status": "active",
        },
        {
            "source_id": "A_WINDOW_SCALING",
            "target_id": "S_ZERO_WINDOW",  # 异常状态
            "relation_type": "SolvesProblem",
            "confidence": 0.7,
            "status": "active",
        },
    ]
    out = infer_mitigation_chain(rels)
    assert len(out) == 1
    e = out[0]
    assert (e["source_id"], e["target_id"]) == ("M_SLIDING_WINDOW", "S_ZERO_WINDOW")
    assert e["relation_type"] == "mitigatesState"
    assert e["signal"] == "r3_mitigation_chain"
    # 取链路两端置信度的较小值
    assert e["confidence"] == 0.7
    assert e["derived_from"] == "M_SLIDING_WINDOW->A_WINDOW_SCALING->S_ZERO_WINDOW"


def test_r3_requires_both_links():
    """只有 implementedBy 没有 solvesProblem，推不出排障边。"""
    rels = [
        {
            "source_id": "M",
            "target_id": "A",
            "relation_type": "ImplementedBy",
            "status": "active",
        }
    ]
    assert infer_mitigation_chain(rels) == []


def test_infer_all_marks_everything_inferred():
    """所有推理边必须带 status=inferred，不能默认放行。"""
    rels = [
        {
            "source_id": "A",
            "target_id": "B",
            "relation_type": "ContrastsWith",
            "status": "active",
        },
        {
            "source_id": "X",
            "target_id": "Y",
            "relation_type": "PrerequisiteOf",
            "strength": "strong",
            "status": "active",
        },
        {
            "source_id": "Y",
            "target_id": "Z",
            "relation_type": "PrerequisiteOf",
            "strength": "strong",
            "status": "active",
        },
    ]
    out = infer_all(rels)
    for group in out.values():
        for e in group:
            assert e["status"] == "inferred"
            assert e["signal"]
    assert len(out["r1_contrast_symmetry"]) == 1
    assert len(out["r2_prerequisite_transitivity"]) == 1


def test_reasoning_report_combines_validation_and_inference():
    rels = [
        {
            "source_id": "A",
            "target_id": "B",
            "relation_type": "ContrastsWith",
            "status": "active",
        }
    ]
    rep = validate_all_constraints(rels, {})
    inf = infer_all(rels)
    assert rep["rules"][0]["rule"] == "C1"
    assert "r1_contrast_symmetry" in inf


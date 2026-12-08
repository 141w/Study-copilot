from __future__ import annotations

from app.experimental.netqa.ontology import (
    Concept,
    ConceptIndex,
    adjudicate_relations,
    annotate_chunks,
    build_contrast_candidates,
    build_curated_prerequisite_candidates,
    build_implemented_by_candidates,
    build_part_of_candidates,
    build_prerequisite_candidates,
    build_problem_solution_candidates,
    evaluate_cqs,
    find_cycles,
    load_seed_concepts,
    transitive_reduce,
)

CONCEPTS = [
    Concept("NET_ALG_TCP", "TCP 协议", "ALGORITHM", ("TCP", "TCP/IP")),
    Concept("NET_ALG_UDP", "UDP 协议", "ALGORITHM", ("UDP",)),
    Concept("NET_CON_IP", "网际协议 IP", "CONCEPT", ("IP",)),
    Concept("NET_CON_IPv4", "IPv4 地址", "CONCEPT", ("IPv4",)),
    Concept("NET_CON_ThreeWayHandshake", "三次握手", "CONCEPT", ("三次握手",)),
    Concept("NET_CON_CongestionControl", "拥塞控制", "CONCEPT", ("拥塞控制",)),
    Concept("NET_CON_SlidingWindow", "滑动窗口", "CONCEPT", ("滑动窗口",)),
    Concept("NET_CON_NAT", "NAT 转换", "CONCEPT", ("NAT",)),
    Concept("NET_STATE_IPv4Exhaust", "IPv4 地址枯竭", "STATE", ("IPv4 地址枯竭",)),
]


def _index() -> ConceptIndex:
    return ConceptIndex.from_concepts(CONCEPTS)


def test_seed_dictionary_is_loadable_and_consistent():
    concepts = load_seed_concepts()
    assert len(concepts) >= 100
    ids = [c.id for c in concepts]
    assert len(ids) == len(set(ids))
    assert {c.type for c in concepts} == {
        "CONCEPT",
        "ALGORITHM",
        "HARDWARE",
        "DATASTRUCTURE",
        "STATE",
    }
    # every alias maps to exactly one concept (ambiguity must be curated away)
    seen: dict[str, set[str]] = {}
    for c in concepts:
        for alias in (c.name, *c.aliases):
            seen.setdefault(alias, set()).add(c.id)
    ambiguous = {a: ids for a, ids in seen.items() if len(ids) > 1}
    assert not ambiguous, f"ambiguous aliases: {ambiguous}"


def test_seed_solves_problem_targets_are_states():
    concepts = {c.id: c for c in load_seed_concepts()}
    for relation in build_problem_solution_candidates():
        assert concepts[relation["target_id"]].type == "STATE", relation


def test_longest_match_and_overlap_handling():
    index = _index()
    counts = index.match("TCP/IP 协议使用 IPv4 地址，三次握手与拥塞控制")
    assert counts["NET_ALG_TCP"] == 1
    assert counts["NET_CON_IPv4"] == 1
    assert counts["NET_CON_ThreeWayHandshake"] == 1
    assert counts["NET_CON_CongestionControl"] == 1
    # "TCP/IP" wins over the shorter "IP" inside it
    assert "NET_CON_IP" not in counts


def test_annotation_caps_at_eight_and_boosts_title():
    index = _index()
    text = "TCP UDP IPv4 三次握手 拥塞控制 滑动窗口 NAT IPv4 地址枯竭"
    chunk = {"id": "c1", "content": text, "unit_title": "拥塞控制"}
    rows = annotate_chunks([chunk], index, max_per_chunk=8)
    assert 0 < len(rows) <= 8
    top = rows[0]
    assert top["concept_id"] == "NET_CON_CongestionControl"
    assert top["weight"] >= top["occurrences"]


def test_contrast_candidates_require_evidence():
    index = _index()
    question = {
        "id": "exam:2026:33:mcq",
        "content": "TCP 与 UDP 的区别在于是否面向连接",
    }
    rels = build_contrast_candidates([question], index)
    keyed = {r["source_id"]: r for r in rels}
    assert "NET_ALG_TCP" in keyed
    assert keyed["NET_ALG_TCP"]["evidence_question_ids"] == ["exam:2026:33:mcq"]
    assert keyed["NET_ALG_TCP"]["confidence"] >= 0.6
    # a pair with no evidence stays pending with a lower confidence
    assert any(r["signal"] == "curated_pair" for r in rels)


def test_prerequisite_candidates_from_definition_and_stack_signals():
    index = _index()
    chunks = [
        {
            "id": "c1",
            "content": "在滑动窗口的基础上实现拥塞控制",
            "unit_title": "5.8 拥塞控制",
            "section_path": "第 5 章 / 5.8",
        }
    ]
    rels = build_prerequisite_candidates(chunks, index)
    keyed = {(r["source_id"], r["target_id"]): r for r in rels}
    assert ("NET_CON_SlidingWindow", "NET_CON_CongestionControl") in keyed
    assert keyed[("NET_CON_SlidingWindow", "NET_CON_CongestionControl")]["signal"] == (
        "definition_phrase"
    )


def test_curated_prerequisite_candidates_are_strong_and_pending():
    rels = build_curated_prerequisite_candidates()
    assert rels
    assert all(r["strength"] == "strong" for r in rels)
    assert all(r["signal"] == "curated_prerequisite" for r in rels)
    assert all(not r["evidence_chunk_ids"] for r in rels)


def test_cycle_detection_and_transitive_reduction():
    relations = [
        {
            "source_id": "A",
            "target_id": "B",
            "relation_type": "PrerequisiteOf",
            "strength": "strong",
        },
        {
            "source_id": "B",
            "target_id": "C",
            "relation_type": "PrerequisiteOf",
            "strength": "strong",
        },
        {
            "source_id": "C",
            "target_id": "A",
            "relation_type": "PrerequisiteOf",
            "strength": "strong",
        },
        {
            "source_id": "A",
            "target_id": "C",
            "relation_type": "PrerequisiteOf",
            "strength": "strong",
        },
    ]
    cycles = find_cycles(relations)
    assert cycles and len(cycles[0]) >= 4

    acyclic = [r for r in relations if (r["source_id"], r["target_id"]) != ("C", "A")]
    reduced = transitive_reduce(acyclic)
    keys = {(r["source_id"], r["target_id"]) for r in reduced}
    assert ("A", "C") not in keys
    assert ("A", "B") in keys and ("B", "C") in keys


def test_cq_evaluation_reports_missing_relations():
    concepts = load_seed_concepts()
    ids = [c.id for c in concepts]
    rels = build_curated_prerequisite_candidates() + build_contrast_candidates(
        [], ConceptIndex.from_concepts(concepts)
    )
    report = evaluate_cqs(ids, rels)
    assert {r["cq"] for r in report} == {f"CQ-{i:02d}" for i in range(1, 21)}
    empty = evaluate_cqs([], [])
    assert all(r["status"] == "fail" for r in empty)
    assert all(r["relations_found"] == 0 for r in empty)

    # CQ-18 对合并后的 NET_CON_IP 等价概念与 ContrastsWith 双向对称均应判 pass
    sym = evaluate_cqs(
        ["NET_CON_IP", "NET_CON_IPv6"],
        [
            {
                "source_id": "NET_CON_IPv6",
                "target_id": "NET_CON_IP",
                "relation_type": "ContrastsWith",
            }
        ],
    )
    cq18 = next(r for r in sym if r["cq"] == "CQ-18")
    assert cq18["status"] == "pass"


def test_part_of_and_implemented_by_candidates():
    part_of = build_part_of_candidates()
    assert len(part_of) >= 20
    assert all(r["relation_type"] == "PartOf" for r in part_of)
    assert all(r["strength"] == "strong" for r in part_of)

    impl = build_implemented_by_candidates()
    assert len(impl) >= 20
    assert all(r["relation_type"] == "ImplementedBy" for r in impl)
    assert all(r["strength"] == "strong" for r in impl)


def test_adjudicate_relations_promotes_authoritative_signals():
    sample = [
        {
            "source_id": "A",
            "target_id": "B",
            "relation_type": "PrerequisiteOf",
            "strength": "strong",
            "confidence": 0.8,
            "signal": "layer_stack",
        },
        {
            "source_id": "C",
            "target_id": "D",
            "relation_type": "PrerequisiteOf",
            "strength": "weak",
            "confidence": 0.4,
            "signal": "chapter_order_jaccard",
        },
    ]
    adjudicated = adjudicate_relations(sample)
    by_id = {r["source_id"]: r for r in adjudicated}
    assert by_id["A"]["status"] == "active"
    assert by_id["C"]["status"] == "pending"

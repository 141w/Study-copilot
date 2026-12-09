"""ontology_v2 跑批脚手架核心单测（纯逻辑）。"""

from __future__ import annotations

import re

from app.experimental.netqa import ontology_v2 as ov2

NCNAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]{1,40}$")


def test_concept_id_stable_and_ncname():
    a = ov2.concept_id_for("软件定义网络")
    b = ov2.concept_id_for("软件定义网络")
    assert a == b and a.startswith("NET_V2_") and NCNAME.match(a)


def test_build_name_index_prefers_first():
    concepts = [
        {"id": "C1", "name": "TCP", "aliases": ["传输控制协议"]},
        {"id": "C2", "name": "TCP", "aliases": []},
    ]
    idx = ov2.build_name_index(concepts)
    assert idx["TCP"] == "C1" and idx["传输控制协议"] == "C1"


def test_match_evidence_chunk_ids():
    chunks = [{"id": "ch1", "content": "慢开始算法在拥塞控制中逐步增大拥塞窗口"},
              {"id": "ch2", "content": "与本题无关"}]
    assert ov2.match_evidence_chunk_ids("拥塞控制", chunks) == ["ch1"]
    assert ov2.match_evidence_chunk_ids("", chunks) == []
    assert ov2.match_evidence_chunk_ids("不存在", chunks) == []


def test_cache_key_deterministic():
    assert ov2.cache_key("a", "b") == ov2.cache_key("a", "b")
    assert ov2.cache_key("a", "b") != ov2.cache_key("a", "c")


def test_prf1():
    gold = {("A", "B", "PrerequisiteOf"), ("C", "D", "ContrastsWith")}
    full = ov2.prf1(set(gold), gold)
    assert full["precision"] == 1.0 and full["recall"] == 1.0 and full["f1"] == 1.0 and full["tp"] == 2
    none = ov2.prf1(set(), gold)
    assert none["precision"] == 0.0 and none["recall"] == 0.0
    pred = {("A", "B", "PrerequisiteOf"), ("X", "Y", "PartOf")}
    m = ov2.prf1(pred, gold)
    assert m["tp"] == 1 and m["precision"] == 0.5 and m["recall"] == 0.5 and m["f1"] == 0.5


def test_steps_order():
    assert ov2.STEPS == ("annotate", "extract", "judge-pending", "export-sync", "intrinsic-eval")

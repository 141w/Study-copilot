"""域内（盲审评审域）内在评测纯函数单测。

覆盖 ``ontology_v2.restrict_to_domain`` / ``eval_in_domain``：
- 完美命中 → P/R/F1 = 1.0
- 部分命中 → 手算复核 P/R/F1 与 tp/pred/gold
- universe 为空 → 不崩，全部记 0
- 域外预测不计入分母（与旧全库口径对照）

不依赖数据库 / LLM / 文件系统。
"""

from __future__ import annotations

from app.experimental.netqa.ontology_v2 import (
    eval_by_relation_type,
    eval_in_domain,
    restrict_to_domain,
)

T1 = ("A", "B", "PrerequisiteOf")
T2 = ("C", "D", "ContrastsWith")
T3 = ("E", "F", "SolvesProblem")
T4 = ("G", "H", "PrerequisiteOf")
T5 = ("I", "J", "PartOf")
T6 = ("K", "L", "ImplementedBy")


def test_perfect_match_scores_one() -> None:
    universe = {T1, T2, T3}
    gold = {T1, T2, T3}
    pred = {T1, T2, T3}

    metrics = eval_in_domain(pred, gold, universe)

    assert metrics["tp"] == 3
    assert metrics["pred"] == 3
    assert metrics["gold"] == 3
    assert metrics["precision"] == 1.0
    assert metrics["recall"] == 1.0
    assert metrics["f1"] == 1.0
    assert metrics["universe_size"] == 3
    assert metrics["pred_in_domain"] == 3
    assert metrics["gold_in_domain"] == 3


def test_partial_match_hand_computed() -> None:
    # 域内：T1/T2/T3；金标：T1/T2；预测：T1（域内命中）+ T3（域内未命中）+ T4（域外）
    universe = {T1, T2, T3}
    gold = {T1, T2}
    pred = {T1, T3, T4}

    metrics = eval_in_domain(pred, gold, universe)

    # tp = |{T1}| = 1；域内 pred = {T1, T3} = 2；域内 gold = {T1, T2} = 2
    # P = 1/2 = 0.5，R = 1/2 = 0.5，F1 = 0.5
    assert metrics["tp"] == 1
    assert metrics["pred"] == 2
    assert metrics["gold"] == 2
    assert metrics["precision"] == 0.5
    assert metrics["recall"] == 0.5
    assert metrics["f1"] == 0.5
    assert metrics["universe_size"] == 3
    assert metrics["pred_in_domain"] == 2
    assert metrics["gold_in_domain"] == 2


def test_empty_universe_does_not_crash_and_returns_zero() -> None:
    gold = {T1, T2}
    pred = {T1, T3, T4}

    pred_u, gold_u, universe_u = restrict_to_domain(pred, gold, set())

    assert universe_u == set()
    assert pred_u == set()
    assert gold_u == set()

    metrics = eval_in_domain(pred, gold, set())
    assert metrics == {
        "precision": 0.0,
        "recall": 0.0,
        "f1": 0.0,
        "tp": 0,
        "pred": 0,
        "gold": 0,
        "universe_size": 0,
        "pred_in_domain": 0,
        "gold_in_domain": 0,
    }


def test_outside_universe_prediction_excluded_from_denominator() -> None:
    # 与旧全库口径对照：域外预测 T4 不得计入域内 precision 分母
    universe = {T1, T2, T3}
    gold = {T1}
    pred = {T1, T4}  # T4 在域外，旧口径会把它算进 pred 拉低 P；域内口径应排除

    pred_u, gold_u, _ = restrict_to_domain(pred, gold, universe)
    assert pred_u == {T1}
    assert gold_u == {T1}

    metrics = eval_in_domain(pred, gold, universe)
    assert metrics["pred"] == 1
    assert metrics["precision"] == 1.0
    assert metrics["recall"] == 1.0


def test_by_relation_type_hand_computed() -> None:
    # universe: T1/T4 Prereq, T2 Contrast, T3 Solves, T5 PartOf, T6 Implemented
    # gold: T1, T5；pred: T1, T2, T5
    universe = {T1, T2, T3, T4, T5, T6}
    gold = {T1, T5}
    pred = {T1, T2, T5}

    by_type = eval_by_relation_type(pred, gold, universe)

    prereq = by_type["PrerequisiteOf"]
    assert prereq["universe_n"] == 2
    assert prereq["gold_n"] == 1
    assert prereq["pred_n"] == 1
    assert prereq["tp_n"] == 1
    assert prereq["precision"] == 1.0
    assert prereq["recall"] == 1.0
    assert prereq["f1"] == 1.0
    assert prereq["note"] == ""

    contrast = by_type["ContrastsWith"]
    assert contrast["universe_n"] == 1
    assert contrast["gold_n"] == 0
    assert contrast["pred_n"] == 1
    assert contrast["tp_n"] == 0
    assert contrast["precision"] == 0.0
    assert contrast["recall"] == 0.0
    assert contrast["f1"] == 0.0
    assert contrast["note"] == "no_gold"

    partof = by_type["PartOf"]
    assert partof["universe_n"] == 1
    assert partof["gold_n"] == 1
    assert partof["pred_n"] == 1
    assert partof["tp_n"] == 1
    assert partof["precision"] == 1.0
    assert partof["recall"] == 1.0
    assert partof["f1"] == 1.0

    impl = by_type["ImplementedBy"]
    assert impl["universe_n"] == 1
    assert impl["gold_n"] == 0
    assert impl["pred_n"] == 0
    assert impl["tp_n"] == 0
    assert impl["note"] == "no_gold;no_pred"

    solves = by_type["SolvesProblem"]
    assert solves["universe_n"] == 1
    assert solves["gold_n"] == 0
    assert solves["pred_n"] == 0
    assert solves["note"] == "no_gold;no_pred"


def test_by_relation_type_empty_universe_all_zero() -> None:
    by_type = eval_by_relation_type({T1}, {T1}, set())

    for rt, m in by_type.items():
        assert m["universe_n"] == 0
        assert m["gold_n"] == 0
        assert m["pred_n"] == 0
        assert m["tp_n"] == 0
        assert m["precision"] == 0.0
        assert m["recall"] == 0.0
        assert m["f1"] == 0.0
        assert m["note"] == "no_gold;no_pred"

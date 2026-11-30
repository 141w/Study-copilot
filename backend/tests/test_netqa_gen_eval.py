"""Phase B：gen_eval 核心（生成管线 / 四维打分 / 断点续跑 / 聚合）Mock 单测。"""

from __future__ import annotations

import json

import pytest

from app.experimental.netqa import gen_eval as ge

QS = [
    {"id": "q1", "subset": "A", "query": "什么是协议", "target_concepts": ["协议", "语法"]},
    {"id": "q2", "subset": "C", "query": "TCP 与 UDP 区别", "target_concepts": ["TCP", "UDP"]},
]


def test_build_generation_messages():
    m0 = ge.build_generation_messages("Q", "G0")
    assert "【参考资料】" not in m0[-1]["content"]
    m1 = ge.build_generation_messages("Q", "G1", context="CTX")
    assert "【参考资料】" in m1[-1]["content"] and "CTX" in m1[-1]["content"]
    # 空上下文回退为纯 LLM
    m2 = ge.build_generation_messages("Q", "G3", context="   ")
    assert "【参考资料】" not in m2[-1]["content"]


def test_parse_judge_json_variants():
    ok = ge.parse_judge_json('prefix {"KR":0.8,"SC":0.7,"CA":1.2,"HR":-0.1,"rationale":"r"} suffix')
    assert ok and ok["KR"] == 0.8 and ok["CA"] == 1.0 and ok["HR"] == 0.0 and ok["backend"] == "judge"
    assert ge.parse_judge_json('{"KR":0.5}') is None  # 缺维度
    assert ge.parse_judge_json("not json") is None
    assert ge.parse_judge_json("") is None


def test_lexical_scores():
    assert ge.lexical_kr("协议与语法", ["协议", "语法"]) == 1.0
    assert ge.lexical_kr("只提到协议", ["协议", "语法"]) == 0.5
    assert ge.lexical_kr("x", []) is None
    s = ge.lexical_scores("协议", ["协议"])
    assert s["backend"] == "lexical" and s["KR"] == 1.0


def test_aggregate_ignores_none():
    rows = [
        {"system": "G1", "KR": 1.0, "SC": None, "CA": 1.0, "HR": 0.2},
        {"system": "G1", "KR": 0.5, "SC": 0.5, "CA": 1.0, "HR": None},
        {"system": "G0", "KR": 0.9},
    ]
    agg = ge.aggregate_scores(rows)
    assert agg["G1"]["KR"] == 0.75 and agg["G1"]["SC"] == 0.5 and agg["G1"]["HR"] == 0.2
    assert agg["G1"]["n"] == 2 and agg["G0"]["KR"] == 0.9


def test_load_questions_and_jsonl_helpers(tmp_path):
    p = tmp_path / "q.jsonl"
    p.write_text("\n".join(json.dumps(q, ensure_ascii=False) for q in QS) + "\n", encoding="utf-8")
    assert len(ge.load_questions(p)) == 2
    assert len(ge.load_questions(p, limit=1)) == 1
    jp = tmp_path / "x.jsonl"
    assert ge.load_done_keys(jp) == set()
    ge.append_jsonl(jp, {"system": "G1", "id": "q1"})
    assert ge.load_done_keys(jp) == {"G1:q1"}


class _FakeLLM:
    def __init__(self, reply="答案", raise_exc=False):
        self.reply = reply
        self.raise_exc = raise_exc

    async def chat(self, messages, temperature=0.2):
        if self.raise_exc:
            raise RuntimeError("boom")
        return self.reply


async def _fake_search(query, mode, corpus_version):
    return {"context": "CTX", "tokens": 5}


@pytest.mark.asyncio
async def test_run_generation_and_resume(tmp_path):
    out = tmp_path / "gen.jsonl"
    added = await ge.run_generation(["G0", "G1"], QS, _FakeLLM(), _fake_search, out, None)
    assert added == 4
    lines = [json.loads(l) for l in out.read_text(encoding="utf-8").splitlines()]
    assert {(l["system"], l["id"]) for l in lines} == {("G0", "q1"), ("G0", "q2"), ("G1", "q1"), ("G1", "q2")}
    # 断点续跑：再跑不新增
    assert await ge.run_generation(["G0", "G1"], QS, _FakeLLM(), _fake_search, out, None) == 0


@pytest.mark.asyncio
async def test_run_generation_error_captured(tmp_path):
    out = tmp_path / "gen.jsonl"
    await ge.run_generation(["G1"], QS[:1], _FakeLLM(raise_exc=True), _fake_search, out, None)
    row = json.loads(out.read_text(encoding="utf-8").splitlines()[0])
    assert row["error"] and row["answer"] == ""


@pytest.mark.asyncio
async def test_run_judging_judge_and_fallback(tmp_path):
    gens = tmp_path / "gen.jsonl"
    ge.append_jsonl(gens, {"system": "G1", "id": "q1", "subset": "A", "question": "Q", "answer": "协议 语法"})
    ge.append_jsonl(gens, {"system": "G1", "id": "q2", "subset": "C", "question": "Q2", "answer": "x"})
    scores = tmp_path / "scores.jsonl"
    judge = _FakeLLM(reply='{"KR":0.8,"SC":0.7,"CA":0.9,"HR":0.1,"rationale":"ok"}')
    added = await ge.run_judging(gens, judge, scores, {"q1": ["协议", "语法"]})
    assert added == 2
    rows = [json.loads(l) for l in scores.read_text(encoding="utf-8").splitlines()]
    assert rows[0]["KR"] == 0.8 and rows[0]["backend"] == "judge"
    # judge 抛错时回退 lexical（第二个 case 用会抛错 judge）
    scores2 = tmp_path / "scores2.jsonl"
    await ge.run_judging(gens, _FakeLLM(raise_exc=True), scores2, {"q1": ["协议"]})
    rows2 = [json.loads(l) for l in scores2.read_text(encoding="utf-8").splitlines()]
    assert all(r["backend"] == "lexical" for r in rows2)


def test_write_summary(tmp_path):
    scores = tmp_path / "scores.jsonl"
    ge.append_jsonl(scores, {"system": "G0", "id": "q1", "KR": 0.6, "SC": 0.5, "CA": 1.0, "HR": 0.3})
    ge.append_jsonl(scores, {"system": "G3", "id": "q1", "KR": 0.9, "SC": 0.8, "CA": 1.0, "HR": 0.1})
    agg = ge.write_summary(scores, tmp_path)
    assert agg["G3"]["KR"] == 0.9 and agg["G0"]["HR"] == 0.3
    assert (tmp_path / "summary.json").exists() and (tmp_path / "summary.md").exists()
    md = (tmp_path / "summary.md").read_text(encoding="utf-8")
    assert "G3" in md and "KR" in md


def test_calibration_stats_flags():
    rows = [
        {"system": "G1", "id": "q1", "KR": 0.8, "SC": 0.7, "CA": 1.0, "HR": 0.1, "backend": "judge"},
        {"system": "G1", "id": "q2", "KR": 0.6, "SC": 0.5, "CA": 1.0, "HR": 0.2, "backend": "judge"},
        {"system": "G1", "id": "q3", "KR": None, "SC": None, "CA": 1.0, "HR": None, "backend": "lexical"},
    ]
    st = ge.calibration_stats(rows)
    assert st["total"] == 3
    assert st["backends"]["judge"] == 2 and st["backends"]["lexical"] == 1
    assert st["fallback_ratio"] == 0.3333
    assert st["dims"]["KR"]["n"] == 2 and st["dims"]["KR"]["mean"] == 0.7
    # CA 全 1 -> 方差 0 -> 应告警
    assert any("CA" in w and "方差" in w for w in st["warnings"])


def test_calibration_zero_and_empty():
    assert ge.calibration_stats([])["warnings"][0] == "无评分数据"
    rows = [{"system": "G0", "id": "q", "KR": 0.0, "SC": 0.0, "CA": 0.0, "HR": 0.0, "backend": "judge"}]
    st = ge.calibration_stats(rows)
    assert any("KR 全 0" in w for w in st["warnings"])


def test_write_calibration_files(tmp_path):
    rows = [{"system": "G1", "id": "q1", "KR": 0.8, "SC": 0.7, "CA": 1.0, "HR": 0.1, "backend": "judge"}]
    st = ge.write_calibration(rows, tmp_path)
    assert st["total"] == 1
    assert (tmp_path / "calibration.json").exists()
    md = (tmp_path / "calibration.md").read_text(encoding="utf-8")
    assert "Judge 校准报告" in md and "KR" in md


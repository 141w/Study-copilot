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


def _scores(system, vals, dim="SC"):
    rows = []
    for i, v in enumerate(vals):
        row = {"system": system, "id": f"q{i}", "KR": 1.0, "SC": 0.0, "CA": 1.0, "HR": 0.0}
        row[dim] = v
        rows.append(row)
    return rows


def test_paired_analysis_mean_wins_losses_and_skips_missing():
    base = _scores("G0", [0.0, 0.5, 1.0, 1.0])          # 4 题
    g3 = _scores("G3", [1.0, 0.5, 0.0, 1.0])            # 同 4 题：+1 / 0 / -1 / 0
    g3.append({"system": "G3", "id": "q99", "KR": 1.0, "SC": 1.0, "CA": 1.0, "HR": 0.0})  # 基线没有的题：跳过
    g3[0]["KR"] = None                                                     # 缺分维度不计入
    res = ge.paired_analysis({"G0": base, "G3": g3}, n_boot=0)
    assert res["meta"]["baseline"] == "G0" and res["meta"]["n_questions"] == 4
    assert "G0" not in res["paired_vs_G0"]
    sc = res["paired_vs_G0"]["G3"]["SC"]
    assert sc["n"] == 4 and sc["mean_diff"] == 0.0 and sc["ci95"] is None
    assert sc["wins"] == 1 and sc["losses"] == 1 and sc["ties"] == 2
    assert res["paired_vs_G0"]["G3"]["KR"]["n"] == 3


def test_paired_analysis_hr_wins_means_better():
    """HR 越低越好：wins 必须恒表示「系统优于基线」，不能按差值正负直接数。"""
    base = _scores("G0", [0.0, 0.0, 1.0, 1.0, 0.5], dim="HR")
    g3 = _scores("G3", [1.0, 0.5, 1.0, 1.0, 0.0], dim="HR")   # 差值 +1 / +0.5 / 0 / 0 / -0.5 → 更差 2、更好 1
    cell = ge.paired_analysis({"G0": base, "G3": g3}, n_boot=0)["paired_vs_G0"]["G3"]["HR"]
    assert (cell["wins"], cell["losses"], cell["ties"]) == (1, 2, 2)
    assert cell["mean_diff"] == pytest.approx(0.2)     # 均值差仍为「系统 − 基线」原值


def test_paired_analysis_bootstrap_ci_reproducible_and_sign_consistent():
    base = _scores("G0", [0.5] * 40)
    up = _scores("G2", [1.0] * 40)                      # 恒定 +0.5
    down = _scores("G1", [0.0] * 30 + [0.5] * 10)       # 均值 -0.375
    scores = {"G0": base, "G1": down, "G2": up}
    a = ge.paired_analysis(scores, n_boot=400, seed=7)
    b = ge.paired_analysis(scores, n_boot=400, seed=7)
    assert a == b                                           # 固定 seed → 逐位可复现
    assert a["paired_vs_G0"]["G2"]["SC"]["ci95"] == [0.5, 0.5]   # 恒定差 → 区间退化为点
    lo, hi = a["paired_vs_G0"]["G1"]["SC"]["ci95"]
    assert hi < 0 and lo <= -0.375 <= hi                     # 方向与显著性一致


def test_paired_analysis_by_subset():
    base = _scores("G0", [0.0, 0.0, 1.0])
    g3 = _scores("G3", [1.0, 0.0, 1.0])
    subsets = {"q0": "D", "q1": "D", "q2": "A"}
    res = ge.paired_analysis({"G0": base, "G3": g3}, subsets, n_boot=0)
    by = res["by_subset"]["SC"]["G3"]
    assert by["D"] == {"n": 2, "mean_diff": 0.5} and by["A"] == {"n": 1, "mean_diff": 0.0}


def test_load_system_scores_flat_and_per_system_dirs(tmp_path):
    flat = tmp_path / "flat"
    flat.mkdir()
    ge.append_jsonl(flat / "scores.jsonl", {"system": "G0", "id": "q1", "KR": 1.0})
    ge.append_jsonl(flat / "scores.jsonl", {"system": "G3", "id": "q1", "KR": 0.5})
    got = ge.load_system_scores(flat, ["G0", "G3", "G1"])
    assert len(got["G0"]) == 1 and len(got["G3"]) == 1 and got["G1"] == []

    nested = tmp_path / "nested"
    ge.append_jsonl(nested / "G0" / "scores.jsonl", {"id": "q1", "KR": 1.0})
    ge.append_jsonl(nested / "G0" / "scores.jsonl", {"id": "q2", "KR": 0.5})
    got2 = ge.load_system_scores(nested, ["G0"])
    assert [r["id"] for r in got2["G0"]] == ["q1", "q2"]

    path = ge.write_paired_analysis({"meta": {}}, nested)
    assert path.name == "paired_analysis.json" and path.exists()


def test_load_system_scores_merges_layouts_without_duplicates(tmp_path):
    """分目录归档的 G0 + 平铺文件里新跑的 G0p，应能合并读取，且重叠行不重复。"""
    ge.append_jsonl(tmp_path / "G0" / "scores.jsonl", {"system": "G0", "id": "q1", "KR": 1.0})
    flat = tmp_path / "scores.jsonl"
    ge.append_jsonl(flat, {"system": "G0", "id": "q1", "KR": 0.0})   # 与归档重叠 → 被去重
    ge.append_jsonl(flat, {"system": "G0p", "id": "q1", "KR": 0.5})
    got = ge.load_system_scores(tmp_path, ["G0", "G0p"])
    assert [r["KR"] for r in got["G0"]] == [1.0] and len(got["G0p"]) == 1


def test_g0p_prompt_isolates_prerequisite_instruction():
    """G0′ 只在 G0 提示上追加「先回顾前置机理」，不接收资料，也不带引用要求。"""
    g0 = ge.build_generation_messages("什么是 CIDR？", "G0")[-1]["content"]
    g0p = ge.build_generation_messages("什么是 CIDR？", "G0p", context="不该出现的资料")[-1]["content"]
    g3 = ge.build_generation_messages("什么是 CIDR？", "G3", context="片段1 …")[-1]["content"]
    assert "先回顾前置机理" in g0p and "先回顾前置机理" not in g0
    assert "【参考资料】" in g3 and "【参考资料】" not in g0p
    assert "不该出现的资料" not in g0p and "[片段N]" not in g0p
    assert ge.G0_REQUIREMENTS in g0p            # 其余要求与 G0 完全相同


async def test_run_generation_skips_retrieval_for_g0p(tmp_path):
    async def _must_not_search(*_args, **_kwargs):
        raise AssertionError("G0′ 不应调用检索")

    out = tmp_path / "generations.jsonl"
    await ge.run_generation(["G0p"], [{"id": "q1", "query": "q", "subset": "A"}],
                            _FakeLLM(), _must_not_search, out, "netqa_v2_ed8")
    rows = [json.loads(l) for l in out.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 1 and rows[0]["system"] == "G0p" and rows[0]["context_tokens"] == 0
    assert rows[0]["error"] is None


def test_build_grounded_judge_messages_includes_context_and_citation_guard():
    msgs = ge.build_grounded_judge_messages(
        "什么是慢开始？",
        "先修为滑动窗口 [片段1]，随后指数增长 [片段2]。",
        context="[片段1] 滑动窗口\n[片段2] 拥塞窗口每 RTT 翻倍",
        gold_prereqs=["NET_CON_SlidingWindow"],
        subset="B",
    )
    body = msgs[-1]["content"]
    assert "【参考检索证据】" in body and "拥塞窗口每 RTT 翻倍" in body
    assert "NET_CON_SlidingWindow" in body
    assert "[片段N]" in body and "严禁仅因出现" in body

    # 纯大模型空上下文场景
    msgs_empty = ge.build_grounded_judge_messages("Q", "A", context="", gold_prereqs=[])
    assert "纯大模型直答模式" in msgs_empty[-1]["content"]


@pytest.mark.asyncio
async def test_run_grounded_judging_isolated_and_resumable(tmp_path):
    """证据感知复评：独立写 scores_grounded.jsonl、不碰 scores.jsonl、支持断点续跑与系统过滤。"""
    gens = tmp_path / "generations.jsonl"
    ge.append_jsonl(gens, {"system": "G0p", "id": "q1", "subset": "B", "question": "Q1", "answer": "纯答"})
    ge.append_jsonl(gens, {"system": "G3p", "id": "q1", "subset": "B", "question": "Q1", "answer": "含[片段1]"})
    orig_scores = tmp_path / "scores.jsonl"
    orig_scores.write_text('{"system":"G3p","id":"q1","HR":0.5}\n', encoding="utf-8")

    seen_prompts: list[str] = []

    class _RecordingJudge:
        async def chat(self, messages, temperature=0.0):
            seen_prompts.append(messages[-1]["content"])
            return '{"KR":0.9,"SC":1.0,"CA":1.0,"HR":0.0,"rationale":"片段与证据一致"}'

    resolved_calls: list[str] = []

    async def _resolve_ctx(row):
        resolved_calls.append(f"{row['system']}:{row['id']}")
        return "[片段1] 真实教材证据"

    q_map = {"q1": {"id": "q1", "subset": "B", "target_concepts": ["协议"], "prerequisite_gold_concepts": ["NET_CON_A"]}}
    out_grounded = tmp_path / "scores_grounded.jsonl"

    added = await ge.run_grounded_judging(
        gens, _RecordingJudge(), out_grounded, q_map, _resolve_ctx, systems=["G0p", "G3p"]
    )
    assert added == 2
    # G0p 为 NO_CONTEXT_SYSTEMS，不应触发 context_resolver；G3p 应触发一次
    assert resolved_calls == ["G3p:q1"]
    assert "纯大模型直答模式" in seen_prompts[0]
    assert "真实教材证据" in seen_prompts[1]

    rows = [json.loads(l) for l in out_grounded.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 2 and all(r["judge_mode"] == "grounded" and r["HR"] == 0.0 for r in rows)
    # 原始 scores.jsonl 绝不被修改
    assert orig_scores.read_text(encoding="utf-8") == '{"system":"G3p","id":"q1","HR":0.5}\n'
    # 断点续跑：再次调用新增 0
    assert await ge.run_grounded_judging(gens, _RecordingJudge(), out_grounded, q_map, _resolve_ctx) == 0

    # 独立 summary 写出，不覆盖 summary.json
    agg = ge.write_summary(out_grounded, tmp_path, stem="summary_grounded", title="Grounded 复评")
    assert agg["G3p"]["HR"] == 0.0
    assert (tmp_path / "summary_grounded.json").exists() and not (tmp_path / "summary.json").exists()
    # load_system_scores 支持读取自定义文件名
    loaded = ge.load_system_scores(tmp_path, ["G0p", "G3p"], filename="scores_grounded.jsonl")
    assert len(loaded["G0p"]) == 1 and len(loaded["G3p"]) == 1


def test_write_summary_lists_g0p_in_order(tmp_path):
    scores = tmp_path / "scores.jsonl"
    ge.append_jsonl(scores, {"system": "G3p", "id": "q1", "KR": 0.95, "SC": 0.9, "CA": 1.0, "HR": 0.05})
    ge.append_jsonl(scores, {"system": "G3", "id": "q1", "KR": 0.9, "SC": 0.8, "CA": 1.0, "HR": 0.1})
    ge.append_jsonl(scores, {"system": "G0p", "id": "q1", "KR": 0.8, "SC": 0.7, "CA": 1.0, "HR": 0.1})
    ge.append_jsonl(scores, {"system": "G0", "id": "q1", "KR": 1.0, "SC": 0.5, "CA": 1.0, "HR": 0.0})
    ge.write_summary(scores, tmp_path)
    md = (tmp_path / "summary.md").read_text(encoding="utf-8")
    assert md.index("| G0 |") < md.index("G0′(G0p)") < md.index("| G3 |") < md.index("G3+(G3p)")


def test_g3p_prompt_aligns_prerequisite_instruction_with_g0p():
    g3p = ge.build_generation_messages("什么是 CIDR？", "G3p", context="### 【前置支架知识】\n片段1 …")[-1]["content"]
    assert "先回顾前置机理，再作答" in g3p
    assert "【前置支架知识】" in g3p
    assert "[片段N]" in g3p


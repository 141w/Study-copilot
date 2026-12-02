"""Phase C 编排核心：文件选择 / 作业计划 / 基线零漂移比对 单测（纯逻辑，无副作用）。"""

from __future__ import annotations

from pathlib import Path

from app.experimental.netqa import phase_c


def _mk(d: Path, names: list[str]) -> list[Path]:
    d.mkdir(parents=True, exist_ok=True)
    out = []
    for n in names:
        p = d / n
        p.write_text("x", encoding="utf-8")
        out.append(p)
    return out


def test_select_textbook_files(tmp_path):
    files = _mk(tmp_path, [
        "谢希仁 - 计算机网络（第8版） (2021, 电子工业出版社) - libgen.li.pdf",
        "计算机网络（第8版）-谢希仁释疑与习题解答（文字第8版 ) .pdf",
        "计算机网络导论_Dordal_开放教材.pdf",
    ])
    main = phase_c.select_textbook_main(files)
    qa = phase_c.select_textbook_qa(files)
    assert len(main) == 1 and "电子工业" in main[0].name
    assert len(qa) == 1 and "释疑" in qa[0].name


def test_build_ingest_jobs(tmp_path):
    tb = tmp_path / "01-教材"
    _mk(tb, [
        "谢希仁 - 计算机网络（第8版） (2021, 电子工业出版社).pdf",
        "计算机网络（第8版）-释疑与习题解答.pdf",
    ])
    jobs = phase_c.build_ingest_jobs(tmp_path, page_offset=0)
    by = {j["key"]: j for j in jobs}
    assert by["textbook_main"]["use_ed8_profile"] is True and by["textbook_main"]["qa_isolation"] is False
    assert by["textbook_qa"]["qa_isolation"] is True and len(by["textbook_qa"]["files"]) == 1
    assert by["syllabus"]["available"] is False and by["online"]["available"] is False
    assert by["syllabus"]["use_ed8_profile"] is False


def test_flatten_and_diff_results():
    base = {
        "dense": {"name": "M0", "recall_at_5": 0.5, "ndcg_at_10": 0.7, "avg_tokens": 100, "avg_latency_ms": 12, "total_elapsed_s": 8.0},
        "full": {"name": "M5", "recall_at_5": 0.46, "ndcg_at_10": 0.48, "avg_tokens": 1500, "avg_latency_ms": 20},
    }
    flat = phase_c.flatten_results(base)
    assert "dense.recall_at_5" in flat and "dense.avg_latency_ms" not in flat and "dense.name" not in flat
    assert "dense.total_elapsed_s" not in flat
    # 完全相同 -> 零漂移
    assert phase_c.diff_metric_results(base, base) == []
    # 指标变化 -> 检出（时延变化不检出）
    cur = {"dense": {**base["dense"], "recall_at_5": 0.51, "avg_latency_ms": 99}, "full": base["full"]}
    diffs = phase_c.diff_metric_results(base, cur)
    assert [d["key"] for d in diffs] == ["dense.recall_at_5"]
    # 缺失 mode -> missing
    diffs2 = phase_c.diff_metric_results(base, {"dense": base["dense"]})
    assert any(d["reason"] == "missing_current" for d in diffs2)


def test_phase_c_steps_contains_key_markers(tmp_path):
    _mk(tmp_path / "01-教材", ["谢希仁 - 计算机网络（第8版） (2021, 电子工业出版社).pdf"])
    steps = phase_c.phase_c_steps(tmp_path, page_offset=0, with_gen_eval=True)
    text = "\n".join(steps)
    assert "v1 基线留证" in text
    assert "第8版教材正书" in text
    assert "缺失" in text  # syllabus/online 缺失
    assert "生成层评测" in text


def test_prepare_eval_workdir_symlinks_questions(tmp_path):
    canon = tmp_path / "canon" / "netqa_eval_v1"
    canon.mkdir(parents=True)
    q = canon / "questions.jsonl"
    q.write_text('{"id":"1"}\n', encoding="utf-8")
    work = tmp_path / "work"
    d = phase_c.prepare_eval_workdir(work, q)
    assert (d / "questions.jsonl").exists()
    assert (d / "questions.jsonl").read_text(encoding="utf-8").strip() == '{"id":"1"}'
    assert phase_c.prepare_eval_workdir(work, q) == d


def test_summarize_preflight():
    assert phase_c.summarize_preflight([])["overall"] == "PASS"
    s = phase_c.summarize_preflight([
        {"name": "a", "status": "PASS"},
        {"name": "b", "status": "WARN"},
    ])
    assert s["overall"] == "WARN" and s["warn"] == 1 and s["pass"] == 1
    s2 = phase_c.summarize_preflight([
        {"name": "a", "status": "PASS"},
        {"name": "c", "status": "FAIL"},
    ])
    assert s2["overall"] == "FAIL" and s2["fail"] == 1



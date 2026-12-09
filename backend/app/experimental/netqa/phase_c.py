"""Phase C 一键编排核心（纯规划/选择/比对逻辑，供 CLI 与单测复用）。

职责：
  1) 选出「第8版正书 / 释疑」两类教材文件（排除 Dordal 英文辅助教材）；
  2) 生成五源入库作业清单（含 source_type / qa_isolation / 是否走 ed8 profile）；
  3) 抽取 netqa_eval 结果中的可比指标并比对 v1 基线零漂移（排除时延等易变项）。

真实执行（子进程、写库、跑模型）在 scripts/netqa_phase_c.py；这里只放可测的纯逻辑。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

V1_VERSIONS = "netqa_v3,netqa_exam_v1"
V2_VERSION = "netqa_v2_ed8"

#: v1 零漂移比对要排除的易变字段（时延随机器负载波动，不构成漂移）。
EXCLUDE_METRIC_KEYS = {"name", "avg_latency_ms", "avg_latency", "elapsed_ms", "total_elapsed_s", "total_elapsed"}


def select_textbook_main(files: list[Path]) -> list[Path]:
    """第8版正书：含 "第8版"、"电子工业"，且排除 "释疑" 与 "Dordal"。"""
    out = []
    for f in files:
        n = f.name
        if "第8版" in n and "电子工业" in n and "释疑" not in n and "Dordal" not in n:
            out.append(f)
    return sorted(out)


def select_textbook_qa(files: list[Path]) -> list[Path]:
    """释疑与习题解答：文件名含 "释疑"。"""
    return sorted(f for f in files if "释疑" in f.name)


def _ls(d: Path) -> list[Path]:
    if not d.exists() or not d.is_dir():
        return []
    return [p for p in d.iterdir() if p.is_file() and not p.name.startswith(".")]


def build_ingest_jobs(corpus_root: Path, page_offset: int = 0) -> list[dict[str, Any]]:
    """生成五源入库作业清单。

    textbook（正书/释疑）用显式 files（只收指定 PDF，避免混入 Dordal），并走 ed8 profile；
    syllabus/online 用整目录 corpus（不走 ed8 页过滤，避免误跳首页）。
    """
    root = Path(corpus_root)
    jobs: list[dict[str, Any]] = []

    tb_dir = root / "01-教材"
    tb_files = _ls(tb_dir)
    main_files = select_textbook_main(tb_files)
    qa_files = select_textbook_qa(tb_files)
    jobs.append({
        "key": "textbook_main", "label": "第8版教材正书", "source_type": "textbook",
        "qa_isolation": False, "use_ed8_profile": True, "page_offset": page_offset,
        "files": [str(p) for p in main_files], "corpus": None,
        "available": bool(main_files),
    })
    jobs.append({
        "key": "textbook_qa", "label": "释疑与习题解答", "source_type": "textbook",
        "qa_isolation": True, "use_ed8_profile": True, "page_offset": page_offset,
        "files": [str(p) for p in qa_files], "corpus": None,
        "available": bool(qa_files),
    })
    for key, label, sub, st in (
        ("syllabus", "教学大纲", "00-教学大纲", "syllabus"),
        ("online", "在线资源", "04-在线资源", "online"),
    ):
        d = root / sub
        jobs.append({
            "key": key, "label": label, "source_type": st,
            "qa_isolation": False, "use_ed8_profile": False, "page_offset": 0,
            "files": [], "corpus": str(d),
            "available": d.exists() and bool(_ls(d)),
        })
    return jobs


def flatten_results(results: dict[str, Any]) -> dict[str, float]:
    """把 netqa_eval results.json（mode -> {metrics}）压成 {"mode.metric": value}，剔除易变项。"""
    flat: dict[str, float] = {}
    for mode, metrics in (results or {}).items():
        if not isinstance(metrics, dict):
            continue
        for k, v in metrics.items():
            if k in EXCLUDE_METRIC_KEYS:
                continue
            if isinstance(v, bool):
                continue
            if isinstance(v, (int, float)):
                flat[f"{mode}.{k}"] = float(v)
    return flat


def diff_metric_results(
    baseline: dict[str, Any],
    current: dict[str, Any],
    tol: float = 1e-6,
) -> list[dict[str, Any]]:
    """比对两次 netqa_eval 结果，返回差异列表（空 = 零漂移）。"""
    b = flatten_results(baseline)
    c = flatten_results(current)
    diffs: list[dict[str, Any]] = []
    for key in sorted(set(b) | set(c)):
        if key not in c:
            diffs.append({"key": key, "baseline": b[key], "current": None, "reason": "missing_current"})
            continue
        if key not in b:
            diffs.append({"key": key, "baseline": None, "current": c[key], "reason": "missing_baseline"})
            continue
        if abs(b[key] - c[key]) > tol:
            diffs.append({"key": key, "baseline": b[key], "current": c[key], "reason": "changed"})
    return diffs


def summarize_preflight(checks: list[dict[str, Any]]) -> dict[str, Any]:
    """汇总 preflight 检查项：任一 FAIL -> overall FAIL；否则有 WARN -> WARN；否则 PASS。"""
    p = sum(1 for c in checks if c.get("status") == "PASS")
    w = sum(1 for c in checks if c.get("status") == "WARN")
    f = sum(1 for c in checks if c.get("status") == "FAIL")
    overall = "FAIL" if f else ("WARN" if w else "PASS")
    return {"overall": overall, "pass": p, "warn": w, "fail": f, "total": len(checks)}


def prepare_eval_workdir(work_dir: Path, canonical_questions: Path) -> Path:
    """为 netqa_eval 准备一个独立的产物目录（软链 questions.jsonl）。

    目的：让每次评测的结果写到独立目录，**绝不覆盖** canonical 的
    netqa_eval_v1/results.json（13 号基线留证），同时复用同一题集。
    """
    d = Path(work_dir) / "netqa_eval_v1"
    d.mkdir(parents=True, exist_ok=True)
    target = d / "questions.jsonl"
    if not target.exists() and Path(canonical_questions).exists():
        os.symlink(str(canonical_questions), str(target))
    return d


def phase_c_steps(
    corpus_root: Path,
    page_offset: int = 0,
    with_gen_eval: bool = False,
) -> list[str]:
    """给 --dry-run 用的人类可读步骤清单。"""
    jobs = build_ingest_jobs(corpus_root, page_offset)
    steps = ["1. v1 基线留证：netqa_eval --corpus-version " + V1_VERSIONS]
    idx = 2
    for j in jobs:
        st = "（缺失，跳过）" if not j["available"] else ""
        extra = []
        if j["use_ed8_profile"]:
            extra.append(f"profile=ed8 page_offset={j['page_offset']}")
        if j["qa_isolation"]:
            extra.append("qa_isolation")
        steps.append(f"{idx}. 入库 {j['label']}({j['source_type']}) {extra} {st}".strip())
        idx += 1
    steps.append(f"{idx}. 入库后复跑 v1 基线并与留证比对零漂移")
    idx += 1
    steps.append(f"{idx}. 评测 v2：netqa_eval --corpus-version {V2_VERSION}")
    idx += 1
    if with_gen_eval:
        steps.append(f"{idx}. 生成层评测：netqa_gen_eval --corpus-version {V2_VERSION} --user <账号>")
    return steps

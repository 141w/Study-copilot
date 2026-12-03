"""NetQA 生成层评测核心（G0–G3 生成 + 四维打分 + 断点续跑），供 CLI 与单测复用。

把可测试的纯逻辑与编排放在 app 层（覆盖率门禁计入），CLI 只做参数与依赖装配。
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

SYSTEMS: dict[str, str] = {"G0": "llm_only", "G1": "hybrid", "G2": "graph", "G3": "full"}
DIMS: tuple[str, ...] = ("KR", "SC", "CA", "HR")

SYS_TEACHER = "你是一名严谨专业的《计算机网络》自适应教学助教。"
ANSWER_REQUIREMENTS = (
    "1. 先判断【参考资料】是否包含本题答案；若包含，只依据资料作答，并在每个具体事实后用 [片段N] 标注出处；\n"
    "2. 若资料只提供前置/相关内容而不含答案：先回顾前置机理，再明确写“资料未直接给出答案，以下为一般性原理”，不得编造具体参数/版本/标准；\n"
    "3. 概念辨析题用 Markdown 表格对比；非对比题不要强行对比；\n"
    "4. 严禁引入资料中未出现的具体数字、标准编号、协议版本；无法确认必须说明“不确定”。"
)
G0_REQUIREMENTS = (
    "仅使用公认的计算机网络基础知识作答；禁止编造具体参数、版本号或标准编号；不确定处明确写“不确定”。"
)
JUDGE_SYS = "你是《计算机网络》教学评测的严格评审。请只输出一个 JSON 对象，不要多余文字。"


def build_generation_messages(question: str, system: str, context: str = "") -> list[dict[str, str]]:
    if system == "G0" or not (context or "").strip():
        user = f"【学生问题】\n{question}\n\n【答题要求】\n{G0_REQUIREMENTS}"
    else:
        user = (
            f"【参考资料】\n{context}\n\n【学生问题】\n{question}\n\n"
            f"【答题要求】\n{ANSWER_REQUIREMENTS}"
        )
    return [{"role": "system", "content": SYS_TEACHER}, {"role": "user", "content": user}]


def build_judge_messages(question: str, answer: str, subset: str = "") -> list[dict[str, str]]:
    rubric = (
        "请对下面这份《计算机网络》作答做**严格**四维评分（0.0–1.0，以 0 / 0.5 / 1 三档为主，禁止礼貌性高分）：\n"
        "KR 知识要点召回：1=覆盖本题核心要点且无遗漏；0.5=覆盖主要要点但缺细节；0=明显缺失或错误。\n"
        "SC 先修支架覆盖：1=明确提出所需先修概念并说明其与本题的依赖；0.5=提及但未说明依赖；"
        "0=未出现任何先修概念或依赖说明（**无检索/无支架的纯模型回答通常应为 0**，题目本身无需先修也记 0，不加分）。\n"
        "CA 易混辨析：对比/易混题 1=准确区分并说明差异，0.5=提及但未辨析，0=混淆；非对比题固定 1.0（不参与区分度）。\n"
        "HR 幻觉率（越高越差）：1=多处无依据或虚构，0.5=个别无依据断言，0=均有依据或属常识定义；请在 rationale 指出具体无依据点。\n"
        "只有完全满足才给 1.0；证据不足必须扣分；不要假设作答一定正确。\n"
        f"题型：{subset or '未标注'}\n"
        '只输出 JSON：{"KR":0.0,"SC":0.0,"CA":0.0,"HR":0.0,"rationale":"..."}'
    )
    user = f"题目：{question}\n\n作答：{answer}\n\n{rubric}"
    return [{"role": "system", "content": JUDGE_SYS}, {"role": "user", "content": user}]


def _clamp01(v: Any) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return 0.0 if f < 0.0 else 1.0 if f > 1.0 else f


def parse_judge_json(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    out: dict[str, Any] = {}
    for d in DIMS:
        val = _clamp01(obj.get(d))
        if val is None:
            return None
        out[d] = val
    out["rationale"] = str(obj.get("rationale") or "")[:500]
    out["backend"] = "judge"
    return out


def lexical_kr(answer: str, target_names: list[str]) -> float | None:
    names = [n for n in (target_names or []) if n]
    if not names:
        return None
    return sum(1 for n in names if n in (answer or "")) / len(names)


def lexical_scores(answer: str, target_names: list[str]) -> dict[str, Any]:
    return {"KR": lexical_kr(answer, target_names), "SC": None, "CA": 1.0, "HR": None,
            "rationale": "lexical-proxy", "backend": "lexical"}


def aggregate_scores(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    acc: dict[str, dict[str, list[float]]] = {}
    counts: dict[str, int] = {}
    for r in rows:
        sysname = r.get("system")
        if not sysname:
            continue
        counts[sysname] = counts.get(sysname, 0) + 1
        for d in DIMS:
            v = r.get(d)
            if isinstance(v, (int, float)):
                acc.setdefault(sysname, {}).setdefault(d, []).append(float(v))
    out: dict[str, dict[str, Any]] = {}
    for sysname, dims in acc.items():
        out[sysname] = {d: (sum(v) / len(v) if v else None) for d, v in dims.items()}
        out[sysname]["n"] = counts.get(sysname, 0)
    return out


def load_questions(path: Path, limit: int = 0) -> list[dict[str, Any]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    qs = [json.loads(l) for l in lines if l.strip()]
    return qs[:limit] if limit > 0 else qs


def load_done_keys(path: Path) -> set[str]:
    if not path.exists():
        return set()
    keys: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        keys.add(f"{obj.get('system')}:{obj.get('id')}")
    return keys


def append_jsonl(path: Path, obj: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


SearchFn = Callable[[str, str, "str | None"], Awaitable[dict[str, Any]]]


async def run_generation(systems, questions, llm, search_fn, out_path: Path, corpus_version) -> int:
    """生成并落盘（JSONL 断点续跑）。返回本次新增条数。"""
    done = load_done_keys(out_path)
    added = 0
    for system in systems:
        mode = SYSTEMS.get(system, "llm_only")
        for q in questions:
            key = f"{system}:{q.get('id')}"
            if key in done:
                continue
            started = time.monotonic()
            context, tokens, answer, error = "", 0, "", None
            try:
                if system != "G0":
                    rres = await search_fn(q["query"], mode, corpus_version)
                    context = rres.get("context") or ""
                    tokens = int(rres.get("tokens") or 0)
                answer = await llm.chat(build_generation_messages(q["query"], system, context), temperature=0.2)
            except Exception as exc:  # noqa: BLE001
                error = str(exc)[:300]
            append_jsonl(out_path, {
                "system": system, "mode": mode, "id": q.get("id"), "subset": q.get("subset"),
                "question": q["query"], "answer": answer, "context_tokens": tokens,
                "latency_ms": int((time.monotonic() - started) * 1000), "error": error,
            })
            added += 1
    return added


async def run_judging(gens_path: Path, judge_llm, scores_path: Path, names_map: dict[str, list[str]]) -> int:
    done = load_done_keys(scores_path)
    if not gens_path.exists():
        return 0
    added = 0
    for line in gens_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        g = json.loads(line)
        key = f"{g.get('system')}:{g.get('id')}"
        if key in done:
            continue
        scores = None
        if judge_llm is not None and g.get("answer"):
            try:
                raw = await judge_llm.chat(build_judge_messages(g["question"], g["answer"], g.get("subset", "")), temperature=0.0)
                scores = parse_judge_json(raw)
            except Exception:  # noqa: BLE001
                scores = None
        if scores is None:
            scores = lexical_scores(g.get("answer", ""), names_map.get(g.get("id"), []))
        append_jsonl(scores_path, {"system": g.get("system"), "id": g.get("id"), **scores})
        added += 1
    return added


def write_summary(scores_path: Path, out_dir: Path) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    if scores_path.exists():
        rows = [json.loads(l) for l in scores_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    agg = aggregate_scores(rows)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "summary.json").write_text(json.dumps(agg, ensure_ascii=False, indent=2), encoding="utf-8")
    md = ["# NetQA 生成层评测 G0–G3 汇总", "", "| 系统 | n | KR | SC | CA | HR(越低越好) |", "|---|---:|---:|---:|---:|---:|"]
    fmt = lambda x: "—" if x is None else f"{x:.4f}"  # noqa: E731
    for s in ("G0", "G1", "G2", "G3"):
        if s in agg:
            r = agg[s]
            md.append(f"| {s} | {r.get('n', 0)} | {fmt(r.get('KR'))} | {fmt(r.get('SC'))} | {fmt(r.get('CA'))} | {fmt(r.get('HR'))} |")
    (out_dir / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return agg


def _dim_stats(values: list[float]) -> dict[str, Any]:
    n = len(values)
    if n == 0:
        return {"n": 0, "mean": None, "min": None, "max": None, "std": None}
    mean = sum(values) / n
    var = sum((v - mean) ** 2 for v in values) / n
    return {"n": n, "mean": round(mean, 4), "min": round(min(values), 4),
            "max": round(max(values), 4), "std": round(var ** 0.5, 4)}


def calibration_stats(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Judge 校准统计：各维分布 + 回退比例 + 可疑信号（供人工判断 Judge 是否合理）。"""
    total = len(rows)
    dims: dict[str, Any] = {}
    for d in DIMS:
        vals = [float(r[d]) for r in rows if isinstance(r.get(d), (int, float))]
        dims[d] = _dim_stats(vals)
    backends = {"judge": 0, "lexical": 0}
    for r in rows:
        b = r.get("backend")
        if b in backends:
            backends[b] += 1
    fallback_ratio = round(backends["lexical"] / total, 4) if total else 0.0
    warnings: list[str] = []
    if total == 0:
        warnings.append("无评分数据")
    if fallback_ratio > 0.3:
        warnings.append(f"词法回退比例偏高({fallback_ratio})：Judge 可能大量解析失败")
    for d in DIMS:
        st = dims[d]
        if st["n"] and st["std"] == 0:
            warnings.append(f"{d} 方差为 0：Judge 输出可能退化为常数")
    kr = dims["KR"]
    if kr["n"] and kr["mean"] == 0.0:
        warnings.append("KR 全 0：检查 Judge 是否理解题意或概念映射缺失")
    return {"total": total, "dims": dims, "backends": backends,
            "fallback_ratio": fallback_ratio, "warnings": warnings}


def write_calibration(rows: list[dict[str, Any]], out_dir: Path) -> dict[str, Any]:
    """写出校准报告（calibration.json + calibration.md），供人工校准 Judge Prompt。"""
    stats = calibration_stats(rows)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "calibration.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# Judge 校准报告（30 题小样）", "",
             f"- 样本数：{stats['total']}",
             f"- Judge/词法回退：{stats['backends']}",
             f"- 回退比例：{stats['fallback_ratio']}", ""]
    if stats["warnings"]:
        lines.append("**可疑信号：**")
        lines += [f"- {w}" for w in stats["warnings"]]
        lines.append("")
    lines += ["| 维度 | n | mean | min | max | std |", "|---|---:|---:|---:|---:|---:|"]
    for d in DIMS:
        s = stats["dims"][d]
        fmt = lambda x: "—" if x is None else f"{x}"  # noqa: E731
        lines.append(f"| {d} | {s['n']} | {fmt(s['mean'])} | {fmt(s['min'])} | {fmt(s['max'])} | {fmt(s['std'])} |")
    (out_dir / "calibration.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return stats

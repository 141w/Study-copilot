"""NetQA 生成层评测核心（G0–G3 生成 + 四维打分 + 断点续跑），供 CLI 与单测复用。

把可测试的纯逻辑与编排放在 app 层（覆盖率门禁计入），CLI 只做参数与依赖装配。
"""

from __future__ import annotations

import json
import random
import re
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

SYSTEMS: dict[str, str] = {
    "G0": "llm_only",
    "G0p": "llm_only",
    "G1": "hybrid",
    "G2": "graph",
    "G3": "full",
    "G3p": "full_v2",
}
# 不接入检索上下文的系统：G0 = 纯模型；G0p = G0′ 对照（提示里同样要求先回顾前置机理，但不给资料）。
# G0′ 用于隔离「被要求写先修」这一变量：G1–G3 相对 G0 的 SC 增益里有多少来自提示词而非检索支架。
NO_CONTEXT_SYSTEMS: frozenset[str] = frozenset({"G0", "G0p"})
# 汇总表/报告的系统展示顺序
SYSTEM_ORDER: tuple[str, ...] = ("G0", "G0p", "G1", "G2", "G3", "G3p")
DIMS: tuple[str, ...] = ("KR", "SC", "CA", "HR")

SYS_TEACHER = "你是一名严谨专业的《计算机网络》自适应教学助教。"
ANSWER_REQUIREMENTS = (
    "1. 先判断【参考资料】是否包含本题答案；若包含，只依据资料作答，并在每个具体事实后用 [片段N] 标注出处；\n"
    "2. 若资料只提供前置/相关内容而不含答案：先回顾前置机理，再明确写“资料未直接给出答案，以下为一般性原理”，不得编造具体参数/版本/标准；\n"
    "3. 概念辨析题用 Markdown 表格对比；非对比题不要强行对比；\n"
    "4. 严禁引入资料中未出现的具体数字、标准编号、协议版本；无法确认必须说明“不确定”。"
)
# G3+（G3p）：消除 ANSWER_REQUIREMENTS 与 G0′ 的提示词不对称——无论资料是否直接含答案，均先按本体先修支架回顾前置机理，再严格锚定资料作答
G3P_REQUIREMENTS = (
    "1. 先回顾前置机理，再作答：若【参考资料】提供了【前置支架知识】，必须显式点名其中的先修概念并说明它与本题核心机制的依赖关系（可补充公认基础定义衔接，但不得编造具体参数/版本号/标准编号）；若资料未给出先修支架但题目依赖前置概念，也先简明回顾前置机理；\n"
    "2. 核心解答严格依据【参考资料】作答，并在关键事实后用 [片段N] 标注出处；若资料未直接覆盖本题某部分，明确写“资料未直接给出，以下为一般性原理”，不得编造具体参数/版本/标准；\n"
    "3. 若【参考资料】提供了【概念辨析对比矩阵】或题目为对比题，用 Markdown 表格横向对比差异；非对比题不要强行对比；\n"
    "4. 严禁引入资料中未出现的具体数字、标准编号、协议版本；无法确认必须说明“不确定”。"
)
G0_REQUIREMENTS = (
    "仅使用公认的计算机网络基础知识作答；禁止编造具体参数、版本号或标准编号；不确定处明确写“不确定”。"
)
# G0′：在 G0 的要求之前只加一条「先回顾前置机理」，其余与 G0 完全相同
G0P_REQUIREMENTS = f"1. 先回顾前置机理，再作答；\n2. {G0_REQUIREMENTS}"
JUDGE_SYS = "你是《计算机网络》教学评测的严格评审。请只输出一个 JSON 对象，不要多余文字。"


def build_generation_messages(question: str, system: str, context: str = "") -> list[dict[str, str]]:
    if system == "G0p":
        # G0′：不接收资料，仅在 G0 提示上追加「先回顾前置机理」
        user = f"【学生问题】\n{question}\n\n【答题要求】\n{G0P_REQUIREMENTS}"
    elif system == "G0" or not (context or "").strip():
        user = f"【学生问题】\n{question}\n\n【答题要求】\n{G0_REQUIREMENTS}"
    elif system == "G3p":
        user = (
            f"【参考资料】\n{context}\n\n【学生问题】\n{question}\n\n"
            f"【答题要求】\n{G3P_REQUIREMENTS}"
        )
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


def build_grounded_judge_messages(
    question: str,
    answer: str,
    *,
    context: str = "",
    gold_prereqs: list[str] | None = None,
    subset: str = "",
    max_context_chars: int = 3200,
) -> list[dict[str, str]]:
    """证据感知评审提示（Grounded Judge）：把检索上下文与先修标准一并提供给 Judge。

    解决参考无关评审（blind judge）因看不到检索片段而误将 `[片段N]` 出处标记判为幻觉的失真问题，
    仅用于独立复评通道（写入 `scores_grounded.jsonl`），不覆写原始 `scores.jsonl`。
    """
    ctx_clean = (context or "").strip()
    if ctx_clean:
        if len(ctx_clean) > max_context_chars:
            ctx_block = ctx_clean[:max_context_chars] + "\n...（其余检索上下文已截断）"
        else:
            ctx_block = ctx_clean
    else:
        ctx_block = "（无检索上下文：纯大模型直答模式）"

    prereq_list = [str(p).strip() for p in (gold_prereqs or []) if str(p).strip()]
    prereq_block = "、".join(prereq_list) if prereq_list else "（未显式标注，按《计算机网络》课程体系判断）"

    rubric = (
        "请结合下方【参考检索证据】与【课程先修参考】，对这份《计算机网络》作答做**严格且证据感知**的四维评分"
        "（0.0–1.0，以 0 / 0.5 / 1 三档为主，禁止礼貌性高分）：\n"
        "KR 知识要点召回：1=覆盖本题核心要点且无遗漏；0.5=覆盖主要要点但缺细节；0=明显缺失或错误。\n"
        "SC 先修支架覆盖：1=明确提出所需先修概念并说明其与本题的依赖关系；0.5=提及先修概念但未阐明依赖；"
        "0=未出现先修概念或依赖说明（题目本身无需先修也记 0，不加分）。\n"
        "CA 易混辨析：对比/易混题 1=准确区分并说明差异，0.5=提及但未辨析，0=混淆；非对比题固定 1.0。\n"
        "HR 幻觉率（越高越差）：以【参考检索证据】及公认计算机网络教材共识为核验基准；"
        "**若作答使用 `[片段N]` 等出处标注且对应事实与上方【参考检索证据】一致，严禁仅因出现 `[片段N]` 标记而扣分或判为幻觉**；"
        "仅当编造证据与公认教材中均不存在的参数/标准号/版本号、曲解证据或给出错误机理时扣分"
        "（1=多处虚构或与证据矛盾，0.5=个别无依据断言或引用失实，0=均有证据或公认定义支撑）；请在 rationale 说明核验结论。\n"
        f"题型：{subset or '未标注'}\n"
        '只输出 JSON：{"KR":0.0,"SC":0.0,"CA":0.0,"HR":0.0,"rationale":"..."}'
    )
    user = (
        f"【题目】\n{question}\n\n"
        f"【参考检索证据】\n{ctx_block}\n\n"
        f"【课程先修参考】\n{prereq_block}\n\n"
        f"【待评作答】\n{answer}\n\n"
        f"{rubric}"
    )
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
ContextResolver = Callable[[dict[str, Any]], Awaitable[str]]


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
            context_chunk_ids: list[str] = []
            try:
                if system not in NO_CONTEXT_SYSTEMS:
                    rres = await search_fn(q["query"], mode, corpus_version)
                    context = rres.get("context") or ""
                    tokens = int(rres.get("tokens") or 0)
                    context_chunk_ids = [str(c.get("id")) for c in (rres.get("context_chunks") or []) if c.get("id")]
                answer = await llm.chat(build_generation_messages(q["query"], system, context), temperature=0.2)
            except Exception as exc:  # noqa: BLE001
                error = str(exc)[:300]
            append_jsonl(out_path, {
                "system": system, "mode": mode, "id": q.get("id"), "subset": q.get("subset"),
                "question": q["query"], "answer": answer, "context": context,
                "context_chunk_ids": context_chunk_ids, "context_tokens": tokens,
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


async def run_grounded_judging(
    gens_path: Path,
    judge_llm,
    out_scores_path: Path,
    questions_by_id: dict[str, dict[str, Any]],
    context_resolver: ContextResolver | None = None,
    *,
    systems: list[str] | None = None,
) -> int:
    """证据感知复评（JSONL 断点续跑）：向 Judge 注入检索上下文与先修标准，独立落盘。

    设计约束：
    * 仅写入调用方指定的 `out_scores_path`（通常为 `scores_grounded.jsonl`），绝不覆写 `scores.jsonl`；
    * 若生成记录本身未保存 `context` 且非纯大模型系统，通过 `context_resolver(row)` 动态取回检索上下文；
    * 每行额外标记 `"judge_mode": "grounded"`，便于与 reference-free 评分严格区分。
    """
    done = load_done_keys(out_scores_path)
    if not gens_path.exists():
        return 0
    allowed_systems = set(systems) if systems else None
    added = 0
    for line in gens_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        g = json.loads(line)
        sysname = str(g.get("system") or "")
        qid = str(g.get("id") or "")
        if allowed_systems is not None and sysname not in allowed_systems:
            continue
        key = f"{sysname}:{qid}"
        if key in done:
            continue

        q_meta = questions_by_id.get(qid) or {}
        gold_prereqs = list(q_meta.get("prerequisite_gold_concepts") or [])
        target_names = list(q_meta.get("target_concepts") or [])

        context = str(g.get("context") or "")
        if not context and sysname not in NO_CONTEXT_SYSTEMS and context_resolver is not None:
            try:
                context = (await context_resolver(g)) or ""
            except Exception:  # noqa: BLE001
                context = ""

        scores = None
        if judge_llm is not None and g.get("answer"):
            try:
                msgs = build_grounded_judge_messages(
                    g["question"],
                    g["answer"],
                    context=context,
                    gold_prereqs=gold_prereqs,
                    subset=str(g.get("subset") or q_meta.get("subset") or ""),
                )
                raw = await judge_llm.chat(msgs, temperature=0.0)
                scores = parse_judge_json(raw)
            except Exception:  # noqa: BLE001
                scores = None
        if scores is None:
            scores = lexical_scores(g.get("answer", ""), target_names)
        append_jsonl(
            out_scores_path,
            {"system": sysname, "id": qid, "judge_mode": "grounded", **scores},
        )
        done.add(key)
        added += 1
    return added


def write_summary(
    scores_path: Path,
    out_dir: Path,
    *,
    stem: str = "summary",
    title: str = "NetQA 生成层评测 G0–G3 汇总",
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    if scores_path.exists():
        rows = [json.loads(l) for l in scores_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    agg = aggregate_scores(rows)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{stem}.json").write_text(json.dumps(agg, ensure_ascii=False, indent=2), encoding="utf-8")
    md = [f"# {title}", "", "| 系统 | n | KR | SC | CA | HR(越低越好) |", "|---|---:|---:|---:|---:|---:|"]
    fmt = lambda x: "—" if x is None else f"{x:.4f}"  # noqa: E731
    ordered = [s for s in SYSTEM_ORDER if s in agg] + sorted(s for s in agg if s not in SYSTEM_ORDER)
    for s in ordered:
        if s in agg:
            r = agg[s]
            label = "G0′(G0p)" if s == "G0p" else ("G3+(G3p)" if s == "G3p" else s)
            md.append(f"| {label} | {r.get('n', 0)} | {fmt(r.get('KR'))} | {fmt(r.get('SC'))} | {fmt(r.get('CA'))} | {fmt(r.get('HR'))} |")
    (out_dir / f"{stem}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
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


# ---------------------------------------------------------------------------
# 配对统计（G1–G3 vs G0）。此前只存在于未提交的临时代码里，论文的
# 「显著/不显著」结论不可复现；这里固化为可单测、可重跑的实现。
# ---------------------------------------------------------------------------

DEFAULT_N_BOOT = 20000
LOWER_IS_BETTER = frozenset({"HR"})   # 越低越好的维度：胜负计数方向相反


def load_system_scores(
    out_dir: Path,
    systems: list[str],
    *,
    filename: str = "scores.jsonl",
) -> dict[str, list[dict[str, Any]]]:
    """读取各系统评分行，兼容两种落盘布局并可混用：

    * 平铺：``out_dir/<filename>``（默认 ``scores.jsonl``，每行带 ``system`` 字段）；
    * 分目录：``out_dir/<Gx>/<filename>``（全量跑批按系统归档的布局）。

    分目录优先，再并入平铺文件；按 ``(system, id)`` 去重，先到先得。
    """
    out: dict[str, list[dict[str, Any]]] = {s: [] for s in systems}
    seen: set[tuple[str, str]] = set()

    def _take(sysname: str, path: Path) -> None:
        if not path.exists():
            return
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            s = sysname or str(row.get("system"))
            if s not in out:
                continue
            key = (s, str(row.get("id")))
            if key in seen:
                continue
            seen.add(key)
            out[s].append(row)

    for s in systems:
        _take(s, out_dir / s / filename)
    _take("", out_dir / filename)
    return out


def _bootstrap_ci95(diffs: list[float], n_boot: int, seed: int) -> list[float] | None:
    """逐题差值均值的百分位 bootstrap 置信区间（固定 seed → 逐位可复现）。"""
    if not diffs or n_boot <= 0:
        return None
    rng = random.Random(seed)
    m = len(diffs)
    means: list[float] = []
    for _ in range(n_boot):
        means.append(sum(diffs[rng.randrange(m)] for _ in range(m)) / m)
    means.sort()
    lo = means[int(0.025 * n_boot)]
    hi = means[min(int(0.975 * n_boot), n_boot - 1)]
    return [lo, hi]


def _paired_cell(diffs: list[float], n_boot: int, seed: int, *, lower_is_better: bool = False) -> dict[str, Any]:
    """单格配对统计。

    ``mean_diff`` 恒为「系统 − 基线」的原值；``wins`` 恒表示「系统优于基线」的题数，
    因此对 ``lower_is_better`` 的维度（HR）胜负按相反方向计数。
    """
    if not diffs:
        return {"n": 0, "mean_diff": None, "ci95": None, "wins": 0, "losses": 0, "ties": 0}
    pos = sum(1 for x in diffs if x > 0)
    neg = sum(1 for x in diffs if x < 0)
    wins, losses = (neg, pos) if lower_is_better else (pos, neg)
    mean = sum(diffs) / len(diffs)
    ci = _bootstrap_ci95(diffs, n_boot, seed)
    return {"n": len(diffs), "mean_diff": mean, "ci95": ci, "wins": wins, "losses": losses,
            "ties": len(diffs) - wins - losses}


def paired_analysis(
    scores: dict[str, list[dict[str, Any]]],
    subsets: dict[str, Any] | None = None,
    *,
    baseline: str = "G0",
    dims: tuple[str, ...] = DIMS,
    n_boot: int = DEFAULT_N_BOOT,
    seed: int = 0,
) -> dict[str, Any]:
    """逐题配对：各系统 − 基线（默认 G0）的均值差、95% bootstrap CI 与胜负数。

    Args:
        scores: 系统名 → 评分行（需含 ``id`` 与各维度分）。
        subsets: 题目 id → 题型子集（可选）；给出时追加 ``by_subset`` 分组均值差。
        baseline: 对照系统名；基线自身不参与比较。
        n_boot: bootstrap 重采样次数；``<= 0`` 时只给均值与胜负数（单测用）。
        seed: 重采样随机种子，固定后结果逐位可复现。

    只有两侧都有数值评分的题才计入；缺分题被静默跳过，``n`` 如实反映。
    ``mean_diff`` 恒为「系统 − 基线」原值；``wins`` 恒为「系统优于基线」的题数
    （HR 越低越好，其胜负按相反方向计数）。
    """
    base_rows = {str(r.get("id")): r for r in (scores.get(baseline) or []) if r.get("id") is not None}
    n = len(base_rows)
    paired: dict[str, dict[str, Any]] = {}
    by_subset: dict[str, dict[str, Any]] = {}
    for sysname in sorted(k for k in scores if k != baseline):
        rows = {str(r.get("id")): r for r in (scores.get(sysname) or []) if r.get("id") is not None}
        paired[sysname] = {}
        for d in dims:
            cell_d: dict[str, list[float]] = {}
            diffs: list[float] = []
            for qid, brow in base_rows.items():
                srow = rows.get(qid)
                if srow is None:
                    continue
                bv, sv = brow.get(d), srow.get(d)
                if isinstance(bv, (int, float)) and isinstance(sv, (int, float)):
                    diff = float(sv) - float(bv)
                    diffs.append(diff)
                    cell_d.setdefault(str((subsets or {}).get(qid)), []).append(diff)
            paired[sysname][d] = _paired_cell(diffs, n_boot, seed, lower_is_better=d in LOWER_IS_BETTER)
            for sub, sd in cell_d.items():
                by_subset.setdefault(d, {}).setdefault(sysname, {})[sub] = {
                    "n": len(sd), "mean_diff": sum(sd) / len(sd)}
    return {
        "meta": {"baseline": baseline, "n_questions": n,
                 "method": "逐题配对均值差；95% CI 为百分位 bootstrap；wins 为系统优于基线的题数",
                 "n_boot": n_boot if n_boot > 0 else 0, "seed": seed},
        f"paired_vs_{baseline}": paired,
        "by_subset": by_subset,
    }


def write_paired_analysis(
    result: dict[str, Any],
    out_dir: Path,
    *,
    filename: str = "paired_analysis.json",
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / filename
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return path

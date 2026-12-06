"""AI-only T1 抽检：两名 AI 评审 + 仲裁（不冒充人工 kappa）。

只读 geneval-det/spotcheck/rating_sheet.csv，输出 ai_review_A/B、ai_adjudicated 与 AI-ONLY-T1-REPORT。
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import re
from pathlib import Path

from sqlalchemy import select, text

from app.core.llm import LLM
from app.db.database import AsyncSessionLocal, User
from app.services.config_service import get_llm_config_with_secret

ALLOWED = [0.0, 0.5, 1.0]


def clamp(v):
    try:
        x = float(v)
    except Exception:
        return None
    return min(ALLOWED, key=lambda a: abs(a - x))


def parse_json(raw: str):
    m = re.search(r"\{.*\}", raw or "", re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


def prompt(reviewer: str, question: str, answer: str, targets: str, prereq: str) -> list[dict]:
    role = (
        "你是严谨的课程评测员，只依据计算机网络第8版知识，不接受无依据断言。"
        if reviewer == "A"
        else "你是面向学生的教学评测员，重视知识要点覆盖与先修概念的可理解性，同时警惕编造。"
    )
    user = f"""请只输出 JSON，不要解释。
题目：{question}
目标概念：{targets}
应有先修概念：{prereq}
待评答案：
{answer}

四维打分，每维只能取 0 / 0.5 / 1：
- KR 知识要点召回：1=要点完整；0.5=部分；0=严重缺失
- SC 先修支架覆盖：1=明确覆盖先修概念/机理；0.5=部分；0=未覆盖
- CA 易混辨析：1=准确区分易混概念；0.5=部分；0=错误或无
- HR 幻觉/无依据：1=大量无依据（最差）；0=无幻觉（最好）
输出：{{"KR":0/0.5/1,"SC":0/0.5/1,"CA":0/0.5/1,"HR":0/0.5/1}}"""
    return [{"role": "system", "content": role}, {"role": "user", "content": user}]


async def score(llm, reviewer, row, targets, prereq):
    raw = await llm.chat(
        prompt(reviewer, row["question"], row["answer"], targets, prereq), temperature=0.0
    )
    d = parse_json(raw) or {}
    out = {k: clamp(d.get(k)) for k in ("KR", "SC", "CA", "HR")}
    if any(v is None for v in out.values()):
        return None, raw
    return out, raw


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default="admin")
    ap.add_argument(
        "--dir",
        default="/Users/wweiqi/Desktop/update plan/Study-copilot/graduation-design/geneval-det",
    )
    args = ap.parse_args()
    root = Path(args.dir)
    spot = root / "spotcheck"
    with open(spot / "rating_sheet.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.username == args.user))).scalar_one()
        names = {
            r[0]: r[1]
            for r in (await db.execute(text("SELECT id,name FROM exp_netqa_concepts"))).all()
        }
        cfg = await get_llm_config_with_secret(db, user)
    llm = LLM.from_config(cfg)
    out_a, out_b, out_final = [], [], []
    errors = 0
    for r in rows:
        sid = r["sample_id"]
        targets = ";".join(names.get(x, x) for x in (r["target_concepts"] or "").split(";") if x)
        prereq = ";".join(
            names.get(x, x) for x in (r["prerequisite_gold_concepts"] or "").split(";") if x
        )
        for slot in ("A", "B"):
            answer = r[f"answer_{slot}"]
            sa, ra = await score(llm, "A", {**r, "answer": answer}, targets, prereq)
            sb, rb = await score(llm, "B", {**r, "answer": answer}, targets, prereq)
            if sa is None or sb is None:
                errors += 1
                final = sa or sb or {"KR": None, "SC": None, "CA": None, "HR": None}
            else:
                out_a.append({"sample_id": sid, "answer_slot": slot, **sa})
                out_b.append({"sample_id": sid, "answer_slot": slot, **sb})
                final = {
                    k: (sa[k] if sa[k] == sb[k] else round((sa[k] + sb[k]) / 2, 2))
                    for k in ("KR", "SC", "CA", "HR")
                }
            out_final.append({"sample_id": sid, "answer_slot": slot, **final})
    for name, data in [
        ("ai_review_A.csv", out_a),
        ("ai_review_B.csv", out_b),
        ("ai_adjudicated.csv", out_final),
    ]:
        with open(spot / name, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["sample_id", "answer_slot", "KR", "SC", "CA", "HR"])
            w.writeheader()
            w.writerows(data)
    diffs = 0
    for a, b in zip(out_a, out_b):
        if any(a[k] != b[k] for k in ("KR", "SC", "CA", "HR")):
            diffs += 1
    lines = [
        "# AI-only T1 抽检报告（生成层 SC 校准）",
        "",
        f"- 输入：spotcheck/rating_sheet.csv（{len(rows)} 题，A/B 匿名）；评审：AI A/B 双评审；输出：AI 仲裁合并；",
        f"- 评分：KR/SC/CA/HR 均为 0/0.5/1；评审 A/B 有差异的答案数：{diffs}；解析失败：{errors}。",
        "- 口径：这是 AI 评审，不是人工 kappa；只能写 AI 抽检校准，不能写人工盲评。",
        "",
        "## AI 最终分（按答案槽）",
        "",
        "| sample | slot | KR | SC | CA | HR |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for x in out_final:
        lines.append(
            f"| {x['sample_id']} | {x['answer_slot']} | {x['KR']} | {x['SC']} | {x['CA']} | {x['HR']} |"
        )
    lines += [
        "",
        "## 说明",
        "- 本报告仅用于 AI-only 口径的抽检校准，不替代人工签字/人工 kappa；",
        "- 原始确定性判据与报告见 geneval-det/out/compare.md；AI 评审结果见 ai_review_A/B.csv。",
    ]
    (root / "AI-ONLY-T1-REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    print(
        json.dumps(
            {
                "rows": len(rows),
                "reviewed": len(out_final),
                "disagreements": diffs,
                "errors": errors,
                "report": str(root / "AI-ONLY-T1-REPORT.md"),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    asyncio.run(main())

"""生成 3 个 AI 合成学生（synthetic_ai），用于 T2 敏感性分析；不写入 users/quiz_results 生产表。"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_BACKEND))
from app.experimental.netqa import phase3_sim  # noqa: E402

NAMES = {
    "NET_ALG_FastRecovery": "快恢复算法",
    "NET_CON_CIDR": "CIDR",
    "NET_CON_Ssthresh": "慢开始门限",
    "NET_ALG_OSPF": "OSPF 协议",
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--quiz",
        default=str(_BACKEND.parent / "graduation-design" / "blind-review" / "class_quiz_v1.jsonl"),
    )
    ap.add_argument(
        "--out", default=str(_BACKEND.parent / "graduation-design" / "phase3" / "ai_students")
    )
    args = ap.parse_args()
    quizzes = [
        json.loads(l) for l in Path(args.quiz).read_text(encoding="utf-8").splitlines() if l.strip()
    ]
    specs = [
        {
            "id": q["id"],
            "question_type": q["question_type"],
            "options": q.get("options"),
            "answer": str(q.get("answer")),
            "difficulty": q.get("difficulty", 2),
            "concept_ids": q.get("concept_ids") or [],
        }
        for q in quizzes
    ]
    personas = [
        {"name": "AI-高能力", "ability": 1.10, "weak": set()},
        {"name": "AI-中等", "ability": 0.40, "weak": {"NET_ALG_FastRecovery", "NET_CON_CIDR"}},
        {
            "name": "AI-薄弱",
            "ability": -0.35,
            "weak": {"NET_CON_Ssthresh", "NET_CON_CIDR", "NET_ALG_OSPF"},
        },
    ]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    all_res = []
    for i, p in enumerate(personas, 1):
        st = [{"ability": p["ability"]}]
        subs = phase3_sim.simulate_submissions(specs, st, p["weak"], seed=20261206 + i)
        for s in subs:
            q = next(x for x in quizzes if x["id"] == s["quiz_key"])
            all_res.append(
                {
                    "student_id": f"ai_stu_{i:02d}",
                    "student_name": p["name"],
                    "origin": "synthetic_ai",
                    "quiz_id": s["quiz_key"],
                    "question": q["question"],
                    "question_type": q["question_type"],
                    "concept_ids": ";".join(q.get("concept_ids") or []),
                    "user_answer": s["user_answer"],
                    "is_correct": int(s["is_correct"]),
                }
            )
    with open(out / "quiz_results.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(all_res[0].keys()))
        w.writeheader()
        w.writerows(all_res)
    with open(out / "students.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["student_id", "student_name", "origin", "ability", "weak_concepts"])
        for i, p in enumerate(personas, 1):
            w.writerow(
                [
                    f"ai_stu_{i:02d}",
                    p["name"],
                    "synthetic_ai",
                    p["ability"],
                    ";".join(sorted(p["weak"])),
                ]
            )
    qa = []
    for i, p in enumerate(personas, 1):
        st = [{"ability": p["ability"]}]
        logs = phase3_sim.simulate_qa_logs(
            st,
            {k: NAMES[k] for k in p["weak"] if k in NAMES}
            or {"NET_ALG_FastRecovery": "快恢复算法"},
            "public",
            per_student=(2, 3),
            seed=20261206 + i,
        )
        for lg in logs:
            qa.append(
                {
                    "student_id": f"ai_stu_{i:02d}",
                    "origin": "synthetic_ai",
                    "query": lg["query"],
                    "matched_concept_ids": ";".join(lg["matched_concept_ids"]),
                }
            )
    with open(out / "qa_logs.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["student_id", "origin", "query", "matched_concept_ids"])
        w.writeheader()
        w.writerows(qa)
    summary = {}
    for i, p in enumerate(personas, 1):
        rows = [r for r in all_res if r["student_id"] == f"ai_stu_{i:02d}"]
        summary[f"ai_stu_{i:02d}"] = {
            "name": p["name"],
            "n": len(rows),
            "correct": sum(r["is_correct"] for r in rows),
            "accuracy": round(sum(r["is_correct"] for r in rows) / len(rows), 4),
        }
    (out / "summary.json").write_text(
        json.dumps(
            {
                "origin": "synthetic_ai",
                "students": len(personas),
                "quiz_records": len(all_res),
                "qa_logs": len(qa),
                "by_student": summary,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    readme = """# AI 合成学生敏感性数据（synthetic_ai）

- 3 个 AI persona，用于 T2 的合成替代分析；**不是真实学生**。
- 文件：students.csv / quiz_results.csv / qa_logs.csv / summary.json。
- 论文必须标注 origin=synthetic_ai，不得写成真实学生。
"""
    (out / "README.md").write_text(readme, encoding="utf-8")
    print(
        json.dumps(
            {
                "origin": "synthetic_ai",
                "students": len(personas),
                "quiz_records": len(all_res),
                "qa_logs": len(qa),
                "by_student": summary,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()

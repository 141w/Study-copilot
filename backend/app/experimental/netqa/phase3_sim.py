"""Phase 3 应用层模拟核心（纯逻辑，供脚本与单测复用）。

模拟 20 名学生答 18 题班级测验 + 生成问答日志（用于薄弱点双维预警）；
所有数据明确标注“模拟”，与真实学生数据分开。
"""

from __future__ import annotations

import math
import random
from typing import Any


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def make_students(n: int, seed: int = 42) -> list[dict[str, float]]:
    rng = random.Random(seed)
    return [{"ability": round(rng.gauss(0.45, 0.75), 3)} for _ in range(n)]


def simulate_submissions(
    quizzes: list[dict[str, Any]],
    students: list[dict[str, Any]],
    weak_concepts: set[str],
    seed: int = 42,
) -> list[dict[str, Any]]:
    """按能力×题目难度×概念薄弱生成作答（确定性：同 seed 同结果）。"""
    rng = random.Random(seed + 7)
    out: list[dict[str, Any]] = []
    for si, st in enumerate(students):
        for q in quizzes:
            concepts = set(q.get("concept_ids") or [])
            difficulty = float(q.get("difficulty") or 2)
            base = st["ability"] + 0.6 - 0.28 * difficulty
            if concepts & weak_concepts:
                base -= 1.35
            p = _sigmoid(base + rng.gauss(0.0, 0.25))
            correct = rng.random() < p
            if q.get("question_type") == "choice":
                opts = q.get("options") or {}
                if correct:
                    ans = str(q.get("answer") or "A")
                else:
                    wrong = [k for k in opts if k != q.get("answer")]
                    ans = rng.choice(wrong) if wrong else "?"
            else:
                ans = str(q.get("answer") or "") if correct else "未作答"
            out.append({"student_index": si, "quiz_key": q["id"], "user_answer": ans, "is_correct": bool(correct), "concepts": list(concepts)})
    return out


def simulate_qa_logs(
    students: list[dict[str, Any]],
    concept_names: dict[str, str],
    course_space_id: str,
    per_student: tuple[int, int] = (3, 8),
    seed: int = 42,
) -> list[dict[str, Any]]:
    rng = random.Random(seed + 11)
    weak = list(concept_names.items())
    logs: list[dict[str, Any]] = []
    for si in range(len(students)):
        k = rng.randint(per_student[0], per_student[1])
        for _ in range(k):
            cid, name = rng.choice(weak)
            logs.append({
                # seq：全局递增序号。同一学生会就同一概念重复提问，
                # 落库主键必须含序号，否则重复提问会撞键被吞掉（曾致 105 条只入库 79 条）
                "seq": len(logs),
                "student_index": si,
                "course_space_id": course_space_id,
                "query": f"请解释一下{name}，以及它和相邻知识的区别",
                "matched_concept_ids": [cid],
                "scaffold_concept_ids": [],
                "mode": "full",
            })
    return logs

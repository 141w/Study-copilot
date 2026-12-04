"""Phase 3 模拟核心单测（确定性/边界）。"""

from app.experimental.netqa import phase3_sim

Q = [
    {"id": "Q01", "question_type": "choice", "options": {"A": "a", "B": "b"}, "answer": "A", "difficulty": 2, "concept_ids": ["C1"]},
    {"id": "Q02", "question_type": "short_answer", "options": None, "answer": "答案", "difficulty": 3, "concept_ids": ["C2"]},
]


def test_students_deterministic():
    a = phase3_sim.make_students(5, seed=1)
    b = phase3_sim.make_students(5, seed=1)
    assert a == b and len(a) == 5


def test_submissions_deterministic_and_bounds():
    st = phase3_sim.make_students(3, seed=2)
    r1 = phase3_sim.simulate_submissions(Q, st, {"C1"}, seed=2)
    r2 = phase3_sim.simulate_submissions(Q, st, {"C1"}, seed=2)
    assert r1 == r2 and len(r1) == 6
    assert all(isinstance(x["is_correct"], bool) for x in r1)


def test_weak_concepts_lower_accuracy():
    st = [{"ability": 0.5} for _ in range(80)]
    strong = phase3_sim.simulate_submissions(Q[:1], st, set(), seed=3)
    weak = phase3_sim.simulate_submissions(Q[:1], st, {"C1"}, seed=3)
    acc_s = sum(1 for r in strong if r["is_correct"]) / len(strong)
    acc_w = sum(1 for r in weak if r["is_correct"]) / len(weak)
    assert acc_w < acc_s


def test_qa_logs_shape():
    st = phase3_sim.make_students(4, seed=4)
    logs = phase3_sim.simulate_qa_logs(st, {"C1": "拥塞控制"}, "course1", seed=4)
    assert len(logs) >= 4 * 3
    assert all(lg["matched_concept_ids"] == ["C1"] for lg in logs)

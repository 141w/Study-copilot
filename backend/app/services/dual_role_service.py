"""双端（教师/学生）聚合服务：学情看板、提问档案、测验发布与班级统计。

数据源：exp_netqa_qa_logs（提问知识点）∪ quiz_results/quizzes（错题）∪
users（班级/角色）。所有按班级的聚合仅在服务端做，绝不泄露学生个人笔记。

设计：函数直接接收 AsyncSession，便于单测；返回纯 dict，交给 router 包成 Schema。
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import Integer, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import User
from app.db.database import ExpNetqaQaLog, Quiz, QuizResult
from app.experimental.netqa.models import ExpNetqaConcept
from app.ontology.metrics_registry import (
    CLASS_CONCEPT_WEIGHTS,
    build_metric_result,
    get_metric_spec,
)

# 概念 id -> (name, section_path, concept_type) 缓存辅助


async def _concept_map(db: AsyncSession, ids: set[str]) -> dict[str, dict[str, Any]]:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    rows = (
        await db.execute(
            select(
                ExpNetqaConcept.id,
                ExpNetqaConcept.name,
                ExpNetqaConcept.section_path,
                ExpNetqaConcept.concept_type,
            ).where(ExpNetqaConcept.id.in_(list(ids)))
        )
    ).all()
    return {
        r[0]: {"name": r[1], "section_path": r[2], "concept_type": r[3]} for r in rows
    }


def _chapter_of(section_path: str | None) -> str:
    """section_path 形如 '第3章 数据链路层/3.2 差错检测' → 取首段作章节分组。"""
    if not section_path:
        return "未归类"
    return section_path.split("/")[0].strip() or "未归类"


def _since(days: int) -> datetime:
    return datetime.now(UTC).replace(tzinfo=None) - timedelta(days=max(1, days))


# ── 学生管理（T2）───────────────────────────────────────────────────────


async def list_students(
    db: AsyncSession,
    *,
    class_name: str | None = None,
    search: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    stmt = select(User).where(User.role == "student")
    if class_name:
        stmt = stmt.where(User.class_name == class_name)
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where((User.username.like(like)) | (User.email.like(like)))
    stmt = stmt.order_by(User.created_at.desc()).limit(limit).offset(offset)
    rows = (await db.execute(stmt)).scalars().all()

    out = []
    for u in rows:
        # 每个学生：答题数、错题数、提问数（三连聚合，量级小，可接受）
        total_ans = (
            await db.execute(
                select(func.count(QuizResult.id)).where(QuizResult.user_id == u.id)
            )
        ).scalar() or 0
        wrong_ans = (
            await db.execute(
                select(func.count(QuizResult.id)).where(
                    QuizResult.user_id == u.id, QuizResult.is_correct == False  # noqa: E712
                )
            )
        ).scalar() or 0
        qa_count = (
            await db.execute(
                select(func.count(ExpNetqaQaLog.id)).where(ExpNetqaQaLog.user_id == u.id)
            )
        ).scalar() or 0
        out.append(
            {
                "id": u.id,
                "username": u.username,
                "email": u.email,
                "role": getattr(u, "role", "student"),
                "student_no": getattr(u, "student_no", None),
                "class_name": getattr(u, "class_name", None),
                "is_active": u.is_active,
                "created_at": u.created_at.isoformat() if u.created_at else None,
                "quiz_total": int(total_ans),
                "quiz_wrong": int(wrong_ans),
                "qa_count": int(qa_count),
            }
        )
    return {"ok": True, "count": len(out), "items": out}


async def set_student_status(
    db: AsyncSession,
    student_id: str,
    *,
    is_active: bool | None = None,
    class_name: str | None = None,
) -> dict[str, Any]:
    u = await db.get(User, student_id)
    if u is None or getattr(u, "role", "student") != "student":
        return {"ok": False, "reason": "not_found"}
    if is_active is not None:
        u.is_active = is_active
    if class_name is not None:
        u.class_name = class_name
    await db.commit()
    return {"ok": True, "id": u.id, "is_active": u.is_active, "class_name": u.class_name}


async def get_student_profile(db: AsyncSession, student_id: str) -> dict[str, Any]:
    """单生画像（严格隐私：不含个人笔记，只含答题/提问聚合）。"""
    u = await db.get(User, student_id)
    if u is None or getattr(u, "role", "student") != "student":
        return {"ok": False, "reason": "not_found"}

    total_ans = (
        await db.execute(select(func.count(QuizResult.id)).where(QuizResult.user_id == u.id))
    ).scalar() or 0
    wrong_ans = (
        await db.execute(
            select(func.count(QuizResult.id)).where(
                QuizResult.user_id == u.id, QuizResult.is_correct == False  # noqa: E712
            )
        )
    ).scalar() or 0

    # 近期提问知识点
    logs = (
        await db.execute(
            select(ExpNetqaQaLog)
            .where(ExpNetqaQaLog.user_id == u.id)
            .order_by(ExpNetqaQaLog.created_at.desc())
            .limit(20)
        )
    ).scalars().all()
    concept_ids: set[str] = set()
    for lg in logs:
        for cid in (lg.matched_concept_ids or []):
            concept_ids.add(cid)
    cmap = await _concept_map(db, concept_ids)
    recent_concepts = [
        {"id": cid, "name": cmap.get(cid, {}).get("name", cid),
         "section_path": cmap.get(cid, {}).get("section_path")}
        for cid in list(concept_ids)[:15]
    ]

    return {
        "ok": True,
        "student": {
            "id": u.id,
            "username": u.username,
            "email": u.email,
            "student_no": getattr(u, "student_no", None),
            "class_name": getattr(u, "class_name", None),
            "is_active": u.is_active,
        },
        "stats": {
            "quiz_total": int(total_ans),
            "quiz_wrong": int(wrong_ans),
            "accuracy": round(
                ((total_ans - wrong_ans) / total_ans * 100) if total_ans else 0.0, 1
            ),
            "qa_count": len(logs),
        },
        "recent_question_concepts": recent_concepts,
        "recent_questions": [
            {"query": lg.query, "mode": lg.mode, "created_at": lg.created_at.isoformat() if lg.created_at else None}
            for lg in logs[:10]
        ],
    }


# ── 学情看板（T3）───────────────────────────────────────────────────────


async def question_concepts_analytics(
    db: AsyncSession, *, class_name: str | None = None, days: int = 30
) -> dict[str, Any]:
    """全班提问知识点热力图：按概念聚合提问频次 + 章节聚类。"""
    stmt = select(ExpNetqaQaLog).where(ExpNetqaQaLog.created_at >= _since(days))
    if class_name:
        stmt = stmt.where(ExpNetqaQaLog.class_name == class_name)
    logs = (await db.execute(stmt)).scalars().all()

    concept_freq: dict[str, int] = {}
    for lg in logs:
        ids = set((lg.matched_concept_ids or []) + (lg.scaffold_concept_ids or []))
        for cid in ids:
            concept_freq[cid] = concept_freq.get(cid, 0) + 1

    cmap = await _concept_map(db, set(concept_freq.keys()))
    by_concept = []
    chapter_agg: dict[str, int] = {}
    for cid, freq in sorted(concept_freq.items(), key=lambda x: -x[1]):
        info = cmap.get(cid, {})
        chapter = _chapter_of(info.get("section_path"))
        chapter_agg[chapter] = chapter_agg.get(chapter, 0) + freq
        by_concept.append(
            {
                "concept_id": cid,
                "name": info.get("name", cid),
                "section_path": info.get("section_path"),
                "chapter": chapter,
                "count": freq,
            }
        )
    by_chapter = [
        {"chapter": ch, "count": n}
        for ch, n in sorted(chapter_agg.items(), key=lambda x: -x[1])
    ]
    return {
        "ok": True,
        "class_name": class_name,
        "days": days,
        "total_questions": len(logs),
        "by_concept": by_concept[:50],
        "by_chapter": by_chapter,
    }


async def class_wrong_questions(
    db: AsyncSession, *, class_name: str | None = None, days: int = 30
) -> dict[str, Any]:
    """班级高频错题榜：按题目聚合错误次数（限定 assigned_class）。"""
    stmt = (
        select(
            Quiz.id,
            Quiz.question,
            Quiz.question_type,
            Quiz.concept_ids,
            func.count(QuizResult.id).label("wrong_count"),
        )
        .join(QuizResult, QuizResult.quiz_id == Quiz.id)
        .where(
            QuizResult.is_correct == False,  # noqa: E712
            QuizResult.submitted_at >= _since(days),
        )
        .group_by(Quiz.id)
        .order_by(func.count(QuizResult.id).desc())
        .limit(50)
    )
    if class_name:
        stmt = stmt.where(Quiz.assigned_class == class_name)
    rows = (await db.execute(stmt)).all()
    return {
        "ok": True,
        "class_name": class_name,
        "days": days,
        "items": [
            {
                "quiz_id": r[0],
                "question": (r[1] or "")[:200],
                "question_type": r[2],
                "concept_ids": r[3] or [],
                "wrong_count": int(r[4]),
            }
            for r in rows
        ],
    }


async def weak_alerts(
    db: AsyncSession, *, class_name: str | None = None, days: int = 30
) -> dict[str, Any]:
    """双维薄弱点预警：错误率(quiz) × 提问频次(qa_log) 按概念聚类。

    对每个概念：quiz_error = 该概念下错题数 / 该概念下答题总数；ask_freq = 提问命中次数。
    综合预警分 = 归一化错误率 * 0.6 + 归一化提问频次 * 0.4（双维加权，可解释）。
    """
    # quiz 维度（按 concept_ids 展开；概念在 JSON 列表里，逐题统计）
    q_stmt = (
        select(Quiz.id, Quiz.concept_ids, QuizResult.is_correct, QuizResult.submitted_at)
        .join(QuizResult, QuizResult.quiz_id == Quiz.id)
        .where(QuizResult.submitted_at >= _since(days))
    )
    if class_name:
        q_stmt = q_stmt.where(Quiz.assigned_class == class_name)
    q_rows = (await db.execute(q_stmt)).all()
    concept_total_weight: dict[str, float] = {}
    concept_wrong_weight: dict[str, float] = {}
    concept_total_count: dict[str, int] = {}
    concept_wrong_count: dict[str, int] = {}
    concept_quiz_ids: dict[str, set[str]] = {}
    concept_wrong_quiz_ids: dict[str, set[str]] = {}
    latest_data: datetime | None = None
    for quiz_id, concept_ids, is_correct, submitted_at in q_rows:
        if submitted_at is not None:
            timestamp = (
                submitted_at.replace(tzinfo=UTC)
                if submitted_at.tzinfo is None
                else submitted_at.astimezone(UTC)
            )
            latest_data = max(latest_data, timestamp) if latest_data else timestamp
        distinct_ids = {str(cid) for cid in (concept_ids or []) if cid}
        if not distinct_ids:
            continue
        contribution = 1.0 / len(distinct_ids)
        for cid in distinct_ids:
            concept_total_weight[cid] = concept_total_weight.get(cid, 0.0) + contribution
            concept_total_count[cid] = concept_total_count.get(cid, 0) + 1
            concept_quiz_ids.setdefault(cid, set()).add(quiz_id)
            if not is_correct:
                concept_wrong_weight[cid] = concept_wrong_weight.get(cid, 0.0) + contribution
                concept_wrong_count[cid] = concept_wrong_count.get(cid, 0) + 1
                concept_wrong_quiz_ids.setdefault(cid, set()).add(quiz_id)

    # qa 维度
    a_stmt = select(ExpNetqaQaLog).where(ExpNetqaQaLog.created_at >= _since(days))
    if class_name:
        a_stmt = a_stmt.where(ExpNetqaQaLog.class_name == class_name)
    logs = (await db.execute(a_stmt)).scalars().all()
    concept_ask: dict[str, int] = {}
    for lg in logs:
        if lg.created_at is not None:
            timestamp = (
                lg.created_at.replace(tzinfo=UTC)
                if lg.created_at.tzinfo is None
                else lg.created_at.astimezone(UTC)
            )
            latest_data = max(latest_data, timestamp) if latest_data else timestamp
        for cid in set((lg.matched_concept_ids or []) + (lg.scaffold_concept_ids or [])):
            concept_ask[cid] = concept_ask.get(cid, 0) + 1

    all_ids = set(concept_total_weight) | set(concept_ask)
    cmap = await _concept_map(db, all_ids)
    max_err = max(
        [
            concept_wrong_weight.get(c, 0.0) / concept_total_weight[c]
            for c in concept_total_weight
        ]
        or [1]
    ) or 1
    max_ask = max(list(concept_ask.values()) or [1]) or 1

    items = []
    metric_spec = get_metric_spec("class_concept_weak_alert")
    computed_at = datetime.now(UTC)
    data_as_of = latest_data or computed_at
    error_weight = CLASS_CONCEPT_WEIGHTS["error_rate"]
    ask_weight = CLASS_CONCEPT_WEIGHTS["ask_frequency"]
    for cid in all_ids:
        total_weight = concept_total_weight.get(cid, 0.0)
        wrong_weight = concept_wrong_weight.get(cid, 0.0)
        tot = concept_total_count.get(cid, 0)
        wrong = concept_wrong_count.get(cid, 0)
        distinct_count = len(concept_quiz_ids.get(cid, set()))
        err_rate = (wrong_weight / total_weight) if total_weight else 0.0
        ask = concept_ask.get(cid, 0)
        score = round(
            (err_rate / max_err) * error_weight * 100
            + (ask / max_ask) * ask_weight * 100,
            1,
        )
        metric_result = build_metric_result(
            metric_spec,
            grain=(class_name or "", cid, str(days)),
            value=score,
            data_as_of=data_as_of,
            computed_at=computed_at,
            visibility_scope=f"class:{class_name or 'all'}",
        )
        info = cmap.get(cid, {})
        items.append(
            {
                "concept_id": cid,
                "name": info.get("name", cid),
                "section_path": info.get("section_path"),
                "chapter": _chapter_of(info.get("section_path")),
                "error_rate": round(err_rate * 100, 1),
                "wrong_count": wrong,
                "total_count": tot,
                "quiz_distinct_count": distinct_count,
                "ask_count": ask,
                "alert_score": score,
                "metric": metric_result.as_dict(),
            }
        )
    items.sort(key=lambda x: -x["alert_score"])
    return {"ok": True, "class_name": class_name, "days": days, "items": items[:30]}


# ── 测验发布与班级统计（T5）────────────────────────────────────────────


async def quiz_stats(
    db: AsyncSession, *, class_name: str | None = None
) -> dict[str, Any]:
    """班级测验提交率与得分分布（按 assigned_class 聚合）。"""
    q_stmt = select(Quiz.id, Quiz.assigned_class)
    if class_name:
        q_stmt = q_stmt.where(Quiz.assigned_class == class_name)
    quizzes = (await db.execute(q_stmt)).all()
    quiz_ids = [r[0] for r in quizzes]
    if not quiz_ids:
        return {"ok": True, "class_name": class_name, "total_quizzes": 0, "items": []}

    # 每个测验的提交数 / 正确数
    rows = (
        await db.execute(
            select(
                QuizResult.quiz_id,
                func.count(QuizResult.id).label("submissions"),
                func.sum(func.cast(QuizResult.is_correct, Integer)).label("correct"),
            )
            .where(QuizResult.quiz_id.in_(quiz_ids))
            .group_by(QuizResult.quiz_id)
        )
    ).all()
    stat_map = {r[0]: {"submissions": int(r[1]), "correct": int(r[2] or 0)} for r in rows}
    items = []
    for qid, cls in quizzes:
        s = stat_map.get(qid, {"submissions": 0, "correct": 0})
        acc = (s["correct"] / s["submissions"] * 100) if s["submissions"] else 0.0
        items.append(
            {
                "quiz_id": qid,
                "assigned_class": cls,
                "submissions": s["submissions"],
                "correct": s["correct"],
                "accuracy": round(acc, 1),
            }
        )
    return {"ok": True, "class_name": class_name, "total_quizzes": len(quiz_ids), "items": items}


async def assign_quizzes(
    db: AsyncSession, *, quiz_ids: list[str], assigned_class: str, teacher_id: str
) -> dict[str, Any]:
    """把题目发布给班级（设置 assigned_class / created_by）。"""
    rows = (
        await db.execute(select(Quiz).where(Quiz.id.in_(quiz_ids)))
    ).scalars().all()
    found = {q.id for q in rows}
    for q in rows:
        q.assigned_class = assigned_class
        q.created_by = teacher_id
    await db.commit()
    return {
        "ok": True,
        "assigned_class": assigned_class,
        "assigned": [q.id for q in rows],
        "missing": [qid for qid in quiz_ids if qid not in found],
    }


# ── 学生端（S3 / S4）────────────────────────────────────────────────────


async def list_assignments(db: AsyncSession, student: User) -> dict[str, Any]:
    """学生「班级待办测验」：assigned_class == 本人 class_name 的题目。"""
    cls = getattr(student, "class_name", None)
    if not cls:
        return {"ok": True, "class_name": None, "items": [], "note": "未设置班级，无班级待办"}
    quizzes = (
        await db.execute(
            select(Quiz).where(Quiz.assigned_class == cls).order_by(Quiz.created_at.desc()).limit(200)
        )
    ).scalars().all()
    # 已作答集合
    done_ids = set(
        (
            await db.execute(
                select(QuizResult.quiz_id).where(QuizResult.user_id == student.id)
            )
        ).scalars().all()
    )
    items = [
        {
            "quiz_id": q.id,
            "question": q.question,
            "question_type": q.question_type,
            "options": q.options,
            "concept_ids": q.concept_ids or [],
            "done": q.id in done_ids,
            "created_at": q.created_at.isoformat() if q.created_at else None,
        }
        for q in quizzes
    ]
    return {"ok": True, "class_name": cls, "items": items}


async def student_qa_archive(db: AsyncSession, student: User) -> dict[str, Any]:
    """学生个人提问知识点档案：按本体章节/概念归类历史提问。"""
    logs = (
        await db.execute(
            select(ExpNetqaQaLog)
            .where(ExpNetqaQaLog.user_id == student.id)
            .order_by(ExpNetqaQaLog.created_at.desc())
            .limit(500)
        )
    ).scalars().all()
    concept_ids: set[str] = set()
    for lg in logs:
        for cid in (lg.matched_concept_ids or []):
            concept_ids.add(cid)
    cmap = await _concept_map(db, concept_ids)
    by_chapter: dict[str, dict[str, Any]] = {}
    for lg in logs:
        chapters = set()
        for cid in (lg.matched_concept_ids or []):
            chapters.add(_chapter_of(cmap.get(cid, {}).get("section_path")))
        if not chapters:
            chapters = {"未归类"}
        for ch in chapters:
            b = by_chapter.setdefault(ch, {"chapter": ch, "count": 0, "questions": []})
            b["count"] += 1
            if len(b["questions"]) < 8:
                b["questions"].append(
                    {"query": lg.query, "created_at": lg.created_at.isoformat() if lg.created_at else None}
                )
    return {
        "ok": True,
        "total": len(logs),
        "by_chapter": sorted(by_chapter.values(), key=lambda x: -x["count"]),
    }

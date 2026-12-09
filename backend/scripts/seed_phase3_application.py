"""Phase 3 应用层模拟数据种子（模拟学生，非真实）。

产出 quizzes(18) / sim_stu01-20 / quiz_results / exp_netqa_qa_logs 及 graduation-design/phase3 统计。

模拟学生口令：脚本里不再内置固定口令。用 --sim-password（或环境变量 PHASE3_SIM_PASSWORD）指定；
不给则每个账号换成随机口令（不保存、不打印），等于停用。真实学生接入前建议再加 --deactivate-sim。
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import random
import secrets
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_BACKEND))

from sqlalchemy import select, text  # noqa: E402

from app.db.database import (  # noqa: E402
    AsyncSessionLocal,
    CourseSpace,
    ExpNetqaQaLog,
    Quiz,
    QuizResult,
    User,
)
from app.experimental.netqa import phase3_sim  # noqa: E402
from app.services import dual_role_service  # noqa: E402
from app.utils.auth import get_password_hash, verify_password  # noqa: E402

NS = uuid.UUID('6ba7b811-9dad-11d1-80b4-00c04fd430c8')
WEAK = ['NET_ALG_FastRecovery', 'NET_ALG_FastRetransmit', 'NET_CON_Ssthresh', 'NET_CON_CongestionWindow',
        'NET_ALG_ARP', 'NET_CON_CIDR', 'NET_CON_NAT', 'NET_ALG_OSPF']


def uid(s: str) -> str:
    return str(uuid.uuid5(NS, s))


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--teacher', default='admin')
    ap.add_argument('--class-name', default='23计科1班')
    ap.add_argument('--students', type=int, default=20)
    ap.add_argument('--quiz-jsonl', default=str(_BACKEND.parent / 'graduation-design' / 'blind-review' / 'class_quiz_v1.jsonl'))
    ap.add_argument('--out', default=str(_BACKEND.parent / 'graduation-design' / 'phase3'))
    ap.add_argument('--seed', type=int, default=42)
    ap.add_argument('--replace-qa-logs', action='store_true',
                    help='重跑前清空本班模拟学生的问答日志再重建（不动真人提问）')
    ap.add_argument('--sim-password', default=os.environ.get('PHASE3_SIM_PASSWORD'),
                    help='模拟学生口令前缀（每账号再加用户名）。不给则换成随机口令，账号即无法登录')
    ap.add_argument('--deactivate-sim', action='store_true',
                    help='把模拟学生账号置为停用（真实学生接入前使用）')
    args = ap.parse_args()

    quizzes_src = [json.loads(l) for l in Path(args.quiz_jsonl).read_text(encoding='utf-8').splitlines() if l.strip()]
    now = datetime.utcnow()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    async with AsyncSessionLocal() as db:
        teacher = (await db.execute(select(User).where(User.username == args.teacher))).scalar_one()
        course = (await db.execute(select(CourseSpace).where(CourseSpace.user_id == teacher.id, CourseSpace.is_public_course.is_(True)))).scalars().first()
        course_id = course.id if course else None
        concept_names = {r[0]: r[1] for r in (await db.execute(text('SELECT id,name FROM exp_netqa_concepts'))).all()}

        quiz_rows = []
        for q in quizzes_src:
            qid = uid('phase3quiz:' + q['id'])
            row = await db.get(Quiz, qid)
            if row is None:
                row = Quiz(id=qid, document_id=None, question_type=q['question_type'], question=q['question'],
                           options=json.dumps(q.get('options'), ensure_ascii=False) if q.get('options') is not None else None,
                           answer=str(q.get('answer')), explanation=q.get('explanation'), created_by=teacher.id,
                           assigned_class=args.class_name, concept_ids=list(q.get('concept_ids') or []))
                db.add(row)
            quiz_rows.append(row)
        await db.flush()

        students = []
        rotated = deactivated = 0
        for i in range(args.students):
            uname = f'sim_stu{i+1:02d}'
            u = (await db.execute(select(User).where(User.username == uname))).scalar_one_or_none()
            # 口令不再硬编码：有 --sim-password 时统一为 <口令><用户名>（已有账号仅在口令不符时重置）；
            # 否则每账号随机，且不落盘不打印
            plain = (args.sim_password or secrets.token_urlsafe(24)) + uname
            if u is None:
                u = User(id=uid('phase3student:' + uname), username=uname, email=uname + '@phase3.local',
                         password_hash=get_password_hash(plain), role='student',
                         class_name=args.class_name, student_no=uname)
                db.add(u)
                rotated += 1
            elif not verify_password(plain, u.password_hash):
                u.password_hash = get_password_hash(plain)
                rotated += 1
            if args.deactivate_sim and u.is_active:
                u.is_active = False
                deactivated += 1
            students.append(u)
        await db.flush()

        specs = [{'id': q['id'], 'question_type': q['question_type'], 'options': q.get('options'),
                  'answer': str(q.get('answer')), 'difficulty': q.get('difficulty', 2),
                  'concept_ids': q.get('concept_ids') or []} for q in quizzes_src]
        params = phase3_sim.make_students(args.students, seed=args.seed)
        subs = phase3_sim.simulate_submissions(specs, params, set(WEAK), seed=args.seed)
        rng = random.Random(args.seed + 3)
        qid_map = {q['id']: uid('phase3quiz:' + q['id']) for q in quizzes_src}
        added = 0
        for sub in subs:
            rid = uid(f"phase3res:{sub['student_index']}:{sub['quiz_key']}")
            if await db.get(QuizResult, rid) is None:
                ts = now - timedelta(days=rng.randint(0, 20), minutes=rng.randint(0, 600))
                db.add(QuizResult(id=rid, quiz_id=qid_map[sub['quiz_key']], user_id=students[sub['student_index']].id,
                                  user_answer=sub['user_answer'], is_correct=sub['is_correct'], submitted_at=ts))
                added += 1

        names_weak = {cid: concept_names.get(cid, cid) for cid in WEAK if cid in concept_names}
        qa = phase3_sim.simulate_qa_logs(params, names_weak, course_id or '', seed=args.seed)
        if args.replace_qa_logs:
            # 主键规则变更后的重建开关：只清本班模拟学生的问答日志（不含真人提问）
            sim_ids = [s.id for s in students]
            if sim_ids:
                res = await db.execute(text('DELETE FROM exp_netqa_qa_logs WHERE user_id = ANY(:ids)'), {'ids': sim_ids})
                print(f'replaced qa_logs: removed {res.rowcount}')
        for lg in qa:
            # 主键 = 学生序号 + 日志序号（含 seq，重复提问同一概念不再撞键）
            lid = uid(f"phase3qa:{lg['student_index']}:{lg['seq']}")
            if await db.get(ExpNetqaQaLog, lid) is None:
                ts = now - timedelta(days=rng.randint(0, 20), minutes=rng.randint(0, 600))
                db.add(ExpNetqaQaLog(id=lid, user_id=students[lg['student_index']].id, course_space_id=course_id,
                                     class_name=args.class_name, query=lg['query'], mode='full', llm_only=False,
                                     corpus_version='netqa_v2_ed8', matched_concept_ids=lg['matched_concept_ids'],
                                     scaffold_concept_ids=[], has_contrast=False, latency_ms=rng.randint(300, 3000),
                                     created_at=ts))
        await db.commit()

        weak = await dual_role_service.weak_alerts(db, class_name=args.class_name, days=3650)
        stats = await dual_role_service.quiz_stats(db, class_name=args.class_name)

    payload = {'meta': {'mode': 'simulated', 'disclaimer': '全部为模拟学生数据，非真实学生', 'n_students': args.students,
                        'n_quizzes': len(quiz_rows), 'seed': args.seed, 'class_name': args.class_name,
                        'generated_at': now.isoformat()},
               'quiz_stats': stats, 'weak_alerts': weak}
    (out / 'application_data.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    lines = ['# Phase 3 应用层实证（模拟数据）', '', '> 由 scripts/seed_phase3_application.py 生成；全部为模拟学生数据，非真实学生。', '',
             f'- 班级：{args.class_name}；学生 {args.students} 名；题目 {len(quiz_rows)} 道；seed={args.seed}', '']
    lines.append('## 测验统计')
    for it in stats.get('items', []):
        lines.append(f"- {it['quiz_id'][:8]}...: 提交 {it['submissions']} 正确 {it['correct']} 正确率 {it['accuracy']}%")
    lines.append('')
    lines.append('## 薄弱点预警（错误率×提问频次）')
    for w in weak.get('items', [])[:10]:
        # 字段名以 dual_role_service.weak_alerts 的返回为准（曾用错键名，导致全列 None）
        lines.append(f"- {w.get('name') or w.get('concept_id')}: 错误率 {w.get('error_rate')} / 提问 {w.get('ask_count')} / 预警分 {w.get('alert_score')}")
    (out / 'weak_alerts.md').write_text(chr(10).join(lines) + chr(10), encoding='utf-8')

    with open(out / 'quiz_results.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['student', 'quiz', 'is_correct'])
        for sub in subs:
            w.writerow([f"sim_stu{sub['student_index']+1:02d}", sub['quiz_key'], int(sub['is_correct'])])
    print(json.dumps({'students': args.students, 'quizzes': len(quiz_rows), 'submissions_added': added,
                       'sim_password': 'provided' if args.sim_password else 'random-locked',
                       'passwords_rotated': rotated, 'deactivated': deactivated,
                      'qa_logs': len(qa), 'weak_top': (weak.get('items') or [])[:3]}, ensure_ascii=False))


if __name__ == '__main__':
    asyncio.run(main())

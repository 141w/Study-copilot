"""对 AI 双评审分歧项做第三 AI 仲裁（6 项）。"""

import argparse
import asyncio
import csv
import json
import re
from pathlib import Path

from sqlalchemy import select

from app.core.llm import LLM
from app.db.database import AsyncSessionLocal, User
from app.services.config_service import get_llm_config_with_secret

ALLOWED = [0.0, 0.5, 1.0]


def clamp(v):
    try:
        x = float(v)
    except Exception:
        return 0.5
    return min(ALLOWED, key=lambda a: abs(a - x))


def parse(raw):
    m = re.search(r"\{.*\}", raw or "", re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--dir",
        default="/Users/wweiqi/Desktop/update plan/Study-copilot/graduation-design/geneval-det",
    )
    ap.add_argument("--user", default="admin")
    args = ap.parse_args()
    root = Path(args.dir)
    spot = root / "spotcheck"
    with open(spot / "rating_sheet.csv", encoding="utf-8") as f:
        sheet = {r["sample_id"]: r for r in csv.DictReader(f)}
    with open(spot / "ai_review_A.csv", encoding="utf-8") as f:
        A = {(r["sample_id"], r["answer_slot"]): r for r in csv.DictReader(f)}
    with open(spot / "ai_review_B.csv", encoding="utf-8") as f:
        B = {(r["sample_id"], r["answer_slot"]): r for r in csv.DictReader(f)}
    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.username == args.user))).scalar_one()
        cfg = await get_llm_config_with_secret(db, user)
    llm = LLM.from_config(cfg)
    rows = []
    for key, ra in A.items():
        rb = B.get(key)
        if not rb:
            continue
        sid, slot = key
        if all(ra[k] == rb[k] for k in ("KR", "SC", "CA", "HR")):
            final = {k: ra[k] for k in ("KR", "SC", "CA", "HR")}
        else:
            ans = sheet[sid]["answer_" + slot]
            prompt = f"""题目：{sheet[sid]["question"]}\n答案：\n{ans}\n评审A={json.dumps({k: ra[k] for k in ("KR", "SC", "CA", "HR")}, ensure_ascii=False)}\n评审B={json.dumps({k: rb[k] for k in ("KR", "SC", "CA", "HR")}, ensure_ascii=False)}\n请按 KR/SC/CA/HR 四维做最终裁定，每维只能 0/0.5/1，只输出 JSON。"""
            raw = await llm.chat([{"role": "user", "content": prompt}], temperature=0.0)
            d = parse(raw) or {}
            final = {
                k: (
                    clamp(d.get(k))
                    if d.get(k) is not None
                    else clamp((float(ra[k]) + float(rb[k])) / 2)
                )
                for k in ("KR", "SC", "CA", "HR")
            }
        rows.append({"sample_id": sid, "answer_slot": slot, **final})
    with open(spot / "ai_adjudicated.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["sample_id", "answer_slot", "KR", "SC", "CA", "HR"])
        w.writeheader()
        w.writerows(rows)
    print("adjudicated", len(rows))


asyncio.run(main())

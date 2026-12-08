"""Wave-A2 覆盖：ingest_service（五源上传）+ actions（Palantir 6 Action / 护栏 / 审计）。
全部用 sqlite db_session 或 mock，不触真实 PG / 真实 embedding / 真实 LLM。
"""

from __future__ import annotations

import uuid
from contextlib import ExitStack
from unittest.mock import patch

import pytest

from app.db.database import ExpNetqaActionLog, User
from app.experimental.netqa import actions as act
from app.experimental.netqa import ingest_service as ing
from app.experimental.netqa.models import ExpNetqaConcept, ExpNetqaRelation


async def _mk_user(db, username="t1", role="teacher"):
    u = User(
        id=str(uuid.uuid4()),
        username=username,
        email=username + "@e.com",
        password_hash="x",
        role=role,
    )
    db.add(u)
    await db.commit()
    return u


async def _mk_concept(db, cid, ctype="CONCEPT"):
    db.add(ExpNetqaConcept(id=cid, name=cid, concept_type=ctype, aliases=[], status="active"))
    await db.commit()


async def _mk_relation(db, sid, tid, rtype, strength="weak", status="pending"):
    r = ExpNetqaRelation(
        id=f"{sid}->{tid}:{rtype}",
        source_id=sid,
        target_id=tid,
        relation_type=rtype,
        strength=strength,
        status=status,
        confidence=0.9,
    )
    db.add(r)
    await db.commit()
    return r


# ── ingest_service ───────────────────────────────────────────────────────────


class _FakeMod:
    called = False
    last_kwargs: dict = {}

    class VisionOCR:
        def __init__(self):
            pass

        def available(self):
            return True

    @staticmethod
    def resolve_profile_version(profile, version):
        return "netqa_v2_ed8" if profile == "ed8" and version == "netqa_v1" else version

    @staticmethod
    def make_page_filter(profile, offset=0):
        if profile != "ed8":
            return None
        return lambda p: p == 1

    @staticmethod
    def build_units(files, ocr, threshold, page_filter=None, max_pages=60, qa_isolation=False):
        _FakeMod.last_kwargs = {
            "page_filter": page_filter,
            "max_pages": max_pages,
            "qa_isolation": qa_isolation,
        }
        docs = [
            {
                "id": "d1",
                "user_id": "corpus",
                "filename": "f.txt",
                "source_type": "",
                "file_sha256": "x",
                "page_count": 1,
                "char_count": 5,
                "status": "ready",
            }
        ]
        units = [{"doc_id": "d1", "unit_type": "section", "ordinal": 1, "text": "hello"}]
        chunks = [{"doc_id": "d1", "content": "hello"}]
        return docs, units, chunks

    @staticmethod
    async def write_db(documents, units, chunks, version):
        _FakeMod.called = True


def test_ingest_meta_and_is_allowed():
    meta = ing.ingest_supported_meta()
    assert "textbook" in meta["source_types"]
    assert "pdf" in meta["extensions"]
    assert ing.is_allowed("a.PDF") is True
    assert ing.is_allowed("a.exe") is False
    assert ing.is_allowed("noext") is False


@pytest.mark.asyncio
async def test_ingest_validation_errors():
    with pytest.raises(ValueError):
        await ing.ingest_upload(
            filename="a.txt", content=b"x", source_type="exam", corpus_version="v"
        )
    with pytest.raises(ValueError):
        await ing.ingest_upload(
            filename="a.exe", content=b"x", source_type="textbook", corpus_version="v"
        )
    with pytest.raises(ValueError):
        await ing.ingest_upload(
            filename="a.txt", content=b"", source_type="textbook", corpus_version="v"
        )


@pytest.mark.asyncio
async def test_ingest_success_textbook_and_slides():
    with patch.object(ing, "_load_script_module", return_value=_FakeMod):
        res = await ing.ingest_upload(
            filename="chapter.txt", content=b"hello", source_type="textbook", corpus_version="v2"
        )
    assert res["ok"] and res["documents"] == 1 and res["units"] == 1 and res["chunks"] == 1
    assert _FakeMod.called
    with patch.object(ing, "_load_script_module", return_value=_FakeMod):
        res2 = await ing.ingest_upload(
            filename="deck.pptx", content=b"x", source_type="slides", corpus_version="v2"
        )
    assert res2["source_type"] == "slides"


@pytest.mark.asyncio
async def test_ingest_profile_ed8_passthrough():
    _FakeMod.last_kwargs = {}
    with patch.object(ing, "_load_script_module", return_value=_FakeMod):
        res = await ing.ingest_upload(
            filename="book.pdf",
            content=b"x",
            source_type="textbook",
            corpus_version="netqa_v1",
            profile="ed8",
            page_offset=3,
            qa_isolation=True,
        )
    assert res["profile"] == "ed8" and res["corpus_version"] == "netqa_v2_ed8"
    assert _FakeMod.last_kwargs["qa_isolation"] is True
    assert _FakeMod.last_kwargs["max_pages"] is None
    assert _FakeMod.last_kwargs["page_filter"] is not None
    with pytest.raises(ValueError):
        await ing.ingest_upload(
            filename="a.txt",
            content=b"x",
            source_type="textbook",
            corpus_version="v",
            profile="bogus",
        )


# ── actions: write_audit / list ──────────────────────────────────────────


@pytest.mark.asyncio
async def test_write_audit_and_list(db_session):
    u = await _mk_user(db_session)
    row = await act.write_audit(db_session, actor=u, action_type="X", payload={"k": 1})
    assert row.action_type == "X" and row.actor_role == "teacher"
    assert row.payload["constraint_versions"] == {"C1": "1.0.0", "C2": "1.0.0", "C3": "1.0.0"}
    listed = await act.list_action_logs(db_session, action_type="X")
    assert listed["count"] >= 1


# ── actions: ReviewRelationAction ────────────────────────────────────────


@pytest.mark.asyncio
async def test_review_relation_not_found_and_invalid(db_session):
    u = await _mk_user(db_session)
    r = await act.review_relation_action(db_session, actor=u, relation_id="nope", action="approve")
    assert r["ok"] is False
    with pytest.raises(act.ActionError):
        await act.review_relation_action(db_session, actor=u, relation_id="nope", action="bogus")


@pytest.mark.asyncio
async def test_review_relation_approve_reject_defer(db_session):
    u = await _mk_user(db_session)
    await _mk_concept(db_session, "A")
    await _mk_concept(db_session, "B")
    rel = await _mk_relation(db_session, "A", "B", "PrerequisiteOf", "weak")
    r1 = await act.review_relation_action(db_session, actor=u, relation_id=rel.id, action="defer")
    assert r1["new_status"] == "pending"
    r2 = await act.review_relation_action(db_session, actor=u, relation_id=rel.id, action="reject")
    assert r2["new_status"] == "rejected"
    r3 = await act.review_relation_action(
        db_session, actor=u, relation_id=rel.id, action="approve", note="ok"
    )
    assert r3["new_status"] == "active"


@pytest.mark.asyncio
async def test_review_relation_c1_block(db_session):
    u = await _mk_user(db_session)
    await _mk_concept(db_session, "S", "CONCEPT")
    await _mk_concept(db_session, "T", "CONCEPT")  # 非 STATE
    rel = await _mk_relation(db_session, "S", "T", "SolvesProblem")
    with pytest.raises(act.ActionError):
        await act.review_relation_action(db_session, actor=u, relation_id=rel.id, action="approve")


@pytest.mark.asyncio
async def test_review_relation_c3_block_on_candidate_approve(db_session):
    """已有 active PrerequisiteOf 时，approve 同对概念的 ContrastsWith 必须被 C3 护栏拦截并留审计。"""
    u = await _mk_user(db_session)
    await _mk_concept(db_session, "MAC")
    await _mk_concept(db_session, "ARP", "ALGORITHM")
    await _mk_relation(db_session, "MAC", "ARP", "PrerequisiteOf", "strong", status="active")
    cand = await _mk_relation(db_session, "ARP", "MAC", "ContrastsWith", "strong", status="pending")
    with pytest.raises(act.ActionError, match="C3"):
        await act.review_relation_action(db_session, actor=u, relation_id=cand.id, action="approve")
    logs = await act.list_action_logs(db_session, action_type="ReviewRelationAction")
    assert any(not x["validation_passed"] and "C3" in (x["error_msg"] or "") for x in logs["items"])


# ── actions: CurateConceptAction ─────────────────────────────────────────


@pytest.mark.asyncio
async def test_curate_concept_branches(db_session):
    u = await _mk_user(db_session)
    assert (await act.curate_concept_action(db_session, actor=u, concept_id="nope"))["ok"] is False
    await _mk_concept(db_session, "C1")
    with pytest.raises(act.ActionError):
        await act.curate_concept_action(db_session, actor=u, concept_id="C1", concept_type="BAD")
    r = await act.curate_concept_action(
        db_session,
        actor=u,
        concept_id="C1",
        concept_type="ALGORITHM",
        aliases=["x"],
        status="active",
    )
    assert r["ok"] and r["curated"]["concept_type"] == "ALGORITHM"
    with pytest.raises(act.ActionError):
        await act.curate_concept_action(db_session, actor=u, concept_id="C1", status="bogus")


@pytest.mark.asyncio
async def test_curate_concept_c1_guard(db_session):
    u = await _mk_user(db_session)
    await _mk_concept(db_session, "ST", "STATE")
    await _mk_concept(db_session, "SRC", "ALGORITHM")
    await _mk_relation(db_session, "SRC", "ST", "SolvesProblem", status="active")
    # 把被 SolvesProblem 指向的 ST 改成非 STATE 应被 C1 拦
    with pytest.raises(act.ActionError):
        await act.curate_concept_action(
            db_session, actor=u, concept_id="ST", concept_type="CONCEPT"
        )


# ── actions: T-Box propose/approve ───────────────────────────────────────


@pytest.mark.asyncio
async def test_propose_tbox_branches(db_session):
    u = await _mk_user(db_session)
    with pytest.raises(act.ActionError):
        await act.propose_and_approve_tbox_action(
            db_session, actor=u, kind="class", code_name="Concept", display_name="dup"
        )
    ok = await act.propose_and_approve_tbox_action(
        db_session,
        actor=u,
        kind="class",
        code_name="ProtoHdr",
        display_name="协议首部",
        auto_approve=True,
    )
    assert ok["status"] == "approved"


# ── actions: PublishOntologyAction ───────────────────────────────────────


@pytest.mark.asyncio
async def test_publish_ontology_violation_and_ok(db_session):
    u = await _mk_user(db_session)
    bad = {
        "concepts": 1,
        "relations": 0,
        "validation": {
            "rules": [{"rule": "C1", "passed": False, "violations": 2}],
            "total_violations": 2,
            "passed": False,
        },
        "inference": {},
        "inferred_total": 0,
        "cq_summary": {"fail": 0},
    }
    svc = __import__("app.experimental.netqa.service", fromlist=["x"])
    with patch.object(svc, "build_ontology_report", return_value=bad):
        with pytest.raises(act.ActionError):
            await act.publish_ontology_action(db_session, actor=u)
    good = {
        "concepts": 1,
        "relations": 0,
        "validation": {"rules": [], "total_violations": 0, "passed": True},
        "inference": {"r1": 1},
        "inferred_total": 1,
        "cq_summary": {"fail": 0},
    }
    with ExitStack() as st:
        st.enter_context(patch.object(svc, "build_ontology_report", return_value=good))
        st.enter_context(patch.object(svc, "export_ontology_files", return_value={"ok": True}))
        st.enter_context(patch.object(svc, "sync_ontology_to_neo4j", return_value={"status": "ok"}))
        res = await act.publish_ontology_action(db_session, actor=u)
    assert res["ok"] is True


# ── actions: SubmitQuizAndTrack ──────────────────────────────────────────


@pytest.mark.asyncio
async def test_submit_quiz_and_track(db_session):
    u = await _mk_user(db_session, role="student")
    qsvc = __import__("app.services.quiz_service", fromlist=["x"])
    with patch.object(qsvc, "submit_answer", return_value={"is_correct": True}):
        r = await act.submit_quiz_and_track_action(
            db_session, actor=u, quiz_id="q1", user_answer="A"
        )
    assert r["is_correct"] is True

    async def _boom(*a, **k):
        raise RuntimeError("x")

    with patch.object(qsvc, "submit_answer", side_effect=_boom):
        with pytest.raises(RuntimeError):
            await act.submit_quiz_and_track_action(
                db_session, actor=u, quiz_id="q1", user_answer="A"
            )


# ── actions: AskAndLogQA ─────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_ask_and_log_qa_action(db_session):
    u = await _mk_user(db_session, role="student")
    res = await act.ask_and_log_qa_action(
        db_session, actor=u, query="q", mode="full", llm_only=False
    )
    assert res["ok"] and res["qa_log_id"]

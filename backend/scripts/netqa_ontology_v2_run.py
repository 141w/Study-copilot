"""ontology_v2 批量跑批 CLI（Phase 1.1）：extract -> judge-pending -> export-sync -> intrinsic-eval。

复用既有 llm_extractor / llm_judge / reasoning / owl_exporter / neo4j_store / service，
薄编排 + JSONL 断点缓存 + --mock 冒烟 + --dry-run。CWD 无关。

用法：
  python scripts/netqa_ontology_v2_run.py --dry-run
  python scripts/netqa_ontology_v2_run.py --step extract --user <账号>
  python scripts/netqa_ontology_v2_run.py --step judge-pending --user <账号> --limit 50
  python scripts/netqa_ontology_v2_run.py --step export-sync
  python scripts/netqa_ontology_v2_run.py --step intrinsic-eval --gold <gold.jsonl>
  python scripts/netqa_ontology_v2_run.py --mock --step all
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.experimental.netqa import ontology_v2 as ov2  # noqa: E402

_REPO_ROOT = _BACKEND_ROOT.parent
ARTIFACT_DIR = Path(os.getenv("NETQA_ARTIFACT_DIR") or (_REPO_ROOT / "graduation-design" / "netqa_corpus" / "_derived"))
OUT = ARTIFACT_DIR / "phase_c" / "ontology_v2"
DEFAULT_DOMAIN_MANIFEST = _REPO_ROOT / "graduation-design" / "blind-review" / "review_manifest.json"


def _read_ids(path: Path) -> set[str]:
    ids: set[str] = set()
    if not path.exists():
        return ids
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        key = obj.get("key") or obj.get("id")
        if key:
            ids.add(str(key))
    return ids


def _read_domain_universe(path: Path) -> set[tuple[str, str, str]]:
    """从盲审 manifest 构造评审域三元组集合 ``(source_id, target_id, relation_type)``。

    manifest 为 dict（键 E001…）或 list；文件缺失 / 解析失败 / 条目不完整时
    返回空集，由调用方决定是否降级为全库口径。
    """
    if not path.exists():
        return set()
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, UnicodeDecodeError):
        return set()
    entries = manifest.values() if isinstance(manifest, dict) else manifest if isinstance(manifest, list) else []
    universe: set[tuple[str, str, str]] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        sid = entry.get("source_id")
        tid = entry.get("target_id")
        rtype = entry.get("relation_type") or entry.get("type")
        if sid and tid and rtype:
            universe.add((str(sid), str(tid), str(rtype)))
    return universe


def _append(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + chr(10))


async def _llm_for(user: str):
    from sqlalchemy import select

    from app.core.llm import LLM
    from app.db.database import AsyncSessionLocal, User
    from app.services.config_service import get_llm_config_with_secret

    async with AsyncSessionLocal() as db:
        u = (await db.execute(select(User).where(User.username == user))).scalar_one_or_none()
        if u is None:
            raise SystemExit("用户不存在：" + user)
        cfg = await get_llm_config_with_secret(db, u)
    return LLM.from_config(cfg)


async def step_annotate(args, out: Path) -> dict:
    """0-LLM：为 v2 切片做概念标注（写 exp_netqa_chunk_concepts），供检索评测算 Recall/PCR/DP。"""
    from sqlalchemy import delete, text

    from app.db.database import AsyncSessionLocal
    from app.experimental.netqa.models import ExpNetqaChunkConcept
    from app.experimental.netqa.ontology import Concept, ConceptIndex, annotate_chunks

    async with AsyncSessionLocal() as db:
        rows = (await db.execute(text(
            "SELECT c.id, c.unit_title, c.section_path, c.content "
            "FROM exp_netqa_chunks c JOIN exp_netqa_documents d ON d.id = c.document_id "
            "WHERE d.corpus_version = :v"
        ), {"v": args.corpus_version})).mappings().all()
        chunks = [dict(r) for r in rows]
        crows = (await db.execute(text("SELECT id, name, concept_type, aliases FROM exp_netqa_concepts"))).mappings().all()
        concepts = [Concept(id=r["id"], name=r["name"], type=r["concept_type"], aliases=tuple(r["aliases"] or ())) for r in crows]
        index = ConceptIndex.from_concepts(concepts)
        anns = annotate_chunks(chunks, index)
        ids = [c["id"] for c in chunks]
        for i in range(0, len(ids), 500):
            await db.execute(delete(ExpNetqaChunkConcept).where(ExpNetqaChunkConcept.chunk_id.in_(ids[i:i + 500])))
        for a in anns:
            db.add(ExpNetqaChunkConcept(chunk_id=a["chunk_id"], concept_id=a["concept_id"],
                                        occurrences=a["occurrences"], weight=a["weight"]))
        await db.commit()
    stats = {"chunks": len(chunks), "concepts": len(concepts), "annotations": len(anns),
             "avg_per_chunk": round(len(anns) / max(1, len(chunks)), 3)}
    (out / "annotate_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print("annotate:", json.dumps(stats, ensure_ascii=False))
    return stats


async def step_extract(args, out: Path) -> dict:
    from sqlalchemy import select, text

    from app.db.database import AsyncSessionLocal
    from app.experimental.netqa import llm_extractor as ex
    from app.experimental.netqa.models import ExpNetqaConcept, ExpNetqaRelation
    from app.experimental.netqa.tbox_service import get_approved_extensions

    llm = None if args.mock else await _llm_for(args.user)
    cache = out / "extract_cache.jsonl"
    done = _read_ids(cache)
    stats = {"batches": 0, "new_concepts": 0, "relations": 0, "skipped_relations": 0,
             "chunks": 0, "failed_batches": 0}
    concurrency = max(1, int(getattr(args, "concurrency", 4) or 1))
    retries = max(0, int(getattr(args, "retries", 1) or 0))
    sem = asyncio.Semaphore(concurrency)

    async def fetch(batch: list[dict], known: list[dict]) -> dict:
        async with sem:
            cand = await ex.extract_candidates_from_chunks(
                llm, batch, known, extensions=extensions
            )
            if not cand.get("concepts") and not cand.get("relations") and retries > 0:
                cand = await ex.extract_candidates_from_chunks(
                    llm, batch, known, extensions=extensions
                )
            return cand

    async with AsyncSessionLocal() as db:
        extensions = await get_approved_extensions(db)
        extension_key = json.dumps(
            {
                kind: sorted(items, key=lambda item: item["code_name"])
                for kind, items in extensions.items()
            },
            sort_keys=True, ensure_ascii=False,
        )
        rows = (await db.execute(text(
            "SELECT c.id, c.unit_title, c.section_path, c.content "
            "FROM exp_netqa_chunks c JOIN exp_netqa_documents d ON d.id = c.document_id "
            "WHERE d.corpus_version = :v ORDER BY c.document_id, c.unit_ordinal, c.seq"
        ), {"v": args.corpus_version})).mappings().all()
        chunks = [dict(r) for r in rows]
        if args.limit:
            chunks = chunks[: args.limit]
        stats["chunks"] = len(chunks)
        existing = [{"id": c.id, "name": c.name, "aliases": c.aliases or []}
                    for c in (await db.execute(select(ExpNetqaConcept))).scalars().all()]
        idx = ov2.build_name_index(existing)
        known = [{"id": c["id"], "name": c["name"]} for c in existing]
        bsize = ex.MAX_CHUNKS_PER_CALL
        pending: list[tuple[str, list[dict]]] = []
        for i in range(0, len(chunks), bsize):
            batch = chunks[i:i + bsize]
            # 审批增删后必须重抽，旧缓存不能继续放行已撤销的扩展类型。
            key = ov2.cache_key(*[c["id"] for c in batch], extension_key)
            if key in done:
                continue
            pending.append((key, batch))
        print(f"[extract] pending_batches={len(pending)} concurrency={concurrency}", flush=True)
        group = max(concurrency * 4, 8)
        for gstart in range(0, len(pending), group):
            g = pending[gstart:gstart + group]
            if args.mock:
                cands: list[dict] = [{"concepts": [], "relations": []} for _ in g]
            else:
                cands = list(await asyncio.gather(*[fetch(batch, known) for _, batch in g]))
            for (key, batch), cand in zip(g, cands):
                if not cand.get("concepts") and not cand.get("relations"):
                    stats["failed_batches"] += 1
                _append(cache, {"key": key, "n_chunks": len(batch),
                                "concepts": cand.get("concepts", []), "relations": cand.get("relations", [])})
                done.add(key)
                stats["batches"] += 1
                for c in cand.get("concepts", []):
                    name = str(c.get("name") or "").strip()
                    if not name or name in idx:
                        continue
                    cid = ov2.concept_id_for(name)
                    if await db.get(ExpNetqaConcept, cid) is None:
                        db.add(ExpNetqaConcept(id=cid, name=name, concept_type=c.get("type") or "CONCEPT",
                                               aliases=c.get("aliases") or [], status="pending"))
                        stats["new_concepts"] += 1
                    idx[name] = cid
                    known.append({"id": cid, "name": name})
                await db.flush()
                for r in cand.get("relations", []):
                    sid = idx.get(str(r.get("source") or ""))
                    tid = idx.get(str(r.get("target") or ""))
                    rtype = str(r.get("type") or "")
                    if not sid or not tid or not rtype:
                        stats["skipped_relations"] += 1
                        continue
                    rid = sid + "->" + tid + ":" + rtype
                    ev = ov2.match_evidence_chunk_ids(r.get("evidence_quote", ""), batch)
                    exi = await db.get(ExpNetqaRelation, rid)
                    if exi is None:
                        db.add(ExpNetqaRelation(id=rid, source_id=sid, target_id=tid, relation_type=rtype,
                                                strength="weak", status="pending", confidence=0.55,
                                                signal="llm_extract", evidence_chunk_ids=ev,
                                                evidence_quote=r.get("evidence_quote") or None))
                    elif not exi.evidence_chunk_ids:
                        exi.evidence_chunk_ids = ev
                    stats["relations"] += 1
            await db.commit()
            print(f"[extract] {gstart + len(g)}/{len(pending)} batches "
                  f"concepts={stats['new_concepts']} rel={stats['relations']} failed={stats['failed_batches']}", flush=True)
    (out / "extract_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print("extract:", json.dumps(stats, ensure_ascii=False))
    return stats


async def step_judge(args, out: Path) -> dict:
    if args.mock:
        stats = {"judged": 0, "confirm": 0, "reject": 0, "uncertain": 0, "no_evidence": 0, "failed": 0}
        print("judge-pending (mock): 跳过 DB 写回，仅演示", json.dumps(stats, ensure_ascii=False))
        return stats
    from sqlalchemy import select

    from app.db.database import AsyncSessionLocal
    from app.experimental.netqa import llm_judge as j
    from app.experimental.netqa import service as svc
    from app.experimental.netqa.models import ExpNetqaConcept, ExpNetqaRelation

    llm = await _llm_for(args.user)
    cache = out / "judge_cache.jsonl"
    done = _read_ids(cache)
    concurrency = max(1, int(getattr(args, "concurrency", 4) or 1))
    sem = asyncio.Semaphore(concurrency)
    stats = {"judged": 0, "confirm": 0, "reject": 0, "uncertain": 0, "no_evidence": 0, "failed": 0}

    async def judge_one(rel, ev):
        async with sem:
            return await j.judge_relation(
                llm, source_name=names.get(rel.source_id, rel.source_id),
                target_name=names.get(rel.target_id, rel.target_id),
                candidate_relation=rel.relation_type, evidence_chunks=ev,
            )

    async with AsyncSessionLocal() as db:
        q = select(ExpNetqaRelation).where(
            ExpNetqaRelation.status == "pending", ExpNetqaRelation.llm_verdict.is_(None)
        )
        if args.limit:
            q = q.limit(args.limit)
        rels = [r for r in (await db.execute(q)).scalars().all() if r.id not in done]
        cids = {r.source_id for r in rels} | {r.target_id for r in rels}
        names = {c.id: c.name for c in (await db.execute(select(ExpNetqaConcept).where(ExpNetqaConcept.id.in_(cids)))).scalars().all()} if cids else {}
        print(f"[judge] pending={len(rels)} concurrency={concurrency}", flush=True)
        group = max(concurrency * 4, 8)
        for gstart in range(0, len(rels), group):
            g = rels[gstart:gstart + group]
            ev_map = {}
            for rel in g:
                ev = await svc._load_evidence_chunks(db, rel.evidence_chunk_ids)
                ev_map[rel.id] = ev
                if not ev:
                    stats["no_evidence"] += 1
            verdicts = list(await asyncio.gather(*[judge_one(rel, ev_map[rel.id]) for rel in g]))
            for rel, verdict in zip(g, verdicts):
                fail = str(verdict.get("failure") or "")
                if fail.startswith("error") or fail == "timeout":
                    stats["failed"] += 1
                _append(cache, {"id": rel.id, **verdict})
                fields = j.verdict_to_relation_fields(verdict)
                rel.llm_verdict = fields.get("llm_verdict")
                rel.llm_reason = fields.get("llm_reason")
                rel.evidence_quote = fields.get("evidence_quote")
                rel.status = fields.get("status") or rel.status
                rel.confidence = float(fields.get("confidence") or 0.0)
                rel.strength = fields.get("strength") or rel.strength
                if fields.get("signal"):
                    rel.signal = fields["signal"]
                done.add(rel.id)
                stats["judged"] += 1
                v = fields.get("llm_verdict")
                if v in stats:
                    stats[v] += 1
            await db.commit()
            print(f"[judge] {gstart + len(g)}/{len(rels)} judged confirm={stats['confirm']} "
                  f"uncertain={stats['uncertain']} reject={stats['reject']} failed={stats['failed']}", flush=True)
    (out / "judge_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print("judge-pending:", json.dumps(stats, ensure_ascii=False))
    return stats


async def step_backfill_evidence(args, out: Path) -> dict:
    """为无证据的 pending 边回填端点相关切片，并重置待复判。"""
    from sqlalchemy import select, text

    from app.db.database import AsyncSessionLocal
    from app.experimental.netqa.models import ExpNetqaRelation

    async with AsyncSessionLocal() as db:
        rels = (await db.execute(select(ExpNetqaRelation).where(ExpNetqaRelation.status == "pending"))).scalars().all()
        targets = [r for r in rels if not r.evidence_chunk_ids]
        filled_ids: list[str] = []
        for r in targets:
            ids = (await db.execute(text(
                "SELECT chunk_id FROM exp_netqa_chunk_concepts WHERE concept_id IN (:a, :b) "
                "GROUP BY chunk_id ORDER BY count(DISTINCT concept_id) DESC, sum(weight) DESC LIMIT 3"
            ), {"a": r.source_id, "b": r.target_id})).scalars().all()
            if not ids:
                ids = (await db.execute(text(
                    "SELECT chunk_id FROM exp_netqa_chunk_concepts WHERE concept_id = :a ORDER BY weight DESC LIMIT 2"
                ), {"a": r.source_id})).scalars().all()
            if ids:
                r.evidence_chunk_ids = list(ids)
                r.llm_verdict = None
                r.llm_reason = None
                r.evidence_quote = None
                r.status = "pending"
                filled_ids.append(r.id)
        await db.commit()
    cache = out / "judge_cache.jsonl"
    if cache.exists() and filled_ids:
        keep = []
        for line in cache.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            obj = json.loads(line)
            if str(obj.get("id")) not in set(filled_ids):
                keep.append(line)
        cache.write_text("".join(x + chr(10) for x in keep), encoding="utf-8")
    stats = {"pending_total": len(rels), "no_evidence": len(targets), "backfilled": len(filled_ids),
             "still_empty": len(targets) - len(filled_ids)}
    (out / "backfill_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print("backfill-evidence:", json.dumps(stats, ensure_ascii=False))
    return stats


def _norm(s: str) -> str:
    import re
    import unicodedata
    t = unicodedata.normalize("NFKC", str(s or "")).lower()
    t = re.sub(r"[\s\-_/()（）\[\]{}、，,。.;:：·'\"“”]+", "", t)
    return t


async def step_dedupe(args, out: Path) -> dict:
    """概念去重合并（同名/别名归一）+ 关系去重（处理唯一约束冲突）。"""
    from sqlalchemy import text

    from app.db.database import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        rows = (await db.execute(text("SELECT id, name, aliases FROM exp_netqa_concepts"))).mappings().all()
        parent: dict[str, str] = {r["id"]: r["id"] for r in rows}
        meta = {r["id"]: (r["name"], list(r["aliases"] or [])) for r in rows}

        def find(x: str) -> str:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a: str, b: str) -> None:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

        key_owner: dict[str, str] = {}
        for r in rows:
            keys = [_norm(r["name"])] + [_norm(a) for a in (r["aliases"] or [])]
            for k in keys:
                if len(k) < 2:
                    continue
                if k in key_owner:
                    union(key_owner[k], r["id"])
                else:
                    key_owner[k] = r["id"]

        groups: dict[str, list[str]] = {}
        for r in rows:
            groups.setdefault(find(r["id"]), []).append(r["id"])
        remap: dict[str, str] = {}
        merged_groups = 0
        for _, ids in groups.items():
            if len(ids) < 2:
                continue
            merged_groups += 1
            rep = min(ids, key=lambda i: (i.startswith("NET_V2_"), i))
            aliases: set[str] = set()
            for i in ids:
                nm, al = meta[i]
                if i != rep and nm != meta[rep][0]:
                    aliases.add(nm)
                aliases.update(al)
            aliases.discard(meta[rep][0])
            for old in ids:
                if old != rep:
                    remap[old] = rep
            await db.execute(text("UPDATE exp_netqa_concepts SET aliases=:al WHERE id=:rep"),
                             {"al": json.dumps(sorted(aliases), ensure_ascii=False), "rep": rep})

        # chunk_concepts 重映射（先删冲突，再更新）
        for old, rep in remap.items():
            await db.execute(text("DELETE FROM exp_netqa_chunk_concepts a USING exp_netqa_chunk_concepts b "
                                  "WHERE a.chunk_id=b.chunk_id AND a.concept_id=:old AND b.concept_id=:rep"),
                             {"rep": rep, "old": old})
            await db.execute(text("UPDATE exp_netqa_chunk_concepts SET concept_id=:rep WHERE concept_id=:old"),
                             {"rep": rep, "old": old})

        # 关系重映射 + 去重（避开唯一约束）
        rels = (await db.execute(text("SELECT id, source_id, target_id, relation_type, status FROM exp_netqa_relations"))).mappings().all()
        keymap: dict[tuple, list[str]] = {}
        status_of = {r["id"]: r["status"] for r in rels}
        for r in rels:
            keymap.setdefault((r["source_id"], r["target_id"], r["relation_type"]), []).append(r["id"])
        rel_updated = 0
        rel_deleted = 0
        for r in rels:
            ns = remap.get(r["source_id"], r["source_id"])
            nt = remap.get(r["target_id"], r["target_id"])
            if ns == r["source_id"] and nt == r["target_id"]:
                continue
            tgt = (ns, nt, r["relation_type"])
            src = (r["source_id"], r["target_id"], r["relation_type"])
            others = [x for x in keymap.get(tgt, []) if x != r["id"]]
            if others:
                keep = others[0]
                if r["status"] == "active" and status_of.get(keep) != "active":
                    await db.execute(text("UPDATE exp_netqa_relations SET status='active', llm_verdict='confirm' WHERE id=:k"), {"k": keep})
                await db.execute(text("DELETE FROM exp_netqa_relations WHERE id=:x"), {"x": r["id"]})
                rel_deleted += 1
            else:
                await db.execute(text("UPDATE exp_netqa_relations SET source_id=:s, target_id=:t WHERE id=:x"),
                                 {"s": ns, "t": nt, "x": r["id"]})
                rel_updated += 1
                keymap[tgt] = otherstgt = keymap.get(tgt, [])
                otherstgt.append(r["id"])
                if src in keymap and r["id"] in keymap[src]:
                    keymap[src].remove(r["id"])
        # 删除孤立概念
        for old in remap:
            await db.execute(text("DELETE FROM exp_netqa_concepts WHERE id=:old"), {"old": old})
        await db.commit()
        stats = {"concept_groups_merged": merged_groups, "concepts_deleted": len(remap),
                 "relations_remapped": rel_updated, "relations_deduped": rel_deleted}
    (out / "dedupe_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print("dedupe:", json.dumps(stats, ensure_ascii=False))
    return stats


async def step_repair(args, out: Path) -> dict:
    """规则修复：C1 值域 / C2 反对称与无环 / C3 属性互斥；把违规边降级为 pending（保留痕迹）。"""
    from sqlalchemy import select

    from app.db.database import AsyncSessionLocal
    from app.experimental.netqa import ontology, reasoning
    from app.experimental.netqa.models import ExpNetqaConcept, ExpNetqaRelation

    async with AsyncSessionLocal() as db:
        rels = (await db.execute(select(ExpNetqaRelation).where(ExpNetqaRelation.status == "active"))).scalars().all()
        concepts = (await db.execute(select(ExpNetqaConcept))).scalars().all()
        cmap = {c.id: {"id": c.id, "type": c.concept_type} for c in concepts}

        def d(r) -> dict:
            return {"id": r.id, "source_id": r.source_id, "target_id": r.target_id,
                    "relation_type": r.relation_type, "strength": r.strength,
                    "confidence": r.confidence}

        before = reasoning.validate_all_constraints([d(r) for r in rels], cmap)
        demote: dict[str, str] = {}
        c1 = before["rules"][0]
        for v in c1["violations"]:
            if v.get("id"):
                demote[v["id"]] = "C1 target_not_state"
        c2 = before["rules"][1]
        for v in c2.get("asymmetric_violations", []):
            if v.get("id"):
                demote[v["id"]] = "C2 asymmetric"
        strong = [d(r) for r in rels if r.relation_type == "PrerequisiteOf" and r.strength == "strong" and r.id not in demote]
        kept_ids = {x["id"] for x in ontology.break_cycles(strong)}
        for x in strong:
            if x["id"] not in kept_ids:
                demote[x["id"]] = "C2 cycle"
        c3 = before["rules"][2]
        for v in c3["violations"]:
            pair = {v["source_id"], v["target_id"]}
            for r in rels:
                if r.relation_type == "ContrastsWith" and {r.source_id, r.target_id} == pair:
                    demote[r.id] = "C3 prereq_and_contrast"
        for rid, reason in demote.items():
            rel = next((r for r in rels if r.id == rid), None)
            if rel is not None:
                rel.status = "pending"
                rel.signal = "rule_repair"
                rel.llm_reason = reason
        await db.commit()
        active2 = (await db.execute(select(ExpNetqaRelation).where(ExpNetqaRelation.status == "active"))).scalars().all()
        after = reasoning.validate_all_constraints([d(r) for r in active2], cmap)
        stats = {"before_violations": before["total_violations"],
                 "demoted": len(demote),
                 "after_violations": after["total_violations"],
                 "after_detail": {x["rule"]: len(x["violations"]) for x in after["rules"]},
                 "active_relations": len(active2)}
    (out / "repair_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print("repair:", json.dumps(stats, ensure_ascii=False))
    return stats


async def step_export(args, out: Path) -> dict:
    from app.db.database import AsyncSessionLocal
    from app.experimental.netqa import service as svc

    out_dir = ARTIFACT_DIR / "netqa_owl_v2"
    res: dict = {}
    async with AsyncSessionLocal() as db:
        report = await svc.build_ontology_report(db)
        res["report"] = {"concepts": report.get("concepts"), "relations": report.get("relations"),
                         "validation": report.get("validation"), "cq_summary": report.get("cq_summary")}
        try:
            res["export"] = await svc.export_ontology_files(db, out_dir, include_pending=False)
        except Exception as exc:  # noqa: BLE001
            res["export"] = {"ok": False, "error": str(exc)[:200]}
        try:
            res["neo4j"] = await svc.sync_ontology_to_neo4j(db)
        except Exception as exc:  # noqa: BLE001
            res["neo4j"] = {"ok": False, "error": str(exc)[:200]}
    (out / "export_report.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print("export-sync: report/export/neo4j written ->", out / "export_report.json")
    return res


async def step_intrinsic(args, out: Path) -> dict:
    import logging

    from sqlalchemy import select

    from app.db.database import AsyncSessionLocal
    from app.experimental.netqa.models import ExpNetqaRelation

    logger = logging.getLogger("netqa.intrinsic")
    gold_path = Path(args.gold) if args.gold else (ARTIFACT_DIR / "phase_c" / "blind_review" / "gold_subgraph.jsonl")
    intrinsic_out = Path(getattr(args, "intrinsic_out", None) or (out / "intrinsic_eval.json"))

    if args.mock:
        metrics = {"B-Rule": ov2.prf1(set(), set()), "B-LLM": ov2.prf1(set(), set()), "B-Hybrid": ov2.prf1(set(), set())}
        intrinsic_out.parent.mkdir(parents=True, exist_ok=True)
        intrinsic_out.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
        print("intrinsic-eval (mock):", json.dumps(metrics, ensure_ascii=False))
        return metrics
    if not gold_path.exists():
        print("缺少金标子图：", gold_path, "（见 23 号模板；Phase 1.2 产出 gold_subgraph.jsonl）")
        return {}
    gold: set = set()
    for line in gold_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        o = json.loads(line)
        gold.add((o.get("source_id"), o.get("target_id"), o.get("relation_type") or o.get("type")))

    async with AsyncSessionLocal() as db:
        rows = (await db.execute(select(ExpNetqaRelation))).scalars().all()
    # 三个预测口径保持不变：B-Rule=未经过 LLM 复核；B-LLM=LLM 确认；B-Hybrid=规则+复核后 active
    preds = {
        "B-Rule": {(r.source_id, r.target_id, r.relation_type) for r in rows if r.llm_verdict is None},
        "B-LLM": {(r.source_id, r.target_id, r.relation_type) for r in rows if r.llm_verdict == "confirm"},
        "B-Hybrid": {(r.source_id, r.target_id, r.relation_type) for r in rows if r.status == "active"},
    }
    # 全库旧口径（unrestricted），保留作论文“修改前后”对照，不改预测口径本身
    legacy = {name: ov2.prf1(pred, gold) for name, pred in preds.items()}

    legacy_only = bool(getattr(args, "legacy_full_library", False))
    domain_arg = getattr(args, "domain", None)
    domain_path = Path(domain_arg) if domain_arg else DEFAULT_DOMAIN_MANIFEST
    universe: set = set()
    mode = "legacy_full_library"
    if legacy_only:
        logger.warning("按 --legacy-full-library 退回全库旧口径：预测集未与评审域求交")
        print("[warn] 全库旧口径（legacy_full_library）：分母为全库预测集，仅用于对照")
    else:
        universe = _read_domain_universe(domain_path)
        if universe:
            mode = "domain"
        else:
            logger.warning("评审域 manifest 缺失或为空（%s），降级为全库旧口径", domain_path)
            print(f"[warn] 评审域为空（{domain_path}），降级为全库旧口径")

    if mode == "domain":
        metrics = {name: ov2.eval_in_domain(pred, gold, universe) for name, pred in preds.items()}
    else:
        # 降级/兼容路径：沿用旧的全库数字，域内计数置 0
        metrics = {name: dict(legacy[name], universe_size=0, pred_in_domain=0, gold_in_domain=0)
                   for name, pred in preds.items()}

    gold_in_domain = len(gold & universe) if universe else len(gold)
    by_relation_type = {
        name: ov2.eval_by_relation_type(pred, gold, universe) for name, pred in preds.items()
    }
    hybrid_domain_pred = len(preds["B-Hybrid"] & universe) if universe else len(preds["B-Hybrid"])
    domain_bias_caveat = (
        f"评审域 {len(universe)} 条中 {hybrid_domain_pred} 条被 B-Hybrid 预测为 active，"
        "评审域几乎全是被预测为正的边；域内 P/R/F1 只能表述为“评审域内相对一致性”，"
        "不能当作系统绝对性能，也不能与文献 P/R/F1 直接横向比较。"
    )
    result: dict = dict(metrics)
    result["meta"] = {
        "mode": mode,
        "gold_path": str(gold_path),
        "domain_path": str(domain_path) if mode == "domain" else None,
        "universe_size": len(universe),
        "gold_in_domain": gold_in_domain,
        "pred_in_domain": {name: len(pred & universe) if universe else len(pred) for name, pred in preds.items()},
        "unrestricted_legacy": legacy,
        "by_relation_type": by_relation_type,
        "domain_bias_caveat": domain_bias_caveat,
    }
    intrinsic_out.parent.mkdir(parents=True, exist_ok=True)
    intrinsic_out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "blind_review_sample.csv").write_text(
        "edge_id,source_id,target_id,relation_type,verdict,evidence_readable,note" + chr(10), encoding="utf-8")
    print("intrinsic-eval:", json.dumps({k: v for k, v in result.items() if k != "meta"}, ensure_ascii=False))
    return result


async def main_async(args) -> int:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    steps = list(ov2.STEPS) if args.step == "all" else [args.step]
    for s in steps:
        if args.mock and s == "export-sync":
            print("export-sync (mock): 跳过 OWL 导出与 Neo4j 同步")
            continue
        if s == "annotate":
            await step_annotate(args, out)
        elif s == "backfill-evidence":
            await step_backfill_evidence(args, out)
        elif s == "dedupe":
            await step_dedupe(args, out)
        elif s == "repair":
            await step_repair(args, out)
        elif s == "extract":
            await step_extract(args, out)
        elif s == "judge-pending":
            await step_judge(args, out)
        elif s == "export-sync":
            await step_export(args, out)
        elif s == "intrinsic-eval":
            await step_intrinsic(args, out)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="ontology_v2 批量跑批")
    ap.add_argument("--step", default="all", choices=["all", "backfill-evidence", "dedupe", "repair", *ov2.STEPS])
    ap.add_argument("--user", default=None, help="已配置模型的用户名（extract/judge 真实跑批必填）")
    ap.add_argument("--corpus-version", default="netqa_v2_ed8")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--concurrency", type=int, default=4, help="抽取并发批次数")
    ap.add_argument("--retries", type=int, default=1, help="空结果批次重试次数")
    ap.add_argument("--gold", default=None, help="金标子图 JSONL（intrinsic-eval 用）")
    ap.add_argument("--domain", default=None,
                    help="盲审评审域 manifest JSON（默认 graduation-design/blind-review/review_manifest.json）；"
                         "与 --legacy-full-library 互斥，后者退回全库旧口径")
    ap.add_argument("--legacy-full-library", action="store_true",
                    help="忽略评审域，按全库预测集计算旧口径（仅用于修改前后对照）")
    ap.add_argument("--intrinsic-out", default=None,
                    help="intrinsic-eval 结果 JSON 输出路径（默认 <out>/intrinsic_eval.json）")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--mock", action="store_true", help="不连 LLM（仍连库）；extract 产出空候选，judge 只写 uncertain")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if args.dry_run:
        print("=== ontology_v2 跑批计划 ===")
        for i, s in enumerate(ov2.STEPS, 1):
            print(f"  {i}. --step {s}")
        print("产物目录：", args.out)
        print("顺序严格：extract -> judge-pending -> export-sync -> intrinsic-eval；dry-run 不写库不调模型")
        return 0
    if args.step in ("extract", "judge-pending") and not args.mock and not args.user:
        raise SystemExit("extract/judge-pending 真实跑批需 --user <账号>（或加 --mock）")
    return asyncio.run(main_async(args))


if __name__ == "__main__":
    raise SystemExit(main())

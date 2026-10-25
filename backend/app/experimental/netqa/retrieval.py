"""Experimental retrieval over exp_netqa_chunks.

The main ``pgvector_store.search()`` signature is untouched. This module is the
only retrieval entry point for the NetQA corpus and implements the v3 rules:

* dense search over retrievable chunks only (partial HNSW index);
* ±1 window expansion for continuous units (slide/page/section);
* no neighbor expansion for questions; comprehensive questions are expanded
  within the same unit (all seq) because the shared stem is already prefixed;
* token-budgeted, page-ordered context assembly.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.embedder import embedder
from app.db.database import AsyncSessionLocal

CONTINUOUS_UNITS = ("slide", "page", "section")


def _vec_literal(vec: Any) -> str:
    if hasattr(vec, "tolist"):
        vec = vec.tolist()
    return "[" + ",".join(str(float(x)) for x in vec) + "]"


async def search(
    query: str,
    *,
    top_k: int = 5,
    radius: int = 1,
    max_context_tokens: int = 1500,
    same_section_only: bool = True,
    session: AsyncSession | None = None,
) -> dict[str, Any]:
    """Return {"hits": [...], "context": str, "context_chunks": [...], "tokens": int}."""
    qvec = _vec_literal(await embedder.embed_query(query))
    own_session = session is None
    sess: AsyncSession = session if session is not None else AsyncSessionLocal()
    try:
        rows = (
            await sess.execute(
                text(
                    """
                    SELECT id, document_id, unit_type, unit_ordinal, seq,
                           unit_title, section_path, locator, content, token_count,
                           1 - (embedding <=> CAST(:qvec AS vector)) AS score
                    FROM exp_netqa_chunks
                    WHERE embedding IS NOT NULL
                      AND low_text = FALSE
                      AND duplicate_of IS NULL
                      AND subsumed_by IS NULL
                    ORDER BY embedding <=> CAST(:qvec AS vector)
                    LIMIT :k
                    """
                ),
                {"qvec": qvec, "k": top_k},
            )
        ).mappings().all()
        hits = [dict(r) for r in rows]
        hit_scores = {h["id"]: h["score"] for h in hits}

        context_chunks: list[dict[str, Any]] = []
        seen: set[str] = set()
        for hit in hits:
            unit_type = hit["unit_type"]
            if unit_type in CONTINUOUS_UNITS:
                lo = int(hit["unit_ordinal"]) - radius
                hi = int(hit["unit_ordinal"]) + radius
                params: dict[str, Any] = {
                    "doc": hit["document_id"],
                    "ut": unit_type,
                    "lo": lo,
                    "hi": hi,
                }
                section_clause = ""
                if same_section_only:
                    # NULL sections group with NULL; a non-NULL hit requires an
                    # exact section match. This makes the flag data-independent.
                    section_clause = "AND section_path IS NOT DISTINCT FROM :sp"
                    params["sp"] = hit.get("section_path")
                nrows = (
                    await sess.execute(
                        text(
                            f"""
                            SELECT id, document_id, unit_type, unit_ordinal, seq,
                                   unit_title, section_path, locator, content, token_count
                            FROM exp_netqa_chunks
                            WHERE document_id = :doc
                              AND unit_type = :ut
                              AND unit_ordinal BETWEEN :lo AND :hi
                              AND low_text = FALSE
                              AND duplicate_of IS NULL
                              AND subsumed_by IS NULL
                              {section_clause}
                            ORDER BY unit_ordinal, seq
                            """
                        ),
                        params,
                    )
                ).mappings().all()
                for r in nrows:
                    d = dict(r)
                    d["is_hit"] = d["id"] in hit_scores
                    d["score"] = hit_scores.get(d["id"])
                    if d["id"] not in seen:
                        seen.add(d["id"])
                        context_chunks.append(d)
            else:
                # question: no neighbor question; expand within the same question
                nrows = (
                    await sess.execute(
                        text(
                            """
                            SELECT id, document_id, unit_type, unit_ordinal, seq,
                                   unit_title, section_path, locator, content, token_count
                            FROM exp_netqa_chunks
                            WHERE document_id = :doc
                              AND unit_type = :ut
                              AND unit_ordinal = :ord
                              AND low_text = FALSE
                              AND duplicate_of IS NULL
                              AND subsumed_by IS NULL
                            ORDER BY seq
                            """
                        ),
                        {
                            "doc": hit["document_id"],
                            "ut": unit_type,
                            "ord": hit["unit_ordinal"],
                        },
                    )
                ).mappings().all()
                for r in nrows:
                    d = dict(r)
                    d["is_hit"] = d["id"] in hit_scores
                    d["score"] = hit_scores.get(d["id"])
                    if d["id"] not in seen:
                        seen.add(d["id"])
                        context_chunks.append(d)

        context_chunks.sort(
            key=lambda c: (
                c["document_id"],
                c["unit_type"],
                c["unit_ordinal"],
                c["seq"],
                0 if c.get("is_hit") else 1,
            )
        )
        selected: list[dict[str, Any]] = []
        used = 0
        for c in context_chunks:
            tokens = int(c.get("token_count") or 0)
            if selected and used + tokens > max_context_tokens:
                # Stop instead of skipping: a gap in page order is worse than a
                # shorter context. The first chunk is the only budget exemption,
                # so the actual hit is never lost.
                break
            selected.append(c)
            used += tokens
        context = "\n\n".join(c["content"] for c in selected)
        return {"hits": hits, "context": context, "context_chunks": selected, "tokens": used}
    finally:
        if own_session:
            await sess.close()

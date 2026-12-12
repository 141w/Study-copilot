"""Adaptive retrieval pipeline for the NetQA experimental channel.

Follows the specifications in `01-GRADUATION-THESIS-PLAN.md` §2/§4 and
`02-ENGINEERING-IMPLEMENTATION.md` §3.3:

1. Base retrieval:
   - "dense": Pure vector search (HNSW cosine distance) -> M0 baseline.
   - "hybrid": Dense + Lexical RRF fusion (k=60) with OR-token tsquery -> M1 baseline.
2. Query Entity Linking:
   - Matches grounded concepts directly from the question using ConceptIndex.
3. Topological Scaffolding (Scaffolding Retrieval):
   - Triggered under "scaffold" or "full" mode.
   - Traces active strong PrerequisiteOf relations upward (<= 2 hops).
   - Enforces 70% target + 30% scaffolding token budget allocation.
4. Concept Disambiguation Matrix:
   - Triggered under "contrast" or "full" mode.
   - Traces active ContrastsWith relations to retrieve paired concept slices.
   - Assembles structured Markdown comparison context.
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.embedder import embedder
from app.db.database import AsyncSessionLocal
from app.experimental.netqa.concept_index import (
    IndexSource,
    get_cached_concept_index,
    get_concept_index_for_session,
    invalidate_concept_index,
)
from app.experimental.netqa.ontology import ConceptIndex

CONTINUOUS_UNITS = ("slide", "page", "section")
RRF_K = 60

#: v1 基线语料版本。**实测值，非字面量 "v1"**：存量 20 篇文档由
#: `netqa_ingest.py --version` 写入，课件为 netqa_v3、真题为 netqa_exam_v1。
#: 把这里写成 "v1" 会让 M0–M5 复跑查不到任何数据。
V1_CORPUS_VERSIONS: tuple[str, ...] = ("netqa_v3", "netqa_exam_v1")

#: v2 五源课程全集版本。
V2_CORPUS_VERSION = "netqa_v2"


def normalize_corpus_versions(
    corpus_version: str | list[str] | tuple[str, ...] | None,
) -> list[str] | None:
    """把 corpus_version 入参归一化为列表（None = 不限版本）。

    接受 "a,b" 形式（URL/查询串友好）与列表/元组形式；
    "" / "all" / None 一律归一化为 None（不限版本，保持旧行为）。
    """
    if corpus_version is None:
        return None
    if isinstance(corpus_version, str):
        raw = corpus_version.strip()
        if not raw or raw.lower() == "all":
            return None
        items = [p.strip() for p in raw.split(",")]
    else:
        items = [str(p).strip() for p in corpus_version]
    cleaned = [p for p in items if p and p.lower() != "all"]
    return cleaned or None


def _version_clause(
    corpus_versions: list[str] | None,
) -> tuple[str, dict[str, Any]]:
    """生成 corpus_version 过滤子句与对应绑定参数。

    用 `= ANY(:corpus_versions)` 而非 `IN (...)`：异步驱动对 IN 展开支持不一，
    而 ANY(数组) 在 asyncpg 下稳定，且与现有 chunk_concepts 查询写法一致。
    """
    if not corpus_versions:
        return "", {}
    return "AND d.corpus_version = ANY(:corpus_versions)", {
        "corpus_versions": list(corpus_versions),
    }


def _vec_literal(vec: Any) -> str:
    if hasattr(vec, "tolist"):
        vec = vec.tolist()
    return "[" + ",".join(str(float(x)) for x in vec) + "]"


def _context_text(chunk: dict[str, Any]) -> str:
    """Prepend table header for row chunks if separated."""
    metadata = chunk.get("metadata") or {}
    header = metadata.get("table_header")
    if header and not metadata.get("contains_table_header"):
        return f"{header}\n{chunk['content']}"
    return chunk["content"]


def _build_or_tsquery(query: str) -> str:
    """Build an OR-joined tsquery to prevent AND-semantic silence on long queries."""
    # Extract chinese and english alphanumeric tokens (>= 2 chars)
    tokens = re.findall(r"[一-龥]{1,8}|[A-Za-z0-9_-]{2,16}", query)
    cleaned = [t.strip() for t in tokens if t.strip() and t.strip() not in ("什么", "如何", "为什么", "怎么", "区别", "是", "的", "与", "和")]
    if not cleaned:
        return "网络"
    return " | ".join(cleaned[:8])


async def _get_fts_config(sess: AsyncSession) -> str:
    configs = (await sess.execute(text("SELECT cfgname FROM pg_ts_config WHERE cfgname = 'zh'"))).scalar()
    return "zh" if configs else "simple"


async def search(
    query: str,
    *,
    mode: str = "dense",
    top_k: int = 5,
    radius: int = 1,
    max_context_tokens: int = 1500,
    same_section_only: bool = True,
    scaffold_budget_ratio: float = 0.3,
    scaffold_max_hops: int = 2,
    source_type: str | None = "slides",
    corpus_version: str | list[str] | tuple[str, ...] | None = None,
    concept_index_source: IndexSource = "file",
    session: AsyncSession | None = None,
    exact_search: bool = False,
    include_weak_scaffold: bool = False,
    document_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Adaptive retrieval over exp_netqa_chunks.

    Modes:
      - "dense": Pure HNSW vector search (M0 baseline).
      - "hybrid": Dense + Lexical RRF (k=60) (M1 baseline).
      - "graph": Hybrid + undirected 2-hop relation-graph expansion (70/30
        budget, all active relation types, no direction constraint) (M2 control).
      - "scaffold": Hybrid + Prerequisite DAG scaffolding (70/30 budget) (M4).
      - "contrast": Hybrid + ContrastsWith disambiguation matrix (M3).
      - "full": Complete pipeline (Hybrid + Scaffolding + Disambiguation) (M5).

    Args:
        corpus_version: 语料版本过滤。None = 不限版本（旧行为，回归安全）；
            V1_CORPUS_VERSIONS 或 "netqa_v3,netqa_exam_v1" = 锁死 v1 基线；
            "netqa_v2" = 只检索五源全集。详见 normalize_corpus_versions。
        concept_index_source: 实体链接用的概念索引来源。"file" = 静态种子词表
            （默认，v1 基准确定性复现）；"db" = 库内 status='active' 概念。
    """
    own_session = session is None
    sess: AsyncSession = session if session is not None else AsyncSessionLocal()
    corpus_versions = normalize_corpus_versions(corpus_version)
    _bind = getattr(sess, "get_bind", None)
    _dialect = getattr(getattr(_bind(), "dialect", None), "name", "") if callable(_bind) else ""
    validity_clause = " AND (valid_to IS NULL OR valid_to > now())" if _dialect == "postgresql" else ""

    # 确定性模式：关闭 ANN 索引扫描，强制 seqscan+排序（精确最近邻）。
    # 仅在 PostgreSQL 生效；用于评测基线可复现（HNSW 近似索引重建不保证逐位一致）。
    if exact_search:
        try:
            _bind = sess.get_bind()
            if getattr(getattr(_bind, "dialect", None), "name", "") == "postgresql":
                await sess.execute(text("SET LOCAL enable_indexscan = off"))
                await sess.execute(text("SET LOCAL enable_seqscan = on"))
        except Exception:
            pass

    try:
        # 1. Query Entity Linking
        c_index = await get_concept_index_for_session(sess, concept_index_source)
        query_concept_counts = c_index.match(query)
        query_concept_ids = sorted(query_concept_counts, key=lambda k: -query_concept_counts[k])

        # 2. Base Retrieval (Dense or Hybrid RRF)
        qvec = _vec_literal(await embedder.embed_query(query))
        source_filter = "AND (CAST(:source_type AS text) IS NULL OR d.source_type = CAST(:source_type AS text))"
        if document_ids:
            source_filter += " AND c.document_id = ANY(:document_ids)"
        version_clause, version_params = _version_clause(corpus_versions)
        source_filter = source_filter + version_clause

        if mode == "dense":
            sql = f"""
            SELECT c.id, c.document_id, c.unit_type, c.unit_ordinal, c.seq,
                   c.unit_title, c.section_path, c.locator, c.content, c.token_count, c.metadata,
                   1 - (c.embedding <=> CAST(:qvec AS vector)) AS score
            FROM exp_netqa_chunks c
            JOIN exp_netqa_documents d ON d.id = c.document_id
            WHERE c.embedding IS NOT NULL
              AND c.low_text = FALSE
              AND c.duplicate_of IS NULL
              AND c.subsumed_by IS NULL
              {source_filter}
            ORDER BY c.embedding <=> CAST(:qvec AS vector), c.id
            LIMIT :k
            """
            rows = (await sess.execute(text(sql), {
                "qvec": qvec, "k": top_k, "source_type": source_type, "document_ids": document_ids, **version_params,
            })).mappings().all()
            hits = [dict(r) for r in rows]
        else:
            # Hybrid RRF (vector + keyword)
            fts_cfg = await _get_fts_config(sess)
            or_tsquery = _build_or_tsquery(query)
            sql = f"""
            WITH vector_matches AS (
                SELECT c.id,
                       ROW_NUMBER() OVER (ORDER BY c.embedding <=> CAST(:qvec AS vector), c.id) AS v_rank
                FROM exp_netqa_chunks c
                JOIN exp_netqa_documents d ON d.id = c.document_id
                WHERE c.embedding IS NOT NULL
                  AND c.low_text = FALSE
                  AND c.duplicate_of IS NULL
                  AND c.subsumed_by IS NULL
                  {source_filter}
                LIMIT 40
            ),
            text_matches AS (
                SELECT c.id,
                       ROW_NUMBER() OVER (ORDER BY ts_rank(to_tsvector('{fts_cfg}', c.content), to_tsquery('{fts_cfg}', :tsq)) DESC, c.id) AS t_rank
                FROM exp_netqa_chunks c
                JOIN exp_netqa_documents d ON d.id = c.document_id
                WHERE to_tsvector('{fts_cfg}', c.content) @@ to_tsquery('{fts_cfg}', :tsq)
                  AND c.low_text = FALSE
                  AND c.duplicate_of IS NULL
                  AND c.subsumed_by IS NULL
                  {source_filter}
                LIMIT 40
            ),
            fused AS (
                SELECT COALESCE(v.id, t.id) AS id,
                       (COALESCE(1.0 / ({RRF_K} + v.v_rank), 0.0) +
                        COALESCE(1.0 / ({RRF_K} + t.t_rank), 0.0)) AS score
                FROM vector_matches v
                FULL OUTER JOIN text_matches t ON v.id = t.id
                ORDER BY score DESC, id
                LIMIT :k
            )
            SELECT c.id, c.document_id, c.unit_type, c.unit_ordinal, c.seq,
                   c.unit_title, c.section_path, c.locator, c.content, c.token_count, c.metadata,
                   f.score
            FROM fused f
            JOIN exp_netqa_chunks c ON c.id = f.id
            ORDER BY f.score DESC, f.id
            """
            try:
                rows = (await sess.execute(
                    text(sql),
                    {
                        "qvec": qvec, "tsq": or_tsquery, "k": top_k,
                        "source_type": source_type, "document_ids": document_ids, **version_params,
                    }
                )).mappings().all()
                hits = [dict(r) for r in rows]
            except Exception:
                # Safe fallback to pure vector if FTS error occurs
                fallback_sql = f"""
                SELECT c.id, c.document_id, c.unit_type, c.unit_ordinal, c.seq,
                       c.unit_title, c.section_path, c.locator, c.content, c.token_count, c.metadata,
                       1 - (c.embedding <=> CAST(:qvec AS vector)) AS score
                FROM exp_netqa_chunks c
                JOIN exp_netqa_documents d ON d.id = c.document_id
                WHERE c.embedding IS NOT NULL AND c.low_text = FALSE
                  AND c.duplicate_of IS NULL AND c.subsumed_by IS NULL
                  {source_filter}
                ORDER BY c.embedding <=> CAST(:qvec AS vector), c.id
                LIMIT :k
                """
                rows = (await sess.execute(text(fallback_sql), {
                    "qvec": qvec, "k": top_k, "source_type": source_type, "document_ids": document_ids, **version_params,
                })).mappings().all()
                hits = [dict(r) for r in rows]

        hit_scores = {h["id"]: h.get("score", 1.0) for h in hits}

        # Expand neighboring continuous units (+- radius)
        target_chunks: list[dict[str, Any]] = []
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
                    "source_type": source_type,
                    "document_ids": document_ids,
                    **version_params,
                }
                section_clause = ""
                if same_section_only:
                    section_clause = "AND section_path IS NOT DISTINCT FROM :sp"
                    params["sp"] = hit.get("section_path")

                nrows = (
                    await sess.execute(
                        text(
                            f"""
                            SELECT c.id, c.document_id, c.unit_type, c.unit_ordinal, c.seq,
                                   c.unit_title, c.section_path, c.locator, c.content, c.token_count, c.metadata
                            FROM exp_netqa_chunks c
                            JOIN exp_netqa_documents d ON d.id = c.document_id
                            WHERE c.document_id = :doc
                              AND c.unit_type = :ut
                              AND c.unit_ordinal BETWEEN :lo AND :hi
                              AND c.low_text = FALSE
                              AND c.duplicate_of IS NULL
                              AND c.subsumed_by IS NULL
                              {source_filter}
                              {section_clause}
                            ORDER BY c.unit_ordinal, c.seq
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
                        target_chunks.append(d)
            else:
                nrows = (
                    await sess.execute(
                        text(
                            f"""
                            SELECT c.id, c.document_id, c.unit_type, c.unit_ordinal, c.seq,
                                   c.unit_title, c.section_path, c.locator, c.content, c.token_count, c.metadata
                            FROM exp_netqa_chunks c
                            JOIN exp_netqa_documents d ON d.id = c.document_id
                            WHERE c.document_id = :doc
                              AND c.unit_type = :ut
                              AND c.unit_ordinal = :ord
                              AND c.low_text = FALSE
                              AND c.duplicate_of IS NULL
                              AND c.subsumed_by IS NULL
                              {source_filter}
                            ORDER BY c.seq
                            """
                        ),
                        {
                            "doc": hit["document_id"],
                            "ut": unit_type,
                            "ord": hit["unit_ordinal"],
                            "source_type": source_type,
                            "document_ids": document_ids,
                            **version_params,
                        },
                    )
                ).mappings().all()
                for r in nrows:
                    d = dict(r)
                    d["is_hit"] = d["id"] in hit_scores
                    d["score"] = hit_scores.get(d["id"])
                    if d["id"] not in seen:
                        seen.add(d["id"])
                        target_chunks.append(d)

        target_chunks.sort(
            key=lambda c: (
                c["document_id"],
                c["unit_type"],
                c["unit_ordinal"],
                c["seq"],
                0 if c.get("is_hit") else 1,
            )
        )

        # Fast path for baseline modes
        if mode in ("dense", "hybrid"):
            selected: list[dict[str, Any]] = []
            used = 0
            for c in target_chunks:
                context_text = _context_text(c)
                tokens = embedder.count_tokens(context_text)
                if selected and used + tokens > max_context_tokens:
                    break
                selected.append(c)
                used += tokens
            context = "\n\n".join(_context_text(c) for c in selected)
            return {
                "hits": hits,
                "context": context,
                "context_chunks": selected,
                "tokens": used,
                "mode": mode,
                "query_concepts": query_concept_ids,
                "scaffold_concepts": [],
                "contrast_pairs": [],
                "has_scaffold": False,
                "has_contrast": False,
            }

        # 3. Topological Scaffolding (modes: "scaffold", "full")
        scaffold_concepts: list[str] = []
        scaffold_chunks: list[dict[str, Any]] = []
        # 3b. Undirected graph expansion (mode: "graph") — M2 control group
        graph_concepts: list[str] = []

        if mode in ("scaffold", "full"):
            # Target concepts: from query or top hits
            active_target_concepts = set(query_concept_ids)
            if not active_target_concepts and hits:
                top_hit_ids = [h["id"] for h in hits[:2]]
                rows_cc = (await sess.execute(
                    text("SELECT DISTINCT concept_id FROM exp_netqa_chunk_concepts WHERE chunk_id = ANY(:chids)"),
                    {"chids": top_hit_ids}
                )).scalars().all()
                active_target_concepts.update(rows_cc)

            if active_target_concepts:
                # 1-hop predecessors（默认仅强先修以锁定 v1 基线；开启 include_weak_scaffold 时强先修优先并兜底 active 弱先修）
                strength_clause = "" if include_weak_scaffold else "AND strength = 'strong'"
                strength_order = (
                    "CASE WHEN strength = 'strong' THEN 0 ELSE 1 END, "
                    if include_weak_scaffold
                    else ""
                )
                hop1_rows = (await sess.execute(
                    text(
                        f"""
                        SELECT source_id, target_id, confidence
                        FROM exp_netqa_relations
                        WHERE target_id = ANY(:tids)
                          AND relation_type = 'PrerequisiteOf'
                          {strength_clause}
                          AND status = 'active'
                          {validity_clause}
                        ORDER BY {strength_order}confidence DESC, source_id, target_id
                        LIMIT 6
                        """
                    ),
                    {"tids": list(active_target_concepts)}
                )).mappings().all()

                hop1_sources = [r["source_id"] for r in hop1_rows if r["source_id"] not in active_target_concepts]

                # 2-hop predecessors (if configured)
                hop2_sources: list[str] = []
                if scaffold_max_hops >= 2 and hop1_sources:
                    hop2_rows = (await sess.execute(
                        text(
                            f"""
                            SELECT source_id, target_id, confidence
                            FROM exp_netqa_relations
                            WHERE target_id = ANY(:tids)
                              AND relation_type = 'PrerequisiteOf'
                              {strength_clause}
                              AND status = 'active'
                            ORDER BY {strength_order}confidence DESC, source_id, target_id
                            LIMIT 4
                            """
                        ),
                        {"tids": hop1_sources}
                    )).mappings().all()
                    hop2_sources = [r["source_id"] for r in hop2_rows if r["source_id"] not in active_target_concepts and r["source_id"] not in hop1_sources]

                scaffold_concepts = list(dict.fromkeys(hop2_sources + hop1_sources))[:4]

                if scaffold_concepts:
                    # Retrieve highest weighted chunks representing these prerequisite concepts
                    scaffold_c_rows = (await sess.execute(
                        text(
                            f"""
                            SELECT c.id, c.document_id, c.unit_type, c.unit_ordinal, c.seq,
                                   c.unit_title, c.section_path, c.locator, c.content, c.token_count, c.metadata,
                                   cc.weight AS score, cc.concept_id
                            FROM exp_netqa_chunk_concepts cc
                            JOIN exp_netqa_chunks c ON c.id = cc.chunk_id
                            JOIN exp_netqa_documents d ON d.id = c.document_id
                            WHERE cc.concept_id = ANY(:scids)
                              AND c.low_text = FALSE
                              AND c.duplicate_of IS NULL
                              AND c.subsumed_by IS NULL
                              {source_filter}
                            ORDER BY cc.weight DESC, cc.chunk_id
                            LIMIT 6
                            """
                        ),
                        {
                            "scids": scaffold_concepts,
                            "source_type": source_type,
                            "document_ids": document_ids,
                            **version_params,
                        }
                    )).mappings().all()

                    for scr in scaffold_c_rows:
                        sc_d = dict(scr)
                        if sc_d["id"] not in seen:
                            seen.add(sc_d["id"])
                            scaffold_chunks.append(sc_d)

                    # 增强模式：单源（如仅 textbook）未取够先修切片时，跨源回退同版本其余语料补齐先修上下文
                    if include_weak_scaffold and source_type is not None and len(scaffold_chunks) < 2:
                        fb_rows = (await sess.execute(
                            text(
                                f"""
                                SELECT c.id, c.document_id, c.unit_type, c.unit_ordinal, c.seq,
                                       c.unit_title, c.section_path, c.locator, c.content, c.token_count, c.metadata,
                                       cc.weight AS score, cc.concept_id
                                FROM exp_netqa_chunk_concepts cc
                                JOIN exp_netqa_chunks c ON c.id = cc.chunk_id
                                JOIN exp_netqa_documents d ON d.id = c.document_id
                                WHERE cc.concept_id = ANY(:scids)
                                  AND c.low_text = FALSE
                                  AND c.duplicate_of IS NULL
                                  AND c.subsumed_by IS NULL
                                  {version_clause}
                                ORDER BY cc.weight DESC, cc.chunk_id
                                LIMIT 4
                                """
                            ),
                            {"scids": scaffold_concepts, **version_params},
                        )).mappings().all()
                        for scr in fb_rows:
                            sc_d = dict(scr)
                            if sc_d["id"] not in seen:
                                seen.add(sc_d["id"])
                                scaffold_chunks.append(sc_d)

        if mode == "graph":
            # M2 control: undirected 2-hop expansion over ALL active relation
            # types (no direction / relation-type constraint), same 70/30 budget.
            active_target_concepts = set(query_concept_ids)
            if not active_target_concepts and hits:
                top_hit_ids = [h["id"] for h in hits[:2]]
                rows_cc = (await sess.execute(
                    text("SELECT DISTINCT concept_id FROM exp_netqa_chunk_concepts WHERE chunk_id = ANY(:chids)"),
                    {"chids": top_hit_ids}
                )).scalars().all()
                active_target_concepts.update(rows_cc)

            if active_target_concepts:
                hop1_rows = (await sess.execute(
                    text(
                        f"""
                        SELECT source_id, target_id, confidence
                        FROM exp_netqa_relations
                        WHERE (source_id = ANY(:tids) OR target_id = ANY(:tids))
                          AND status = 'active'
                          {validity_clause}
                        ORDER BY confidence DESC, source_id, target_id
                        LIMIT 6
                        """
                    ),
                    {"tids": list(active_target_concepts)}
                )).mappings().all()

                hop1_neighbors: list[str] = []
                for r in hop1_rows:
                    for cid in (r["source_id"], r["target_id"]):
                        if cid not in active_target_concepts and cid not in hop1_neighbors:
                            hop1_neighbors.append(cid)

                hop2_neighbors: list[str] = []
                if hop1_neighbors:
                    hop2_rows = (await sess.execute(
                        text(
                            """
                            SELECT source_id, target_id, confidence
                            FROM exp_netqa_relations
                            WHERE (source_id = ANY(:tids) OR target_id = ANY(:tids))
                              AND status = 'active'
                            ORDER BY confidence DESC, source_id, target_id
                            LIMIT 4
                            """
                        ),
                        {"tids": hop1_neighbors}
                    )).mappings().all()
                    for r in hop2_rows:
                        for cid in (r["source_id"], r["target_id"]):
                            if (cid not in active_target_concepts
                                    and cid not in hop1_neighbors
                                    and cid not in hop2_neighbors):
                                hop2_neighbors.append(cid)

                graph_concepts = list(dict.fromkeys(hop2_neighbors + hop1_neighbors))[:4]

                if graph_concepts:
                    graph_c_rows = (await sess.execute(
                        text(
                            f"""
                            SELECT c.id, c.document_id, c.unit_type, c.unit_ordinal, c.seq,
                                   c.unit_title, c.section_path, c.locator, c.content, c.token_count, c.metadata,
                                   cc.weight AS score, cc.concept_id
                            FROM exp_netqa_chunk_concepts cc
                            JOIN exp_netqa_chunks c ON c.id = cc.chunk_id
                            JOIN exp_netqa_documents d ON d.id = c.document_id
                            WHERE cc.concept_id = ANY(:gids)
                              AND c.low_text = FALSE
                              AND c.duplicate_of IS NULL
                              AND c.subsumed_by IS NULL
                              {source_filter}
                            ORDER BY cc.weight DESC, cc.chunk_id
                            LIMIT 6
                            """
                        ),
                        {
                            "gids": graph_concepts,
                            "source_type": source_type,
                            "document_ids": document_ids,
                            **version_params,
                        }
                    )).mappings().all()

                    for gr in graph_c_rows:
                        gd = dict(gr)
                        if gd["id"] not in seen:
                            seen.add(gd["id"])
                            scaffold_chunks.append(gd)

        # 4. Concept Disambiguation Matrix (modes: "contrast", "full")
        contrast_pairs: list[dict[str, Any]] = []
        contrast_chunks: list[dict[str, Any]] = []

        if mode in ("contrast", "full") and query_concept_ids:
            contrast_rows = (await sess.execute(
                text(
                    f"""
                    SELECT source_id, target_id, confidence, signal
                    FROM exp_netqa_relations
                    WHERE (source_id = ANY(:qcids) OR target_id = ANY(:qcids))
                      AND relation_type = 'ContrastsWith'
                      AND status = 'active'
                      {validity_clause}
                    ORDER BY confidence DESC, source_id, target_id
                    LIMIT 3
                    """
                ),
                {"qcids": query_concept_ids}
            )).mappings().all()

            for cr in contrast_rows:
                pair = (cr["source_id"], cr["target_id"])
                c1 = c_index.concepts.get(pair[0])
                c2 = c_index.concepts.get(pair[1])
                contrast_pairs.append({
                    "concept_a": c1.name if c1 else pair[0],
                    "concept_b": c2.name if c2 else pair[1],
                    "concept_a_id": pair[0],
                    "concept_b_id": pair[1],
                    "confidence": cr["confidence"],
                })

            # Retrieve paired concept overview chunks for contrasting concepts
            if contrast_pairs:
                contrast_cids = list({p["concept_a_id"] for p in contrast_pairs} | {p["concept_b_id"] for p in contrast_pairs})
                c_rows = (await sess.execute(
                    text(
                        f"""
                        SELECT c.id, c.document_id, c.unit_type, c.unit_ordinal, c.seq,
                               c.unit_title, c.section_path, c.locator, c.content, c.token_count, c.metadata,
                               cc.weight AS score, cc.concept_id
                        FROM exp_netqa_chunk_concepts cc
                        JOIN exp_netqa_chunks c ON c.id = cc.chunk_id
                        JOIN exp_netqa_documents d ON d.id = c.document_id
                        WHERE cc.concept_id = ANY(:ccids)
                          AND c.low_text = FALSE
                          AND c.duplicate_of IS NULL
                          AND c.subsumed_by IS NULL
                          {source_filter}
                        ORDER BY cc.weight DESC, cc.chunk_id
                        LIMIT 4
                        """
                    ),
                    {
                        "ccids": contrast_cids,
                        "source_type": source_type,
                        "document_ids": document_ids,
                        **version_params,
                    }
                )).mappings().all()
                for c_item in c_rows:
                    cd = dict(c_item)
                    if cd["id"] not in seen:
                        seen.add(cd["id"])
                        contrast_chunks.append(cd)

        # 5. Token Budget Allocation (70% Target + 30% Scaffolding)
        if scaffold_chunks:
            target_budget = int(max_context_tokens * (1.0 - scaffold_budget_ratio))
            scaffold_budget = max_context_tokens - target_budget
        else:
            target_budget = max_context_tokens
            scaffold_budget = 0

        selected_targets: list[dict[str, Any]] = []
        target_tokens = 0
        for c in target_chunks:
            ctext = _context_text(c)
            toks = embedder.count_tokens(ctext)
            if selected_targets and target_tokens + toks > target_budget:
                break
            selected_targets.append(c)
            target_tokens += toks

        selected_scaffolds: list[dict[str, Any]] = []
        scaffold_tokens = 0
        for c in scaffold_chunks:
            ctext = _context_text(c)
            toks = embedder.count_tokens(ctext)
            if selected_scaffolds and scaffold_tokens + toks > scaffold_budget:
                break
            selected_scaffolds.append(c)
            scaffold_tokens += toks

        # 6. Compose Structured Context
        sections: list[str] = []

        if selected_scaffolds:
            if mode == "graph":
                g_names = [c_index.concepts[cid].name for cid in graph_concepts if cid in c_index.concepts]
                g_label = "、".join(g_names) if g_names else "图邻域"
                graph_body = "\n\n".join(_context_text(c) for c in selected_scaffolds)
                sections.append(f"### 【图扩展邻域知识（无向 2 跳：{g_label}）】\n{graph_body}")
            else:
                scaffold_names = [c_index.concepts[cid].name for cid in scaffold_concepts if cid in c_index.concepts]
                label = "、".join(scaffold_names) if scaffold_names else "前置机理"
                scaffold_body = "\n\n".join(_context_text(c) for c in selected_scaffolds)
                sections.append(f"### 【前置支架知识（先修依赖：{label}）】\n{scaffold_body}")
        elif include_weak_scaffold and mode in ("scaffold", "full") and scaffold_concepts:
            # 命中了本体先修关系但对应切片已并入核心命中段时，仍保留显式先修依赖提示头
            scaffold_names = [c_index.concepts[cid].name for cid in scaffold_concepts if cid in c_index.concepts]
            label = "、".join(scaffold_names) if scaffold_names else "前置机理"
            sections.append(
                f"### 【前置支架知识（先修依赖：{label}）】\n"
                f"请先结合上述先修概念（{label}）梳理前置支撑机理，再展开核心机制讲解。"
            )

        if selected_targets:
            target_body = "\n\n".join(_context_text(c) for c in selected_targets)
            if selected_scaffolds:
                sections.append(f"### 【核心机制详解】\n{target_body}")
            else:
                sections.append(target_body)

        if contrast_pairs:
            pair_descs = [f"- **{p['concept_a']} vs {p['concept_b']}**" for p in contrast_pairs]
            matrix_header = "\n".join(pair_descs)
            contrast_body = "\n\n".join(_context_text(c) for c in contrast_chunks[:2])
            sections.append(
                f"### 【概念辨析对比矩阵】\n"
                f"在生成回答时，请显式对比以下同位概念的核心差异（包含机制差异、适用场景、报文首部标志）：\n"
                f"{matrix_header}\n\n"
                f"{contrast_body}"
            )

        context = "\n\n".join(sections)
        all_selected = selected_scaffolds + selected_targets + contrast_chunks[:2]
        total_tokens = target_tokens + scaffold_tokens

        # 概念 id → 中文 name 映射：前端徽章原先只剥 NET_CON_ 前缀，页面上显示的是
        # "Architecture" 这类机器 id。name 在本体侧是唯一真源，随响应一并下发。
        mentioned_ids = list(
            dict.fromkeys([*query_concept_ids, *scaffold_concepts, *graph_concepts])
        )
        concept_names = {
            cid: c_index.concepts[cid].name for cid in mentioned_ids if cid in c_index.concepts
        }

        return {
            "hits": hits,
            "context": context,
            "context_chunks": all_selected,
            "tokens": total_tokens,
            "mode": mode,
            "query_concepts": query_concept_ids,
            "scaffold_concepts": scaffold_concepts,
            "graph_concepts": graph_concepts,
            "concept_names": concept_names,
            "contrast_pairs": contrast_pairs,
            "has_scaffold": len(selected_scaffolds) > 0 or (
                include_weak_scaffold and mode in ("scaffold", "full") and bool(scaffold_concepts)
            ),
            "has_contrast": len(contrast_pairs) > 0,
        }

    finally:
        if own_session:
            await sess.close()

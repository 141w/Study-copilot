"""Plugin: ONTOLOGY_ENRICH — adds prerequisite scaffolds and contrast chunks."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select

from app.config import settings
from app.core import metrics_counters
from app.db.database import OntologyInferredRelation
from app.ontology.profiles import resolve_for_chat
from app.ontology.scaffold_engine import enrich_context
from app.pipeline.base import EventType, NextFn, PipelineState, Plugin, emit_event

logger = logging.getLogger(__name__)


def _normalise_chunk(chunk: dict[str, Any]) -> dict[str, Any]:
    if "chunk" in chunk:
        return chunk
    metadata = chunk.get("metadata") or {}
    return {
        "chunk": {
            "id": chunk.get("id") or chunk.get("chunk_id") or "",
            "document_id": chunk.get("document_id") or "",
            "text": chunk.get("content") or chunk.get("text") or "",
            "source": chunk.get("source") or chunk.get("document_id") or "",
            "page": chunk.get("page") or "",
            "metadata": metadata,
        },
        "relevance": float(chunk.get("relevance") or 0.5),
        "chunk_role": chunk.get("chunk_role", "scaffold"),
        "source_index": chunk.get("source_index"),
    }


async def _inferred_relations(db: Any, profile: Any) -> list[dict[str, Any]]:
    if not settings.ontology_inferred_storage_enabled:
        return []
    domain = "product_course" if profile.profile == "product_course" else "netqa_exp"
    rows = (
        (
            await db.execute(
                select(OntologyInferredRelation).where(
                    OntologyInferredRelation.domain == domain,
                    OntologyInferredRelation.scope_id == profile.inferred_scope_id,
                    OntologyInferredRelation.status == "active",
                )
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "source_id": row.source_id,
            "target_id": row.target_id,
            "relation_type": row.relation_type,
            "strength": "strong" if row.rule_code == "R1" else "weak",
            "status": row.status,
            "confidence": row.confidence,
        }
        for row in rows
    ]


class OntologyEnrichPlugin(Plugin):
    def activation_events(self) -> list[EventType]:
        return [EventType.ONTOLOGY_ENRICH]

    async def on_event(
        self,
        event_type: EventType,
        state: PipelineState,
        next_fn: NextFn,
    ) -> None:
        if (
            not settings.ontology_rag_enabled
            or state.ontology_mode == "off"
            or not state.retrieved_chunks
            or state.db_session is None
            or state.user is None
        ):
            await next_fn()
            return

        metrics_counters.incr("ontology_enrich_calls")
        try:
            profile = await resolve_for_chat(
                state.db_session,
                state.user,
                state.course_space_id,
                set(state.doc_ids),
            )
            if profile is None:
                await next_fn()
                return
            inferred = await _inferred_relations(state.db_session, profile)
            result = await enrich_context(
                query=state.standalone_query or state.query,
                target_chunks=state.retrieved_chunks,
                profile_reader=profile,
                mode=state.ontology_mode,
                max_context_tokens=max(
                    4000, min(12000, int(state.user_config.get("context_window") or 128000) // 2)
                ),
                inferred_relations=inferred,
            )
            state.retrieved_chunks = [_normalise_chunk(chunk) for chunk in result.ordered_chunks]
            state.ontology_meta = {
                **result.meta,
                "context_text": result.context_text,
                "profile": profile.profile,
                "scope_id": profile.scope_id,
            }
            if result.meta.get("query_concept_ids"):
                metrics_counters.incr(
                    "ontology_entity_link_hits", len(result.meta["query_concept_ids"])
                )
            if result.meta.get("scaffold_hit"):
                metrics_counters.incr("ontology_scaffold_hits")
            if result.meta.get("contrast_pairs"):
                metrics_counters.incr("ontology_contrast_hits", len(result.meta["contrast_pairs"]))
            await emit_event(
                state,
                {
                    "type": "thinking",
                    "step": "ontology_scaffold",
                    "detail": (
                        f"本体支架：命中概念 {result.meta.get('concept_names', [])}；"
                        f"先修链路 {result.meta.get('scaffold_paths', [])}；"
                        f"辨析对 {result.meta.get('contrast_pairs', [])}"
                    ),
                    "ontology": {
                        key: value
                        for key, value in state.ontology_meta.items()
                        if key != "context_text"
                    },
                },
            )
        except Exception as exc:
            metrics_counters.incr("ontology_enrich_errors")
            logger.warning("[Pipeline] Ontology enrichment failed, using core retrieval: %s", exc)
        await next_fn()

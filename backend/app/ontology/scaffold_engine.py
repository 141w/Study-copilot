"""Storage-independent ontology scaffold and contrast orchestration."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

from app.ontology.profiles import ChunkView, OntologyProfileReader


@dataclass(frozen=True, slots=True)
class ScaffoldResult:
    core_chunks: list[dict[str, Any]]
    ordered_chunks: list[dict[str, Any]]
    context_text: str
    meta: dict[str, Any]


def _chunk_dict(chunk: ChunkView | Mapping[str, Any]) -> dict[str, Any]:
    if isinstance(chunk, ChunkView):
        return asdict(chunk)
    return dict(chunk)


def _chunk_id(chunk: Mapping[str, Any]) -> str:
    direct = chunk.get("id") or chunk.get("chunk_id")
    if direct:
        return str(direct)
    nested = chunk.get("chunk")
    if isinstance(nested, Mapping):
        return str(nested.get("id") or nested.get("chunk_id") or "")
    return ""


def _chunk_content(chunk: Mapping[str, Any]) -> str:
    direct = chunk.get("content") or chunk.get("text")
    if direct:
        return str(direct)
    nested = chunk.get("chunk")
    if isinstance(nested, Mapping):
        return str(nested.get("text") or nested.get("content") or "")
    return ""


def _token_estimate(text: str) -> int:
    # shortcut: len(text) * 0.8 is a cheap Chinese-token estimate; replace with the embedder tokenizer if budget drift matters.
    return max(1, int(len(text) * 0.8))


def _chunk_tokens(chunk: Mapping[str, Any]) -> int:
    return _token_estimate(_chunk_content(chunk))


def _source_block(chunk: Mapping[str, Any], index: int) -> str:
    return f'<source index="{index}">\n{_chunk_content(chunk)}\n</source>'


def _role_copy(chunk: ChunkView | Mapping[str, Any], role: str) -> dict[str, Any]:
    result = _chunk_dict(chunk)
    result["chunk_role"] = role
    return result


def _base_result(
    target_chunks: Sequence[Mapping[str, Any]],
    *,
    mode: str,
    meta: dict[str, Any] | None = None,
) -> ScaffoldResult:
    ordered = [_role_copy(chunk, "core") for chunk in target_chunks]
    for index, chunk in enumerate(ordered, start=1):
        chunk["source_index"] = index
    result_meta: dict[str, Any] = {
        "mode": mode,
        "query_concept_ids": [],
        "scaffold_concepts": [],
        "scaffold_paths": [],
        "contrast_pairs": [],
        "scaffold_hit": False,
        "matched_concept_coverage": 0.0,
        "core_chunk_ids": [_chunk_id(chunk) for chunk in ordered],
        "scaffold_chunk_ids": [],
        "contrast_chunk_ids": [],
        "token_estimate": sum(_chunk_tokens(chunk) for chunk in ordered),
    }
    if meta:
        result_meta.update(meta)
    return ScaffoldResult(
        core_chunks=[dict(chunk) for chunk in ordered],
        ordered_chunks=ordered,
        context_text="\n\n".join(
            _source_block(chunk, index) for index, chunk in enumerate(ordered, start=1)
        ),
        meta=result_meta,
    )


def _dedup_enrichment(
    candidates: Sequence[ChunkView | Mapping[str, Any]],
    excluded_ids: set[str],
) -> list[dict[str, Any]]:
    seen = set(excluded_ids)
    result: list[dict[str, Any]] = []
    for candidate in candidates:
        chunk = _chunk_dict(candidate)
        chunk_id = _chunk_id(chunk)
        if not chunk_id or chunk_id in seen:
            continue
        seen.add(chunk_id)
        result.append(chunk)
    return result


def _select_core(chunks: Sequence[dict[str, Any]], budget: int) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    tokens = 0
    for index, chunk in enumerate(chunks):
        chunk_tokens = _chunk_tokens(chunk)
        if index < 3 or tokens + chunk_tokens <= budget:
            selected.append(chunk)
            tokens += chunk_tokens
        else:
            break
    return selected


def _select_enrichment(
    chunks: Sequence[dict[str, Any]],
    budget: int,
) -> tuple[list[dict[str, Any]], int]:
    selected: list[dict[str, Any]] = []
    tokens = 0
    for chunk in chunks:
        chunk_tokens = _chunk_tokens(chunk)
        if tokens + chunk_tokens > budget:
            break
        selected.append(chunk)
        tokens += chunk_tokens
    return selected, tokens


def _relation_dict(relation: Any) -> dict[str, Any]:
    if isinstance(relation, Mapping):
        return dict(relation)
    return asdict(relation)


def _normalise_inferred(relations: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for raw in relations:
        status = str(raw.get("status") or "")
        if status not in {"active", "inferred"}:
            continue
        original_type = str(raw.get("relation_type") or "")
        relation_type = (
            "PrerequisiteOf" if original_type == "ancestralPrerequisiteOf" else original_type
        )
        if relation_type not in {"PrerequisiteOf", "ContrastsWith"}:
            continue
        default_strength = "strong" if original_type == "ancestralPrerequisiteOf" else "weak"
        result.append(
            {
                **raw,
                "relation_type": relation_type,
                "strength": str(raw.get("strength") or default_strength),
                "status": status,
                "confidence": float(raw.get("confidence") or 0.0),
            }
        )
    return result


def _merge_relations(
    base: Sequence[Any],
    inferred: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    merged: dict[tuple[str, str, str], dict[str, Any]] = {}
    for raw in [*base, *inferred]:
        relation = _relation_dict(raw)
        if relation.get("status") not in {"active", "inferred"}:
            continue
        key = (
            str(relation.get("source_id") or ""),
            str(relation.get("target_id") or ""),
            str(relation.get("relation_type") or ""),
        )
        merged.setdefault(key, relation)
    return list(merged.values())


async def _scaffold_paths(
    reader: OntologyProfileReader,
    query_concept_ids: list[str],
    *,
    max_hops: int,
    include_weak: bool,
    inferred: list[dict[str, Any]],
) -> list[list[str]]:
    if not query_concept_ids or max_hops <= 0:
        return []
    visited = set(query_concept_ids)
    frontier: list[tuple[str, tuple[str, ...], bool]] = [
        (concept_id, (concept_id,), False) for concept_id in query_concept_ids
    ]
    accepted: list[tuple[tuple[str, ...], bool]] = []

    for _hop in range(max_hops):
        base = await reader.get_relations(
            [node for node, _path, _weak in frontier],
            relation_type="PrerequisiteOf",
        )
        relations = _merge_relations(base, inferred)
        candidates: list[tuple[bool, float, str, tuple[str, ...]]] = []
        for node, path, used_weak in frontier:
            for relation in relations:
                if relation.get("relation_type") != "PrerequisiteOf":
                    continue
                if str(relation.get("target_id") or "") != node:
                    continue
                is_weak = str(relation.get("strength") or "") != "strong"
                if is_weak and not include_weak:
                    continue
                predecessor = str(relation.get("source_id") or "")
                if not predecessor or predecessor in visited:
                    continue
                candidates.append(
                    (
                        used_weak or is_weak,
                        -float(relation.get("confidence") or 0.0),
                        predecessor,
                        (*path, predecessor),
                    )
                )
        candidates.sort(key=lambda item: (item[0], item[1], item[2], item[3]))
        next_frontier: list[tuple[str, tuple[str, ...], bool]] = []
        for used_weak, _negative_confidence, predecessor, path in candidates:
            if predecessor in visited:
                continue
            visited.add(predecessor)
            accepted.append((path, used_weak))
            next_frontier.append((predecessor, path, used_weak))
        if not next_frontier:
            break
        frontier = next_frontier

    accepted.sort(key=lambda item: (item[1], len(item[0]), item[0]))
    return [list(path) for path, _used_weak in accepted]


async def _contrast_pairs(
    reader: OntologyProfileReader,
    query_concept_ids: list[str],
    inferred: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    if not query_concept_ids:
        return []
    base = await reader.get_relations(query_concept_ids, relation_type="ContrastsWith")
    relations = _merge_relations(base, inferred)
    query_ids = set(query_concept_ids)
    pairs: dict[tuple[str, str], dict[str, Any]] = {}
    for relation in relations:
        if relation.get("relation_type") != "ContrastsWith":
            continue
        source = str(relation.get("source_id") or "")
        target = str(relation.get("target_id") or "")
        if not source or not target or source == target:
            continue
        if query_ids.isdisjoint({source, target}):
            continue
        first, second = sorted((source, target))
        key = (first, second)
        confidence = float(relation.get("confidence") or 0.0)
        current = pairs.get(key)
        if current is None or confidence > float(current.get("confidence") or 0.0):
            pairs[key] = {
                "concept_a_id": key[0],
                "concept_b_id": key[1],
                "confidence": confidence,
            }
    ordered = sorted(
        pairs.values(),
        key=lambda item: (-float(item["confidence"]), item["concept_a_id"], item["concept_b_id"]),
    )
    return ordered[:3]


async def enrich_context(
    query: str,
    target_chunks: Sequence[Mapping[str, Any]],
    profile_reader: OntologyProfileReader | None,
    *,
    mode: str = "off",
    max_context_tokens: int = 1500,
    scaffold_budget_ratio: float = 0.3,
    max_hops: int = 2,
    include_weak_scaffold: bool = False,
    inferred_relations: Sequence[Mapping[str, Any]] | None = None,
    scaffold_chunk_limit: int = 12,
) -> ScaffoldResult:
    """Enrich ranked target chunks with active prerequisite and contrast context."""

    if mode not in {"off", "scaffold", "contrast", "full"}:
        raise ValueError(f"unsupported ontology mode: {mode}")
    if max_context_tokens < 0:
        raise ValueError("max_context_tokens must be non-negative")
    if not 0.0 <= scaffold_budget_ratio <= 1.0:
        raise ValueError("scaffold_budget_ratio must be between 0 and 1")
    if max_hops < 0:
        raise ValueError("max_hops must be non-negative")
    if scaffold_chunk_limit < 0:
        raise ValueError("scaffold_chunk_limit must be non-negative")
    if mode == "off" or profile_reader is None or not target_chunks:
        return _base_result(target_chunks, mode=mode)

    original_core = [_chunk_dict(chunk) for chunk in target_chunks]
    core_ids = {_chunk_id(chunk) for chunk in original_core if _chunk_id(chunk)}
    top_two_ids = [_chunk_id(chunk) for chunk in original_core[:2] if _chunk_id(chunk)]
    top_two_concepts = (
        await profile_reader.get_concept_ids_for_chunks(top_two_ids) if top_two_ids else set()
    )

    query_concept_ids: list[str] = []
    if query.strip():
        concept_index = await profile_reader.get_concept_index()
        matches = concept_index.match(query)
        query_concept_ids = sorted(
            matches, key=lambda concept_id: (-matches[concept_id], concept_id)
        )
    if not query_concept_ids:
        query_concept_ids = sorted(top_two_concepts)

    coverage = 0.0
    if query_concept_ids:
        coverage = len(set(query_concept_ids) & top_two_concepts) / len(query_concept_ids)
    base_meta = {
        "query_concept_ids": query_concept_ids,
        "matched_concept_coverage": round(coverage, 4),
    }
    if not query_concept_ids:
        return _base_result(target_chunks, mode=mode, meta=base_meta)

    inferred = _normalise_inferred(list(inferred_relations or []))
    scaffold_paths: list[list[str]] = []
    if mode in {"scaffold", "full"}:
        scaffold_paths = await _scaffold_paths(
            profile_reader,
            query_concept_ids,
            max_hops=max_hops,
            include_weak=include_weak_scaffold,
            inferred=inferred,
        )
    query_concept_set = set(query_concept_ids)
    scaffold_concepts = list(
        dict.fromkeys(
            concept_id
            for path in scaffold_paths
            for concept_id in path[1:]
            if concept_id not in query_concept_set
        )
    )

    pairs = (
        await _contrast_pairs(profile_reader, query_concept_ids, inferred)
        if mode
        in {
            "contrast",
            "full",
        }
        else []
    )
    contrast_concept_ids = list(
        dict.fromkeys(
            concept_id
            for pair in pairs
            for concept_id in (pair["concept_a_id"], pair["concept_b_id"])
        )
    )

    concept_ids = list(
        dict.fromkeys([*query_concept_ids, *scaffold_concepts, *contrast_concept_ids])
    )
    concept_rows = await profile_reader.get_concepts(concept_ids)
    concept_names = {concept.id: concept.name for concept in concept_rows}
    for pair in pairs:
        pair["concept_a"] = concept_names.get(pair["concept_a_id"], pair["concept_a_id"])
        pair["concept_b"] = concept_names.get(pair["concept_b_id"], pair["concept_b_id"])

    scaffold_candidates = (
        _dedup_enrichment(
            await profile_reader.get_chunks_for_concepts(
                scaffold_concepts, limit=scaffold_chunk_limit
            ),
            core_ids,
        )
        if scaffold_concepts
        else []
    )
    contrast_candidates = (
        _dedup_enrichment(
            await profile_reader.get_chunks_for_concepts(contrast_concept_ids, limit=4),
            core_ids,
        )
        if contrast_concept_ids
        else []
    )

    core_budget = int(max_context_tokens * (1.0 - scaffold_budget_ratio))
    enrichment_budget = max_context_tokens - core_budget
    selected_scaffold, scaffold_tokens = _select_enrichment(scaffold_candidates, enrichment_budget)
    selected_contrast, _contrast_tokens = _select_enrichment(
        contrast_candidates,
        enrichment_budget - scaffold_tokens,
    )

    meta = {
        **base_meta,
        "scaffold_concepts": scaffold_concepts,
        "scaffold_paths": scaffold_paths,
        "contrast_pairs": pairs,
        "scaffold_hit": bool(scaffold_concepts),
        "concept_names": concept_names,
        "scaffold_chunk_ids": [_chunk_id(chunk) for chunk in selected_scaffold],
        "contrast_chunk_ids": [_chunk_id(chunk) for chunk in selected_contrast],
        "core_chunk_ids": [_chunk_id(chunk) for chunk in original_core],
        "token_estimate": 0,
        "budget": {
            "max_context_tokens": max_context_tokens,
            "core": core_budget,
            "enrichment": enrichment_budget,
            "scaffold_budget_ratio": scaffold_budget_ratio,
        },
    }
    if not selected_scaffold and not selected_contrast:
        return _base_result(target_chunks, mode=mode, meta=meta)

    selected_core = _select_core(original_core, core_budget)
    core = [_role_copy(chunk, "core") for chunk in selected_core]
    scaffold = [_role_copy(chunk, "scaffold") for chunk in selected_scaffold]
    contrast = [_role_copy(chunk, "contrast") for chunk in selected_contrast]
    ordered = [*scaffold, *core, *contrast]
    for index, chunk in enumerate(ordered, start=1):
        chunk["source_index"] = index

    sections: list[str] = []
    if scaffold:
        labels = [concept_names.get(concept_id, concept_id) for concept_id in scaffold_concepts]
        label = "、".join(labels) if labels else "前置机理"
        body = "\n\n".join(
            _source_block(chunk, index)
            for index, chunk in enumerate(ordered[: len(scaffold)], start=1)
        )
        sections.append(f"### 【前置支架知识（先修依赖：{label}）】\n{body}")
    if core:
        body = "\n\n".join(
            _source_block(chunk, index)
            for index, chunk in enumerate(
                ordered[len(scaffold) : len(scaffold) + len(core)],
                start=len(scaffold) + 1,
            )
        )
        if scaffold or contrast:
            sections.append(f"### 【核心机制详解】\n{body}")
        else:
            sections.append(body)
    if contrast:
        pair_lines = [f"- **{pair['concept_a']} vs {pair['concept_b']}**" for pair in pairs]
        body = "\n\n".join(
            _source_block(chunk, index)
            for index, chunk in enumerate(
                ordered[len(scaffold) + len(core) :],
                start=len(scaffold) + len(core) + 1,
            )
        )
        sections.append(
            "### 【概念辨析对比矩阵】\n"
            "请显式对比以下同位概念的核心差异：\n" + "\n".join(pair_lines) + f"\n\n{body}"
        )

    meta["core_chunk_ids"] = [_chunk_id(chunk) for chunk in core]
    meta["token_estimate"] = sum(_chunk_tokens(chunk) for chunk in ordered)
    return ScaffoldResult(
        core_chunks=core,
        ordered_chunks=ordered,
        context_text="\n\n".join(sections),
        meta=meta,
    )


class ScaffoldEngine:
    """Namespace-style entry point for the pure orchestrator."""

    enrich = staticmethod(enrich_context)

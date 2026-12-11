"""Pure scaffold engine contract tests."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from typing import Any

import pytest

from app.experimental.netqa.ontology import Concept, ConceptIndex
from app.ontology.profiles import ChunkView, ConceptView, RelationView
from app.ontology.scaffold_engine import ScaffoldEngine, enrich_context


def _concept(concept_id: str, name: str | None = None) -> ConceptView:
    return ConceptView(
        id=concept_id,
        name=name or concept_id,
        type="CONCEPT",
        aliases=(name or concept_id,),
    )


def _relation(
    source: str,
    target: str,
    relation_type: str = "PrerequisiteOf",
    *,
    strength: str = "strong",
    status: str = "active",
    confidence: float = 0.9,
) -> RelationView:
    return RelationView(
        source_id=source,
        target_id=target,
        relation_type=relation_type,
        strength=strength,
        status=status,
        confidence=confidence,
    )


def _chunk(chunk_id: str, content: str | None = None) -> ChunkView:
    return ChunkView(
        id=chunk_id,
        document_id=f"doc-{chunk_id}",
        content=content or chunk_id,
        unit_title=chunk_id,
        section_path=None,
        unit_ordinal=0,
    )


def _target(chunk_id: str, content: str | None = None) -> dict[str, Any]:
    return {"id": chunk_id, "content": content or chunk_id}


class FakeReader:
    profile = "fake"
    scope_id = "scope"
    inferred_scope_id = "scope"
    read_only = True

    def __init__(
        self,
        concepts: list[ConceptView],
        *,
        relations: list[RelationView] | None = None,
        chunks: list[ChunkView] | None = None,
        chunk_concepts: Mapping[str, set[str]] | None = None,
    ) -> None:
        self.concepts = {concept.id: concept for concept in concepts}
        self.relations = list(relations or [])
        self.chunks = list(chunks or [])
        self.chunk_concepts = {
            chunk_id: set(concept_ids) for chunk_id, concept_ids in (chunk_concepts or {}).items()
        }
        self.index = ConceptIndex.from_concepts(
            Concept(
                id=concept.id,
                name=concept.name,
                type=concept.type,
                aliases=concept.aliases,
            )
            for concept in concepts
        )
        self.match_calls = 0
        self.relation_calls: list[tuple[set[str], str | None]] = []

    async def get_concepts(
        self,
        concept_ids: Collection[str] | None = None,
    ) -> list[ConceptView]:
        if concept_ids is None:
            return list(self.concepts.values())
        wanted = set(concept_ids)
        return [concept for concept_id, concept in self.concepts.items() if concept_id in wanted]

    async def get_concept_index(self) -> ConceptIndex:
        return self.index

    def match(self, text: str) -> dict[str, int]:
        self.match_calls += 1
        return self.index.match(text)

    async def get_relations(
        self,
        concept_ids: Collection[str],
        *,
        relation_type: str | None = None,
    ) -> list[RelationView]:
        ids = set(concept_ids)
        self.relation_calls.append((ids, relation_type))
        return [
            relation
            for relation in self.relations
            if (relation.source_id in ids or relation.target_id in ids)
            and (relation_type is None or relation.relation_type == relation_type)
        ]

    async def get_chunks_for_concepts(
        self,
        concept_ids: Collection[str],
        *,
        limit: int | None = None,
    ) -> list[ChunkView]:
        ids = set(concept_ids)
        chunks = [
            chunk
            for chunk in self.chunks
            if not self.chunk_concepts.get(chunk.id, set()).isdisjoint(ids)
        ]
        return chunks if limit is None else chunks[:limit]

    async def get_representative_chunks(self, concept_ids: Collection[str]) -> list[ChunkView]:
        return await self.get_chunks_for_concepts(concept_ids)

    async def get_concept_ids_for_chunks(self, chunk_ids: Collection[str]) -> set[str]:
        result: set[str] = set()
        for chunk_id in chunk_ids:
            result.update(self.chunk_concepts.get(chunk_id, set()))
        return result


@pytest.mark.asyncio
async def test_mode_off_returns_original_core_without_reader() -> None:
    targets = [_target("c1", "one"), _target("c2", "two")]

    result = await enrich_context("query", targets, None, mode="off")

    assert [chunk["id"] for chunk in result.core_chunks] == ["c1", "c2"]
    assert [chunk["chunk_role"] for chunk in result.ordered_chunks] == ["core", "core"]
    assert [chunk["source_index"] for chunk in result.ordered_chunks] == [1, 2]
    assert '<source index="1">' in result.context_text
    assert result.meta["scaffold_hit"] is False
    assert all("chunk_role" not in chunk for chunk in targets)


@pytest.mark.asyncio
async def test_top3_core_is_protected_when_enrichment_is_selected() -> None:
    reader = FakeReader(
        [_concept("A"), _concept("B")],
        relations=[_relation("B", "A")],
        chunks=[_chunk("s1", "scaffold")],
        chunk_concepts={"s1": {"B"}},
    )
    targets = [_target(f"c{index}", "x" * 100) for index in range(1, 5)]

    result = await enrich_context(
        "A",
        targets,
        reader,
        mode="scaffold",
        max_context_tokens=100,
        scaffold_budget_ratio=0.3,
    )

    assert [chunk["id"] for chunk in result.core_chunks] == ["c1", "c2", "c3"]
    assert result.meta["scaffold_chunk_ids"] == ["s1"]
    assert result.meta["token_estimate"] > result.meta["budget"]["core"]


@pytest.mark.asyncio
async def test_budget_ratio_limits_core_and_enrichment() -> None:
    reader = FakeReader(
        [_concept("A"), _concept("B")],
        relations=[_relation("B", "A")],
        chunks=[_chunk(f"s{index}", "x" * 10) for index in range(1, 5)],
        chunk_concepts={f"s{index}": {"B"} for index in range(1, 5)},
    )
    targets = [_target(f"c{index}", "x" * 10) for index in range(1, 11)]

    result = await enrich_context(
        "A",
        targets,
        reader,
        mode="scaffold",
        max_context_tokens=100,
        scaffold_budget_ratio=0.3,
    )

    assert len(result.core_chunks) == 8
    assert len(result.meta["scaffold_chunk_ids"]) == 3
    core_tokens = sum(max(1, int(len(chunk["content"]) * 0.8)) for chunk in result.core_chunks)
    scaffold_tokens = sum(
        max(1, int(len(chunk["content"]) * 0.8))
        for chunk in result.ordered_chunks
        if chunk["chunk_role"] == "scaffold"
    )
    assert core_tokens <= result.meta["budget"]["core"]
    assert scaffold_tokens <= result.meta["budget"]["enrichment"]


@pytest.mark.asyncio
async def test_enrichment_deduplicates_core_and_repeated_candidates() -> None:
    reader = FakeReader(
        [_concept("A"), _concept("B")],
        relations=[_relation("B", "A")],
        chunks=[_chunk("c1"), _chunk("s1"), _chunk("s1")],
        chunk_concepts={"c1": {"A"}, "s1": {"B"}},
    )

    result = await enrich_context("A", [_target("c1")], reader, mode="scaffold")

    assert result.meta["scaffold_chunk_ids"] == ["s1"]
    assert [chunk["id"] for chunk in result.ordered_chunks] == ["c1", "s1"]


@pytest.mark.asyncio
async def test_cycle_is_safe_and_paths_respect_max_hops() -> None:
    reader = FakeReader(
        [_concept("A"), _concept("B"), _concept("C")],
        relations=[
            _relation("B", "A"),
            _relation("C", "B"),
            _relation("A", "C"),
        ],
        chunks=[_chunk("b"), _chunk("c")],
        chunk_concepts={"b": {"B"}, "c": {"C"}},
    )

    result = await enrich_context("A", [_target("core")], reader, mode="scaffold", max_hops=3)

    assert result.meta["scaffold_paths"] == [["A", "B"], ["A", "B", "C"]]
    assert result.meta["scaffold_concepts"] == ["B", "C"]
    assert all(len(path) == len(set(path)) for path in result.meta["scaffold_paths"])


@pytest.mark.asyncio
async def test_weak_edges_are_optional_and_strong_paths_come_first() -> None:
    reader = FakeReader(
        [_concept("A"), _concept("S"), _concept("W")],
        relations=[
            _relation("S", "A", strength="strong", confidence=0.5),
            _relation("W", "A", strength="weak", confidence=0.9),
        ],
        chunks=[_chunk("s"), _chunk("w")],
        chunk_concepts={"s": {"S"}, "w": {"W"}},
    )

    strong_only = await enrich_context("A", [_target("core")], reader, mode="scaffold")
    with_weak = await enrich_context(
        "A",
        [_target("core")],
        reader,
        mode="scaffold",
        include_weak_scaffold=True,
    )

    assert strong_only.meta["scaffold_concepts"] == ["S"]
    assert with_weak.meta["scaffold_concepts"] == ["S", "W"]
    assert with_weak.meta["scaffold_paths"] == [["A", "S"], ["A", "W"]]


@pytest.mark.asyncio
async def test_contrast_limits_pairs_and_chunks_with_global_source_indexes() -> None:
    concepts = [_concept(item) for item in ("A", "B", "C", "D", "E")]
    reader = FakeReader(
        concepts,
        relations=[
            _relation("A", "B", "ContrastsWith", confidence=0.9),
            _relation("A", "C", "ContrastsWith", confidence=0.8),
            _relation("A", "D", "ContrastsWith", confidence=0.7),
            _relation("A", "E", "ContrastsWith", confidence=0.6),
        ],
        chunks=[_chunk("b1"), _chunk("b2"), _chunk("c1"), _chunk("c2"), _chunk("d1")],
        chunk_concepts={
            "b1": {"B"},
            "b2": {"B"},
            "c1": {"C"},
            "c2": {"C"},
            "d1": {"D"},
        },
    )

    result = await enrich_context("A", [_target("core")], reader, mode="contrast")

    assert len(result.meta["contrast_pairs"]) == 3
    assert len(result.meta["contrast_chunk_ids"]) == 4
    assert [chunk["chunk_role"] for chunk in result.ordered_chunks] == [
        "core",
        "contrast",
        "contrast",
        "contrast",
        "contrast",
    ]
    assert [chunk["source_index"] for chunk in result.ordered_chunks] == [1, 2, 3, 4, 5]
    assert '<source index="1">' in result.context_text
    assert '<source index="5">' in result.context_text
    assert "【概念辨析对比矩阵】" in result.context_text


@pytest.mark.asyncio
async def test_contrast_queries_only_missing_sides_and_excludes_query_representatives() -> None:
    reader = FakeReader(
        [_concept("A"), _concept("B"), _concept("C")],
        relations=[
            _relation("A", "B", "ContrastsWith"),
            _relation("A", "C", "ContrastsWith"),
        ],
        chunks=[_chunk("a1"), _chunk("a2"), _chunk("b1"), _chunk("c1")],
        chunk_concepts={"a1": {"A"}, "a2": {"A"}, "b1": {"B"}, "c1": {"C"}},
    )
    original_get_representative_chunks = reader.get_representative_chunks
    requested_concepts: list[set[str]] = []

    async def recording_get_representative_chunks(concept_ids: Collection[str]) -> list[ChunkView]:
        requested_concepts.append(set(concept_ids))
        return await original_get_representative_chunks(concept_ids)

    reader.get_representative_chunks = recording_get_representative_chunks  # type: ignore[method-assign]

    result = await enrich_context("A", [_target("core")], reader, mode="contrast")

    assert requested_concepts == [{"B", "C"}]
    assert result.meta["contrast_chunk_ids"] == ["b1", "c1"]
    assert [chunk["id"] for chunk in result.ordered_chunks] == ["core", "b1", "c1"]


@pytest.mark.asyncio
async def test_empty_query_uses_top2_chunk_concepts() -> None:
    reader = FakeReader(
        [_concept("A"), _concept("B"), _concept("X")],
        relations=[_relation("B", "A")],
        chunks=[_chunk("s1")],
        chunk_concepts={"c1": {"A"}, "c2": {"X"}, "s1": {"B"}},
    )

    result = await enrich_context(
        "   ",
        [_target("c1"), _target("c2"), _target("c3")],
        reader,
        mode="scaffold",
    )

    assert reader.match_calls == 0
    assert result.meta["query_concept_ids"] == ["A", "X"]
    assert result.meta["scaffold_concepts"] == ["B"]


@pytest.mark.asyncio
async def test_inferred_relations_extend_scaffold_and_contrast() -> None:
    reader = FakeReader(
        [_concept("A"), _concept("B"), _concept("C")],
        chunks=[_chunk("b"), _chunk("c")],
        chunk_concepts={"b": {"B"}, "c": {"C"}},
    )
    inferred = [
        {
            "source_id": "B",
            "target_id": "A",
            "relation_type": "ancestralPrerequisiteOf",
            "strength": "strong",
            "status": "active",
            "confidence": 0.8,
        },
        {
            "source_id": "A",
            "target_id": "C",
            "relation_type": "ContrastsWith",
            "strength": "weak",
            "status": "active",
            "confidence": 0.7,
        },
    ]

    result = await enrich_context(
        "A",
        [_target("core")],
        reader,
        mode="full",
        inferred_relations=inferred,
    )

    assert result.meta["scaffold_concepts"] == ["B"]
    assert [pair["concept_a_id"] for pair in result.meta["contrast_pairs"]] == ["A"]
    assert result.meta["contrast_chunk_ids"] == ["c"]
    assert [chunk["chunk_role"] for chunk in result.ordered_chunks] == [
        "core",
        "scaffold",
        "contrast",
    ]
    assert [chunk["source_index"] for chunk in result.ordered_chunks] == [1, 2, 3]


@pytest.mark.asyncio
async def test_pending_relations_are_ignored() -> None:
    reader = FakeReader(
        [_concept("A"), _concept("B"), _concept("C")],
        relations=[
            _relation("B", "A", status="pending"),
            _relation("C", "A", status="active"),
        ],
        chunks=[_chunk("b"), _chunk("c")],
        chunk_concepts={"b": {"B"}, "c": {"C"}},
    )

    result = await enrich_context("A", [_target("core")], reader, mode="scaffold")

    assert result.meta["scaffold_concepts"] == ["C"]
    assert result.meta["scaffold_chunk_ids"] == ["c"]


@pytest.mark.asyncio
async def test_no_hit_returns_original_core() -> None:
    reader = FakeReader([_concept("A")])

    result = await enrich_context("missing", [_target("c1"), _target("c2")], reader, mode="full")

    assert [chunk["id"] for chunk in result.core_chunks] == ["c1", "c2"]
    assert result.meta["query_concept_ids"] == []
    assert result.meta["scaffold_hit"] is False
    assert all(chunk["chunk_role"] == "core" for chunk in result.ordered_chunks)


@pytest.mark.asyncio
async def test_scaffold_engine_static_entrypoint_matches_function() -> None:
    reader = FakeReader([_concept("A")])

    result = await ScaffoldEngine.enrich("missing", [_target("core")], reader, mode="full")

    assert result.meta["mode"] == "full"
    assert result.core_chunks[0]["id"] == "core"

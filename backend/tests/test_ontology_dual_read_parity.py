"""Dual-profile read parity and read-only contract tests (plan §6.2)."""

from __future__ import annotations

from dataclasses import replace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.experimental.netqa.models import (
    ExpNetqaChunkConcept,
    ExpNetqaRelation,
)
from app.ontology import profiles
from app.ontology.profiles import OntologyProfileReader
from tests.test_ontology_profiles import (
    _build,
    _course,
    _document,
    _exp_chunk,
    _exp_concept,
    _exp_document,
    _exp_relation,
    _product_annotation,
    _product_chunk,
    _product_concept,
    _product_relation,
    _user,
)


@pytest.mark.asyncio
async def test_unified_read_flag_off_returns_none_for_both_engines(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = await _user(db_session, "parity-flag-owner", role="teacher")
    standard = await _course(db_session, owner, "standard")
    public = await _course(
        db_session, owner, "public", engine="netqa_v2_ed8", public=True
    )
    monkeypatch.setattr(profiles.settings, "ontology_unified_read_enabled", False)

    assert await profiles.resolve_for_chat(db_session, owner, standard.id, set()) is None
    assert await profiles.resolve_for_chat(db_session, owner, public.id, set()) is None


@pytest.mark.asyncio
async def test_product_and_netqa_profiles_return_identical_view_contracts(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = await _user(db_session, "parity-owner", role="teacher")
    standard = await _course(db_session, owner, "standard")
    build = await _build(db_session, standard, owner)
    product_doc = await _document(db_session, owner, standard, "standard.pdf")
    product_doc.id = "exp-doc-1"
    product_chunk = _product_chunk(product_doc, "chunk-1")
    product_chunk.content = "same content"
    product_chunk.chunk_metadata = {"unit_title": "same title", "section_path": "same path"}
    product_chunk.token_count = 10
    product_a = _product_concept(standard, owner, build, "A", "Alpha")
    product_b = _product_concept(standard, owner, build, "B", "Beta")
    product_a.section_path = "same path"
    product_b.section_path = "same path"

    public = await _course(
        db_session, owner, "public", engine="netqa_v2_ed8", public=True
    )
    await _document(
        db_session,
        owner,
        public,
        "mirror.pdf",
        vectorstore_path="exp_netqa:exp-doc-1",
    )
    netqa_chunk = _exp_chunk("chunk-1", "exp-doc-1")
    netqa_chunk.content = "same content"
    netqa_chunk.unit_title = "same title"
    netqa_chunk.section_path = "same path"
    netqa_chunk.unit_ordinal = 0
    netqa_chunk.token_count = 10
    netqa_chunk.locator = {"unit_title": "same title", "section_path": "same path"}
    netqa_a = _exp_concept("A")
    netqa_b = _exp_concept("B")
    netqa_a.name = "Alpha"
    netqa_a.aliases = ["Alpha"]
    netqa_a.section_path = "same path"
    netqa_a.chunk_count = 1
    netqa_b.name = "Beta"
    netqa_b.aliases = ["Beta"]
    netqa_b.section_path = "same path"
    netqa_b.chunk_count = 1

    db_session.add_all(
        [
            product_chunk,
            product_a,
            product_b,
            _product_relation(standard, owner, build, "A", "B"),
            _product_annotation(standard, build, "chunk-1", "A"),
            _product_annotation(standard, build, "chunk-1", "B"),
            _exp_document("exp-doc-1"),
            netqa_chunk,
            netqa_a,
            netqa_b,
            _exp_relation("active-ab", "A", "B"),
            ExpNetqaChunkConcept(chunk_id="chunk-1", concept_id="A"),
            ExpNetqaChunkConcept(chunk_id="chunk-1", concept_id="B"),
        ]
    )
    await db_session.commit()
    monkeypatch.setattr(profiles.settings, "ontology_unified_read_enabled", True)
    monkeypatch.setattr(
        db_session,
        "commit",
        AsyncMock(side_effect=AssertionError("profile reader must not commit")),
    )

    product = await profiles.resolve_for_chat(db_session, owner, standard.id, set())
    netqa = await profiles.resolve_for_chat(db_session, owner, public.id, set())
    assert isinstance(product, OntologyProfileReader)
    assert isinstance(netqa, OntologyProfileReader)
    assert product.read_only is True and netqa.read_only is True

    assert await product.get_concepts() == await netqa.get_concepts()
    assert await product.get_relations({"A", "B"}) == await netqa.get_relations({"A", "B"})
    product_chunks = await product.get_representative_chunks({"A"})
    netqa_chunks = await netqa.get_representative_chunks({"A"})
    assert [replace(chunk, token_count=None) for chunk in product_chunks] == [
        replace(chunk, token_count=None) for chunk in netqa_chunks
    ]
    assert (await product.get_concept_index()).match("Alpha") == {"A": 1}
    assert (await netqa.get_concept_index()).match("Alpha") == {"A": 1}
    assert await product.get_concept_ids_for_chunks({"chunk-1"}) == {"A", "B"}
    assert await netqa.get_concept_ids_for_chunks({"chunk-1"}) == {"A", "B"}
    assert not db_session.new and not db_session.dirty and not db_session.deleted

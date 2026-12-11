"""Read-only ontology profile adapter tests."""

from __future__ import annotations

import logging
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import (
    CourseSpace,
    Document,
    DocumentChunk,
    OntologyBuild,
    OntologyChunkConcept,
    OntologyConcept,
    OntologyRelation,
    User,
)
from app.exceptions import NotFoundError
from app.experimental.netqa.models import (
    ExpNetqaChunk,
    ExpNetqaChunkConcept,
    ExpNetqaConcept,
    ExpNetqaDocument,
    ExpNetqaRelation,
)
from app.ontology import profiles
from app.ontology.profiles import (
    NetqaReadOnlyProfileReader,
    ProductCourseProfileReader,
    resolve_for_chat,
)


async def _user(db: AsyncSession, name: str, *, role: str = "student") -> User:
    user = User(
        id=str(uuid.uuid4()),
        username=name,
        email=f"{name}@example.com",
        password_hash="x" * 60,
        role=role,
    )
    db.add(user)
    await db.commit()
    return user


async def _course(
    db: AsyncSession,
    owner: User,
    name: str,
    *,
    engine: str = "standard",
    public: bool = False,
    description: str | None = None,
) -> CourseSpace:
    course = CourseSpace(
        id=str(uuid.uuid4()),
        user_id=owner.id,
        name=name,
        ontology_engine=engine,
        is_public_course=public,
        description=description,
    )
    db.add(course)
    await db.commit()
    return course


async def _build(db: AsyncSession, course: CourseSpace, owner: User) -> OntologyBuild:
    build = OntologyBuild(
        id=str(uuid.uuid4()),
        course_space_id=course.id,
        user_id=owner.id,
        status="succeeded",
        doc_set_hash="hash",
    )
    db.add(build)
    await db.commit()
    return build


async def _document(
    db: AsyncSession,
    owner: User,
    course: CourseSpace | None,
    name: str,
    *,
    vectorstore_path: str | None = None,
) -> Document:
    document = Document(
        id=str(uuid.uuid4()),
        user_id=owner.id,
        course_space_id=course.id if course else None,
        filename=name,
        file_path=vectorstore_path or f"/tmp/{name}",
        status="ready",
        chunk_count=1,
        vectorstore_path=vectorstore_path,
    )
    db.add(document)
    await db.commit()
    return document


def _product_chunk(
    document: Document,
    chunk_id: str,
    *,
    index: int = 0,
    is_parent: bool = False,
    index_status: str = "ready",
) -> DocumentChunk:
    return DocumentChunk(
        id=chunk_id,
        document_id=document.id,
        content=f"content-{chunk_id}",
        chunk_index=index,
        chunk_metadata={"unit_title": f"title-{chunk_id}"},
        is_parent=is_parent,
        index_status=index_status,
    )


def _product_concept(
    course: CourseSpace,
    owner: User,
    build: OntologyBuild,
    concept_id: str,
    name: str,
) -> OntologyConcept:
    return OntologyConcept(
        course_space_id=course.id,
        lexicon_id=concept_id,
        user_id=owner.id,
        build_id=build.id,
        name=name,
        concept_type="CONCEPT",
        aliases=[name],
        chunk_count=1,
    )


def _product_relation(
    course: CourseSpace,
    owner: User,
    build: OntologyBuild,
    source: str,
    target: str,
    *,
    status: str = "active",
) -> OntologyRelation:
    return OntologyRelation(
        course_space_id=course.id,
        source_id=source,
        target_id=target,
        relation_type="PrerequisiteOf",
        strength="strong",
        status=status,
        user_id=owner.id,
        build_id=build.id,
        confidence=0.9,
        evidence_chunk_ids=[],
    )


def _product_annotation(
    course: CourseSpace,
    build: OntologyBuild,
    chunk_id: str,
    concept_id: str,
) -> OntologyChunkConcept:
    return OntologyChunkConcept(
        course_space_id=course.id,
        chunk_id=chunk_id,
        lexicon_id=concept_id,
        build_id=build.id,
    )


def _exp_document(document_id: str) -> ExpNetqaDocument:
    return ExpNetqaDocument(
        id=document_id,
        user_id="teacher",
        filename=f"{document_id}.pdf",
        source_type="slides",
        corpus_version="netqa_v2_ed8",
        file_sha256=f"hash-{document_id}",
        status="ready",
    )


def _exp_chunk(
    chunk_id: str,
    document_id: str,
    *,
    low_text: bool = False,
    duplicate_of: str | None = None,
    subsumed_by: str | None = None,
    embedding: list[float] | None = None,
) -> ExpNetqaChunk:
    if embedding is None and not low_text and duplicate_of is None and subsumed_by is None:
        embedding = [0.1]
    return ExpNetqaChunk(
        id=chunk_id,
        document_id=document_id,
        unit_type="slide",
        unit_ordinal=1,
        seq=uuid.uuid5(uuid.NAMESPACE_URL, chunk_id).int % (2**31),
        unit_title=f"title-{chunk_id}",
        section_path="chapter",
        content=f"content-{chunk_id}",
        token_count=10,
        unit_char_start=0,
        unit_char_end=20,
        content_hash=f"hash-{chunk_id}",
        embedding=embedding,
        low_text=low_text,
        duplicate_of=duplicate_of,
        subsumed_by=subsumed_by,
        chunking_policy="page_aware",
        metadata_={},
    )


def _exp_concept(concept_id: str, *, status: str = "active") -> ExpNetqaConcept:
    return ExpNetqaConcept(
        id=concept_id,
        name=concept_id,
        concept_type="CONCEPT",
        aliases=[concept_id],
        status=status,
    )


def _exp_relation(
    relation_id: str,
    source: str,
    target: str,
    *,
    status: str = "active",
) -> ExpNetqaRelation:
    return ExpNetqaRelation(
        id=relation_id,
        source_id=source,
        target_id=target,
        relation_type="PrerequisiteOf",
        strength="strong",
        status=status,
        confidence=0.9,
    )


def _enable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        profiles,
        "settings",
        SimpleNamespace(ontology_unified_read_enabled=True),
    )


@pytest.mark.asyncio
async def test_flag_off_is_noop_before_database_access(monkeypatch: pytest.MonkeyPatch) -> None:
    class NoDatabase:
        async def execute(self, *_args: object, **_kwargs: object) -> None:
            raise AssertionError("database must not be touched")

        async def get(self, *_args: object, **_kwargs: object) -> None:
            raise AssertionError("database must not be touched")

    monkeypatch.setattr(
        profiles,
        "settings",
        SimpleNamespace(ontology_unified_read_enabled=False),
    )
    user = User(id="u", username="u", email="u@example.com", password_hash="x")

    assert await resolve_for_chat(NoDatabase(), user, "course", set()) is None  # type: ignore[arg-type]


@pytest.mark.asyncio
@pytest.mark.parametrize("rag_enabled", [True, False])
async def test_resolve_warns_when_rag_enabled_without_unified_read(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    rag_enabled: bool,
) -> None:
    monkeypatch.setattr(
        profiles,
        "settings",
        SimpleNamespace(
            ontology_rag_enabled=rag_enabled,
            ontology_unified_read_enabled=False,
        ),
    )

    with caplog.at_level(logging.WARNING, logger="app.ontology.profiles"):
        result = await resolve_for_chat(object(), object(), "course", set())  # type: ignore[arg-type]

    assert result is None
    warning_messages = [
        record.getMessage() for record in caplog.records if record.levelno == logging.WARNING
    ]
    if rag_enabled:
        assert any(
            "ONTOLOGY_RAG_ENABLED=true but UNIFIED_READ=false" in message
            and "core retrieval" in message
            for message in warning_messages
        )
    else:
        assert warning_messages == []


@pytest.mark.asyncio
async def test_product_owner_reads_active_graph_and_filtered_chunks(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable(monkeypatch)
    owner = await _user(db_session, "owner")
    course = await _course(db_session, owner, "standard")
    build = await _build(db_session, course, owner)
    document = await _document(db_session, owner, course, "doc.pdf")
    ready = _product_chunk(document, "ready")
    parent = _product_chunk(document, "parent", is_parent=True)
    indexing = _product_chunk(document, "indexing", index_status="indexing")
    db_session.add_all([ready, parent, indexing])
    db_session.add_all(
        [
            _product_concept(course, owner, build, "A", "Alpha"),
            _product_concept(course, owner, build, "B", "Beta"),
            _product_relation(course, owner, build, "A", "B"),
            _product_relation(course, owner, build, "B", "A", status="pending"),
            _product_annotation(course, build, "ready", "A"),
            _product_annotation(course, build, "parent", "A"),
            _product_annotation(course, build, "indexing", "A"),
        ]
    )
    await db_session.commit()
    monkeypatch.setattr(
        db_session,
        "commit",
        AsyncMock(side_effect=AssertionError("profile reader must not commit")),
    )

    reader = await resolve_for_chat(db_session, owner, course.id, set())

    assert isinstance(reader, ProductCourseProfileReader)
    assert reader.profile == "product_course"
    assert reader.read_only is True
    concepts = await reader.get_concepts()
    assert [item.id for item in concepts] == ["A", "B"]
    assert all(item.status == "active" and item.section_path is None for item in concepts)
    assert (await reader.get_concept_index()).match("Alpha") == {"A": 1}
    relations = await reader.get_relations({"A", "B"})
    assert [(item.source_id, item.target_id, item.status) for item in relations] == [
        ("A", "B", "active")
    ]
    chunks = await reader.get_chunks_for_concepts({"A"})
    assert [item.id for item in chunks] == ["ready"]
    assert await reader.get_concept_ids_for_chunks({"ready", "parent", "indexing"}) == {"A"}
    assert not db_session.new and not db_session.dirty and not db_session.deleted


@pytest.mark.asyncio
async def test_product_public_course_exposes_graph_but_not_private_chunks(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable(monkeypatch)
    teacher = await _user(db_session, "teacher", role="teacher")
    student = await _user(db_session, "student")
    course = await _course(db_session, teacher, "public", public=True)
    build = await _build(db_session, course, teacher)
    document = await _document(db_session, teacher, course, "private.pdf")
    chunk = _product_chunk(document, "private-chunk")
    db_session.add_all(
        [
            chunk,
            _product_concept(course, teacher, build, "A", "Alpha"),
            _product_annotation(course, build, chunk.id, "A"),
        ]
    )
    await db_session.commit()

    reader = await resolve_for_chat(db_session, student, course.id, set())

    assert isinstance(reader, ProductCourseProfileReader)
    assert [item.id for item in await reader.get_concepts()] == ["A"]
    assert await reader.get_chunks_for_concepts({"A"}) == []


@pytest.mark.asyncio
async def test_product_private_course_is_rejected(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable(monkeypatch)
    teacher = await _user(db_session, "teacher", role="teacher")
    student = await _user(db_session, "student")
    course = await _course(db_session, teacher, "private")
    await _build(db_session, course, teacher)

    with pytest.raises(NotFoundError):
        await resolve_for_chat(db_session, student, course.id, set())


@pytest.mark.asyncio
async def test_valid_doc_ids_fallback_requires_one_accessible_built_course(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable(monkeypatch)
    owner = await _user(db_session, "owner")
    first = await _course(db_session, owner, "first")
    second = await _course(db_session, owner, "second")
    unbuilt = await _course(db_session, owner, "unbuilt")
    await _build(db_session, first, owner)
    await _build(db_session, second, owner)
    first_doc = await _document(db_session, owner, first, "first.pdf")
    second_doc = await _document(db_session, owner, second, "second.pdf")
    unbuilt_doc = await _document(db_session, owner, unbuilt, "unbuilt.pdf")

    reader = await resolve_for_chat(db_session, owner, None, {first_doc.id})
    assert isinstance(reader, ProductCourseProfileReader)
    assert await resolve_for_chat(db_session, owner, None, {first_doc.id, second_doc.id}) is None
    assert await resolve_for_chat(db_session, owner, None, {unbuilt_doc.id}) is None
    assert await resolve_for_chat(db_session, owner, None, {"missing-doc"}) is None


@pytest.mark.asyncio
async def test_valid_doc_ids_supports_description_references(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable(monkeypatch)
    owner = await _user(db_session, "owner")
    document = await _document(db_session, owner, None, "referenced.pdf")
    course = await _course(
        db_session,
        owner,
        "described",
        description=f'{{"source_doc_ids": ["{document.id}"]}}',
    )
    await _build(db_session, course, owner)

    reader = await resolve_for_chat(db_session, owner, None, {document.id})

    assert isinstance(reader, ProductCourseProfileReader)
    assert reader.scope_id == course.id


@pytest.mark.asyncio
async def test_unknown_engine_returns_none(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable(monkeypatch)
    owner = await _user(db_session, "owner")
    course = await _course(db_session, owner, "future", engine="future_engine")

    assert await resolve_for_chat(db_session, owner, course.id, set()) is None


@pytest.mark.asyncio
async def test_netqa_reader_is_scoped_to_mirror_documents_and_active_graph(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable(monkeypatch)
    teacher = await _user(db_session, "teacher", role="teacher")
    student = await _user(db_session, "student")
    course = await _course(
        db_session,
        teacher,
        "netqa",
        engine="netqa_v2_ed8",
        public=True,
    )
    mirror_one = await _document(
        db_session,
        teacher,
        course,
        "mirror-one.pdf",
        vectorstore_path="exp_netqa:exp-doc-1",
    )
    mirror_two = await _document(
        db_session,
        teacher,
        course,
        "mirror-two.pdf",
        vectorstore_path="exp_netqa:exp-doc-2",
    )
    await _document(db_session, teacher, course, "ordinary.pdf")
    valid_one = _exp_chunk("valid-one", "exp-doc-1")
    valid_two = _exp_chunk("valid-two", "exp-doc-2")
    outside = _exp_chunk("outside", "exp-doc-3")
    low_text = _exp_chunk("low-text", "exp-doc-1", low_text=True, embedding=[0.1])
    duplicate = _exp_chunk(
        "duplicate",
        "exp-doc-1",
        duplicate_of="valid-one",
        embedding=[0.1],
    )
    subsumed = _exp_chunk(
        "subsumed",
        "exp-doc-1",
        subsumed_by="valid-one",
        embedding=[0.1],
    )
    no_embedding = _exp_chunk("no-embedding", "exp-doc-1")
    no_embedding.embedding = None
    db_session.add_all(
        [
            _exp_document("exp-doc-1"),
            _exp_document("exp-doc-2"),
            _exp_document("exp-doc-3"),
            valid_one,
            valid_two,
            outside,
            low_text,
            duplicate,
            subsumed,
            no_embedding,
            _exp_concept("A"),
            _exp_concept("B"),
            _exp_concept("P", status="pending"),
            _exp_concept("X"),
            _exp_relation("active-ab", "A", "B"),
            _exp_relation("pending-ap", "A", "P", status="pending"),
            _exp_relation("outside-ax", "A", "X"),
            ExpNetqaChunkConcept(chunk_id="valid-one", concept_id="A"),
            ExpNetqaChunkConcept(chunk_id="valid-one", concept_id="P"),
            ExpNetqaChunkConcept(chunk_id="valid-two", concept_id="B"),
            ExpNetqaChunkConcept(chunk_id="outside", concept_id="X"),
            ExpNetqaChunkConcept(chunk_id="low-text", concept_id="A"),
            ExpNetqaChunkConcept(chunk_id="duplicate", concept_id="A"),
            ExpNetqaChunkConcept(chunk_id="subsumed", concept_id="A"),
            ExpNetqaChunkConcept(chunk_id="no-embedding", concept_id="A"),
        ]
    )
    await db_session.commit()
    monkeypatch.setattr(
        db_session,
        "commit",
        AsyncMock(side_effect=AssertionError("profile reader must not commit")),
    )

    reader = await resolve_for_chat(db_session, student, course.id, set())

    assert isinstance(reader, NetqaReadOnlyProfileReader)
    assert reader.profile == "netqa_readonly"
    assert reader.read_only is True
    assert mirror_one.vectorstore_path == "exp_netqa:exp-doc-1"
    assert mirror_two.vectorstore_path == "exp_netqa:exp-doc-2"
    assert {item.id for item in await reader.get_concepts()} == {"A", "B"}
    relations = await reader.get_relations({"A", "B"})
    assert [(item.source_id, item.target_id) for item in relations] == [
        ("A", "B"),
        ("A", "X"),
    ]
    chunks = await reader.get_chunks_for_concepts({"A", "B"})
    assert {item.id for item in chunks} == {"valid-one", "valid-two"}
    assert await reader.get_concept_ids_for_chunks(
        {"valid-one", "valid-two", "outside", "low-text", "duplicate", "subsumed", "no-embedding"}
    ) == {"A", "B"}
    assert not db_session.new and not db_session.dirty and not db_session.deleted


@pytest.mark.asyncio
async def test_netqa_without_mirror_documents_never_reads_global_chunks(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _enable(monkeypatch)
    teacher = await _user(db_session, "teacher", role="teacher")
    course = await _course(
        db_session,
        teacher,
        "netqa-no-mirror",
        engine="netqa_v2_ed8",
        public=True,
    )
    db_session.add_all(
        [
            _exp_document("exp-doc"),
            _exp_chunk("global-chunk", "exp-doc"),
            _exp_concept("A"),
            ExpNetqaChunkConcept(chunk_id="global-chunk", concept_id="A"),
        ]
    )
    await db_session.commit()

    assert await resolve_for_chat(db_session, teacher, course.id, set()) is None

    reader = NetqaReadOnlyProfileReader(db_session, teacher, course)
    assert await reader.get_concepts() == []
    assert await reader.get_chunks_for_concepts({"A"}) == []
    assert await reader.get_concept_ids_for_chunks({"global-chunk"}) == set()

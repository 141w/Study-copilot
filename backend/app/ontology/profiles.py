"""Read-only ontology profile adapters for product and NetQA courses."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Collection, Iterator, Mapping
from dataclasses import dataclass
from threading import RLock
from typing import Any, Protocol, TypeVar, runtime_checkable

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from app.config import settings
from app.db.database import (
    CourseSpace,
    Document,
    DocumentChunk,
    OntologyBuild,
    OntologyCacheState,
    OntologyChunkConcept,
    OntologyConcept,
    OntologyRelation,
    User,
)
from app.experimental.netqa.models import (
    ExpNetqaChunk,
    ExpNetqaChunkConcept,
    ExpNetqaConcept,
    ExpNetqaDocument,
    ExpNetqaRelation,
)
from app.experimental.netqa.ontology import Concept, ConceptIndex
from app.ontology.ir.filters import (
    ACTIVE,
    COURSE_CHUNK,
    NETQA_CHUNK,
    NOT_DELETED,
    PRODUCT_DOCUMENT,
    SUCCEEDED,
    sql,
)
from app.services import course_service
from app.services.course_ontology_service import chunk_payload

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ConceptView:
    id: str
    name: str
    type: str
    aliases: tuple[str, ...]
    section_path: str | None = None
    chunk_count: int = 0
    status: str = "active"


@dataclass(frozen=True, slots=True)
class RelationView:
    source_id: str
    target_id: str
    relation_type: str
    strength: str
    status: str
    confidence: float
    evidence_chunk_ids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ChunkView:
    id: str
    document_id: str
    content: str
    unit_title: str | None
    section_path: str | None
    unit_ordinal: int
    token_count: int | None = None
    locator: Mapping[str, Any] | None = None


class ConceptIndexLike(Protocol):
    def match(self, text: str) -> dict[str, int]: ...


_CONCEPT_CACHE_TTL_SEC = 60.0
_CACHE_MAXSIZE = 512
_CacheKey = TypeVar("_CacheKey")
_CacheValue = TypeVar("_CacheValue")


class _BoundedCache(dict[_CacheKey, _CacheValue]):
    """Small thread-safe LRU dict used by the process-wide profile caches."""

    def __init__(self, maxsize: int) -> None:
        if maxsize < 1:
            raise ValueError("maxsize must be positive")
        super().__init__()
        self.maxsize = maxsize
        self._lock = RLock()

    def __setitem__(self, key: _CacheKey, value: _CacheValue) -> None:
        with self._lock:
            dict.pop(self, key, None)
            if len(self) >= self.maxsize:
                dict.pop(self, next(iter(dict.keys(self))))
            dict.__setitem__(self, key, value)

    def get(self, key: _CacheKey, default: Any = None) -> Any:
        with self._lock:
            if key not in self:
                return default
            value = dict.pop(self, key)
            dict.__setitem__(self, key, value)
            return value

    def pop(self, key: _CacheKey, *args: Any) -> Any:
        with self._lock:
            return dict.pop(self, key, *args)

    def __iter__(self) -> Iterator[_CacheKey]:
        with self._lock:
            return iter(list(dict.keys(self)))

    def __len__(self) -> int:
        with self._lock:
            return dict.__len__(self)

    def clear(self) -> None:
        with self._lock:
            dict.clear(self)


_CONCEPT_CACHE: _BoundedCache[tuple[str, str, int], tuple[float, list[ConceptView]]] = (
    _BoundedCache(_CACHE_MAXSIZE)
)
_INDEX_CACHE: _BoundedCache[tuple[str, str, int], tuple[float, ConceptIndexLike]] = _BoundedCache(
    _CACHE_MAXSIZE
)
_RELATION_CACHE: _BoundedCache[tuple[str, str, int], tuple[float, list[RelationView]]] = (
    _BoundedCache(_CACHE_MAXSIZE)
)


async def _cache_epoch(db: AsyncSession, profile: str, scope_id: str) -> int:
    domain = "product_course" if profile == "product_course" else "netqa_exp"
    logical_scope = scope_id if domain == "product_course" else "netqa_v2_ed8"
    row = await db.get(OntologyCacheState, (domain, logical_scope))
    return int(row.epoch or 0) if row is not None else 0


def _cached_concepts(profile: str, scope_id: str, epoch: int) -> list[ConceptView] | None:
    entry = _CONCEPT_CACHE.get((profile, scope_id, epoch))
    if entry is None or time.monotonic() - entry[0] > _CONCEPT_CACHE_TTL_SEC:
        return None
    return list(entry[1])


def _cached_index(profile: str, scope_id: str, epoch: int) -> ConceptIndexLike | None:
    entry = _INDEX_CACHE.get((profile, scope_id, epoch))
    if entry is None or time.monotonic() - entry[0] > _CONCEPT_CACHE_TTL_SEC:
        return None
    return entry[1]


def _cached_relations(profile: str, scope_id: str, epoch: int) -> list[RelationView] | None:
    entry = _RELATION_CACHE.get((profile, scope_id, epoch))
    if entry is None or time.monotonic() - entry[0] > _CONCEPT_CACHE_TTL_SEC:
        return None
    return list(entry[1])


def invalidate_profile_concept_cache(profile: str, scope_id: str | None = None) -> None:
    for cache in (_CONCEPT_CACHE, _INDEX_CACHE, _RELATION_CACHE):
        for key in list(cache):
            if key[0] == profile and (scope_id is None or key[1] == scope_id):
                cache.pop(key, None)


@runtime_checkable
class OntologyProfileReader(Protocol):
    profile: str
    scope_id: str
    inferred_scope_id: str
    read_only: bool

    async def get_concepts(
        self, concept_ids: Collection[str] | None = None
    ) -> list[ConceptView]: ...

    async def get_concept_index(self) -> ConceptIndexLike: ...

    async def get_relations(
        self,
        concept_ids: Collection[str],
        *,
        relation_type: str | None = None,
    ) -> list[RelationView]: ...

    async def get_chunks_for_concepts(
        self,
        concept_ids: Collection[str],
        *,
        limit: int | None = None,
    ) -> list[ChunkView]: ...

    async def get_representative_chunks(self, concept_ids: Collection[str]) -> list[ChunkView]: ...

    async def get_concept_ids_for_chunks(self, chunk_ids: Collection[str]) -> set[str]: ...


def _aliases(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        return (value,) if value else ()
    if isinstance(value, (list, tuple, set, frozenset)):
        return tuple(str(item) for item in value if item)
    return ()


def _product_chunk_view(chunk: DocumentChunk) -> ChunkView:
    payload = chunk_payload(chunk)
    metadata = chunk.chunk_metadata or {}
    return ChunkView(
        id=payload["id"],
        document_id=chunk.document_id,
        content=payload["content"],
        unit_title=payload["unit_title"],
        section_path=payload["section_path"],
        unit_ordinal=payload["unit_ordinal"],
        locator=dict(metadata) if isinstance(metadata, Mapping) else None,
    )


class ProductCourseProfileReader:
    """SELECT-only reader for standard product ontology tables."""

    profile = "product_course"
    read_only = True

    def __init__(self, db: AsyncSession, user: User, course: CourseSpace) -> None:
        self.db = db
        self.user = user
        self.course = course
        self.scope_id = course.id
        self.inferred_scope_id = course.id
        self._concepts_cache: list[ConceptView] | None = None
        self._concept_index_cache: ConceptIndexLike | None = None
        self._relations_cache: list[RelationView] | None = None

    async def _allowed_document_ids(self) -> list[str]:
        documents = await course_service.get_course_documents(self.db, self.user, self.course.id)
        return [document.id for document in documents]

    async def get_concepts(
        self,
        concept_ids: Collection[str] | None = None,
    ) -> list[ConceptView]:
        epoch = await _cache_epoch(self.db, self.profile, self.scope_id)
        cached = _cached_concepts(self.profile, self.scope_id, epoch)
        if cached is not None:
            self._concepts_cache = cached
        if self._concepts_cache is None:
            rows = (
                (
                    await self.db.execute(
                        select(OntologyConcept)
                        .where(
                            OntologyConcept.course_space_id == self.course.id,
                            sql(ACTIVE, status=OntologyConcept.status),
                        )
                        .order_by(OntologyConcept.lexicon_id.asc())
                    )
                )
                .scalars()
                .all()
            )
            self._concepts_cache = [
                ConceptView(
                    id=row.lexicon_id,
                    name=row.name,
                    type=row.concept_type,
                    aliases=_aliases(row.aliases),
                    section_path=row.section_path,
                    chunk_count=row.chunk_count,
                    status=row.status,
                )
                for row in rows
            ]
            _CONCEPT_CACHE[(self.profile, self.scope_id, epoch)] = (
                time.monotonic(),
                list(self._concepts_cache),
            )
        if concept_ids is None:
            return list(self._concepts_cache)
        wanted = set(concept_ids)
        return [item for item in self._concepts_cache if item.id in wanted]

    async def get_concept_index(self) -> ConceptIndexLike:
        if self._concept_index_cache is not None:
            return self._concept_index_cache
        epoch = await _cache_epoch(self.db, self.profile, self.scope_id)
        cached = _cached_index(self.profile, self.scope_id, epoch)
        if cached is not None:
            self._concept_index_cache = cached
            return cached
        concepts = await self.get_concepts()
        self._concept_index_cache = ConceptIndex.from_concepts(
            Concept(
                id=item.id,
                name=item.name,
                type=item.type,
                aliases=item.aliases,
            )
            for item in concepts
        )
        _INDEX_CACHE[(self.profile, self.scope_id, epoch)] = (
            time.monotonic(),
            self._concept_index_cache,
        )
        return self._concept_index_cache

    async def get_relations(
        self,
        concept_ids: Collection[str],
        *,
        relation_type: str | None = None,
    ) -> list[RelationView]:
        if not concept_ids:
            return []
        if self._relations_cache is None:
            epoch = await _cache_epoch(self.db, self.profile, self.scope_id)
            cached = _cached_relations(self.profile, self.scope_id, epoch)
            if cached is not None:
                self._relations_cache = cached
        if self._relations_cache is None:
            rows = (
                (
                    await self.db.execute(
                        select(OntologyRelation)
                        .where(
                            OntologyRelation.course_space_id == self.course.id,
                            sql(ACTIVE, status=OntologyRelation.status),
                        )
                        .order_by(
                            OntologyRelation.source_id.asc(),
                            OntologyRelation.target_id.asc(),
                            OntologyRelation.relation_type.asc(),
                        )
                    )
                )
                .scalars()
                .all()
            )
            self._relations_cache = [
                RelationView(
                    source_id=row.source_id,
                    target_id=row.target_id,
                    relation_type=row.relation_type,
                    strength=row.strength,
                    status=row.status,
                    confidence=row.confidence,
                    evidence_chunk_ids=_aliases(row.evidence_chunk_ids),
                )
                for row in rows
            ]
            _RELATION_CACHE[(self.profile, self.scope_id, epoch)] = (
                time.monotonic(),
                list(self._relations_cache),
            )
        ids = set(concept_ids)
        return [
            row
            for row in self._relations_cache
            if (row.source_id in ids or row.target_id in ids)
            and (relation_type is None or row.relation_type == relation_type)
        ]

    async def get_chunks_for_concepts(
        self,
        concept_ids: Collection[str],
        *,
        limit: int | None = None,
    ) -> list[ChunkView]:
        if not concept_ids:
            return []
        document_ids = await self._allowed_document_ids()
        if not document_ids:
            return []
        annotated_chunk_ids = (
            select(OntologyChunkConcept.chunk_id)
            .where(
                OntologyChunkConcept.course_space_id == self.course.id,
                OntologyChunkConcept.lexicon_id.in_(set(concept_ids)),
            )
            .distinct()
        )
        stmt = (
            select(DocumentChunk)
            .options(defer(DocumentChunk.embedding))
            .where(
                DocumentChunk.document_id.in_(document_ids),
                sql(
                    COURSE_CHUNK,
                    is_parent=DocumentChunk.is_parent,
                    index_status=DocumentChunk.index_status,
                ),
                DocumentChunk.id.in_(annotated_chunk_ids),
            )
        )
        stmt = stmt.order_by(
            DocumentChunk.document_id.asc(),
            DocumentChunk.chunk_index.asc(),
            DocumentChunk.id.asc(),
        )
        if limit is not None:
            stmt = stmt.limit(max(0, limit))
        rows = (await self.db.execute(stmt)).scalars().all()
        return [_product_chunk_view(row) for row in rows]

    async def get_representative_chunks(self, concept_ids: Collection[str]) -> list[ChunkView]:
        if not concept_ids:
            return []
        document_ids = await self._allowed_document_ids()
        if not document_ids:
            return []
        ranked = (
            select(
                OntologyChunkConcept.lexicon_id,
                OntologyChunkConcept.chunk_id,
                func.row_number()
                .over(
                    partition_by=OntologyChunkConcept.lexicon_id,
                    order_by=(
                        OntologyChunkConcept.weight.desc(),
                        OntologyChunkConcept.chunk_id.asc(),
                    ),
                )
                .label("rn"),
            )
            .join(DocumentChunk, OntologyChunkConcept.chunk_id == DocumentChunk.id)
            .where(
                OntologyChunkConcept.course_space_id == self.course.id,
                OntologyChunkConcept.lexicon_id.in_(set(concept_ids)),
                DocumentChunk.document_id.in_(document_ids),
                sql(
                    COURSE_CHUNK,
                    is_parent=DocumentChunk.is_parent,
                    index_status=DocumentChunk.index_status,
                ),
            )
            .subquery()
        )
        stmt = (
            select(DocumentChunk)
            .options(defer(DocumentChunk.embedding))
            .join(ranked, ranked.c.chunk_id == DocumentChunk.id)
            .where(
                ranked.c.rn == 1,
                DocumentChunk.document_id.in_(document_ids),
                sql(
                    COURSE_CHUNK,
                    is_parent=DocumentChunk.is_parent,
                    index_status=DocumentChunk.index_status,
                ),
            )
            .order_by(ranked.c.lexicon_id.asc())
        )
        rows = (await self.db.execute(stmt)).scalars().all()
        return [_product_chunk_view(row) for row in rows]

    async def get_concept_ids_for_chunks(self, chunk_ids: Collection[str]) -> set[str]:
        if not chunk_ids:
            return set()
        document_ids = await self._allowed_document_ids()
        if not document_ids:
            return set()
        allowed_chunks = select(DocumentChunk.id).where(
            DocumentChunk.document_id.in_(document_ids),
            sql(
                COURSE_CHUNK,
                is_parent=DocumentChunk.is_parent,
                index_status=DocumentChunk.index_status,
            ),
        )
        rows = await self.db.execute(
            select(OntologyChunkConcept.lexicon_id).where(
                OntologyChunkConcept.course_space_id == self.course.id,
                OntologyChunkConcept.chunk_id.in_(set(chunk_ids)),
                OntologyChunkConcept.chunk_id.in_(allowed_chunks),
            )
        )
        return set(rows.scalars().all())


class NetqaReadOnlyProfileReader:
    """SELECT-only NetQA reader scoped to a course's mirror documents."""

    profile = "netqa_readonly"
    read_only = True

    def __init__(self, db: AsyncSession, user: User, course: CourseSpace) -> None:
        self.db = db
        self.user = user
        self.course = course
        self.scope_id = course.id
        self.inferred_scope_id = "netqa_v2_ed8"
        self._mirror_cache: list[str] | None = None
        self._scope_cache: set[str] | None = None
        self._concepts_cache: list[ConceptView] | None = None
        self._concept_index_cache: ConceptIndexLike | None = None
        self._relations_cache: list[RelationView] | None = None

    async def _mirror_document_ids(self) -> list[str]:
        if self._mirror_cache is not None:
            return self._mirror_cache
        rows = (
            (
                await self.db.execute(
                    select(Document.vectorstore_path).where(
                        Document.course_space_id == self.course.id,
                        sql(
                            PRODUCT_DOCUMENT,
                            deleted_at=Document.deleted_at,
                            status=Document.status,
                        ),
                        Document.vectorstore_path.like("exp_netqa:%"),
                    )
                )
            )
            .scalars()
            .all()
        )
        mirror_ids = [row.removeprefix("exp_netqa:") for row in rows if row]
        mirror_ids = [item for item in mirror_ids if item]
        if not mirror_ids:
            return []
        corpus_rows = (
            (
                await self.db.execute(
                    select(ExpNetqaDocument.id).where(
                        ExpNetqaDocument.id.in_(mirror_ids),
                        ExpNetqaDocument.corpus_version == "netqa_v2_ed8",
                    )
                )
            )
            .scalars()
            .all()
        )
        self._mirror_cache = list(corpus_rows)
        return self._mirror_cache

    @staticmethod
    def _chunk_filters() -> tuple[Any, ...]:
        return (
            sql(
                NETQA_CHUNK,
                low_text=ExpNetqaChunk.low_text,
                duplicate_of=ExpNetqaChunk.duplicate_of,
                subsumed_by=ExpNetqaChunk.subsumed_by,
                embedding=ExpNetqaChunk.embedding,
            ),
        )

    def _scoped_concept_ids_query(self, document_ids: Collection[str]) -> Any:
        return (
            select(ExpNetqaChunkConcept.concept_id)
            .join(ExpNetqaChunk, ExpNetqaChunkConcept.chunk_id == ExpNetqaChunk.id)
            .where(
                ExpNetqaChunk.document_id.in_(set(document_ids)),
                *self._chunk_filters(),
            )
        )

    async def _scoped_concept_ids(self, document_ids: Collection[str]) -> set[str]:
        if self._scope_cache is None:
            rows = (
                (await self.db.execute(self._scoped_concept_ids_query(document_ids)))
                .scalars()
                .all()
            )
            self._scope_cache = set(rows)
        return self._scope_cache

    async def get_concepts(
        self,
        concept_ids: Collection[str] | None = None,
    ) -> list[ConceptView]:
        if concept_ids is not None and not concept_ids:
            return []
        document_ids = await self._mirror_document_ids()
        if not document_ids:
            return []
        scoped_ids = await self._scoped_concept_ids(document_ids)
        if not scoped_ids:
            return []
        epoch = await _cache_epoch(self.db, self.profile, self.scope_id)
        cached = _cached_concepts(self.profile, self.scope_id, epoch)
        if cached is not None:
            self._concepts_cache = cached
        if self._concepts_cache is None:
            rows = (
                (
                    await self.db.execute(
                        select(ExpNetqaConcept)
                        .where(
                            sql(ACTIVE, status=ExpNetqaConcept.status),
                            ExpNetqaConcept.id.in_(scoped_ids),
                        )
                        .order_by(ExpNetqaConcept.id.asc())
                    )
                )
                .scalars()
                .all()
            )
            self._concepts_cache = [
                ConceptView(
                    id=row.id,
                    name=row.name,
                    type=row.concept_type,
                    aliases=_aliases(row.aliases),
                    section_path=row.section_path,
                    chunk_count=row.chunk_count,
                    status=row.status,
                )
                for row in rows
            ]
            _CONCEPT_CACHE[(self.profile, self.scope_id, epoch)] = (
                time.monotonic(),
                list(self._concepts_cache),
            )
        if concept_ids is None:
            return list(self._concepts_cache)
        wanted = set(concept_ids)
        return [item for item in self._concepts_cache if item.id in wanted]

    async def get_concept_index(self) -> ConceptIndexLike:
        if self._concept_index_cache is not None:
            return self._concept_index_cache
        epoch = await _cache_epoch(self.db, self.profile, self.scope_id)
        cached = _cached_index(self.profile, self.scope_id, epoch)
        if cached is not None:
            self._concept_index_cache = cached
            return cached
        concepts = await self.get_concepts()
        self._concept_index_cache = ConceptIndex.from_concepts(
            Concept(
                id=item.id,
                name=item.name,
                type=item.type,
                aliases=item.aliases,
            )
            for item in concepts
        )
        _INDEX_CACHE[(self.profile, self.scope_id, epoch)] = (
            time.monotonic(),
            self._concept_index_cache,
        )
        return self._concept_index_cache

    async def get_relations(
        self,
        concept_ids: Collection[str],
        *,
        relation_type: str | None = None,
    ) -> list[RelationView]:
        if not concept_ids:
            return []
        if self._relations_cache is None:
            epoch = await _cache_epoch(self.db, self.profile, self.scope_id)
            cached = _cached_relations(self.profile, self.scope_id, epoch)
            if cached is not None:
                self._relations_cache = cached
        if self._relations_cache is None:
            rows = (
                (
                    await self.db.execute(
                        select(ExpNetqaRelation)
                        .where(sql(ACTIVE, status=ExpNetqaRelation.status))
                        .order_by(
                            ExpNetqaRelation.source_id.asc(),
                            ExpNetqaRelation.target_id.asc(),
                            ExpNetqaRelation.relation_type.asc(),
                        )
                    )
                )
                .scalars()
                .all()
            )
            self._relations_cache = [
                RelationView(
                    source_id=row.source_id,
                    target_id=row.target_id,
                    relation_type=row.relation_type,
                    strength=row.strength,
                    status=row.status,
                    confidence=row.confidence,
                    evidence_chunk_ids=_aliases(row.evidence_chunk_ids),
                )
                for row in rows
            ]
            _RELATION_CACHE[(self.profile, self.scope_id, epoch)] = (
                time.monotonic(),
                list(self._relations_cache),
            )
        ids = set(concept_ids)
        return [
            row
            for row in self._relations_cache
            if (row.source_id in ids or row.target_id in ids)
            and (relation_type is None or row.relation_type == relation_type)
        ]

    async def get_chunks_for_concepts(
        self,
        concept_ids: Collection[str],
        *,
        limit: int | None = None,
    ) -> list[ChunkView]:
        if not concept_ids:
            return []
        document_ids = await self._mirror_document_ids()
        if not document_ids:
            return []
        stmt = (
            select(
                ExpNetqaChunk.id,
                ExpNetqaChunk.document_id,
                ExpNetqaChunk.content,
                ExpNetqaChunk.unit_title,
                ExpNetqaChunk.section_path,
                ExpNetqaChunk.unit_ordinal,
                ExpNetqaChunk.token_count,
                ExpNetqaChunk.locator,
                func.max(ExpNetqaChunkConcept.weight).label("annotation_weight"),
            )
            .join(
                ExpNetqaChunkConcept,
                ExpNetqaChunkConcept.chunk_id == ExpNetqaChunk.id,
            )
            .where(
                ExpNetqaChunkConcept.concept_id.in_(set(concept_ids)),
                ExpNetqaChunk.document_id.in_(set(document_ids)),
                *self._chunk_filters(),
            )
            .group_by(
                ExpNetqaChunk.id,
                ExpNetqaChunk.document_id,
                ExpNetqaChunk.content,
                ExpNetqaChunk.unit_title,
                ExpNetqaChunk.section_path,
                ExpNetqaChunk.unit_ordinal,
                ExpNetqaChunk.token_count,
                ExpNetqaChunk.locator,
            )
            .order_by(
                func.max(ExpNetqaChunkConcept.weight).desc(),
                ExpNetqaChunk.id.asc(),
            )
        )
        if limit is not None:
            stmt = stmt.limit(max(0, limit))
        rows = (await self.db.execute(stmt)).mappings().all()
        return [
            ChunkView(
                id=row["id"],
                document_id=row["document_id"],
                content=row["content"],
                unit_title=row["unit_title"],
                section_path=row["section_path"],
                unit_ordinal=row["unit_ordinal"],
                token_count=row["token_count"],
                locator=dict(row["locator"] or {}),
            )
            for row in rows
        ]

    async def get_representative_chunks(self, concept_ids: Collection[str]) -> list[ChunkView]:
        if not concept_ids:
            return []
        document_ids = await self._mirror_document_ids()
        if not document_ids:
            return []
        ranked = (
            select(
                ExpNetqaChunkConcept.concept_id,
                ExpNetqaChunkConcept.chunk_id,
                func.row_number()
                .over(
                    partition_by=ExpNetqaChunkConcept.concept_id,
                    order_by=(
                        ExpNetqaChunkConcept.weight.desc(),
                        ExpNetqaChunkConcept.chunk_id.asc(),
                    ),
                )
                .label("rn"),
            )
            .join(
                ExpNetqaConcept,
                ExpNetqaChunkConcept.concept_id == ExpNetqaConcept.id,
            )
            .join(ExpNetqaChunk, ExpNetqaChunkConcept.chunk_id == ExpNetqaChunk.id)
            .where(
                sql(ACTIVE, status=ExpNetqaConcept.status),
                ExpNetqaChunkConcept.concept_id.in_(set(concept_ids)),
                ExpNetqaChunk.document_id.in_(set(document_ids)),
                *self._chunk_filters(),
            )
            .subquery()
        )
        stmt = (
            select(
                ExpNetqaChunk.id,
                ExpNetqaChunk.document_id,
                ExpNetqaChunk.content,
                ExpNetqaChunk.unit_title,
                ExpNetqaChunk.section_path,
                ExpNetqaChunk.unit_ordinal,
                ExpNetqaChunk.token_count,
                ExpNetqaChunk.locator,
            )
            .join(ranked, ranked.c.chunk_id == ExpNetqaChunk.id)
            .where(
                ranked.c.rn == 1,
                ExpNetqaChunk.document_id.in_(set(document_ids)),
                *self._chunk_filters(),
            )
            .order_by(ranked.c.concept_id.asc())
        )
        rows = (await self.db.execute(stmt)).mappings().all()
        return [
            ChunkView(
                id=row["id"],
                document_id=row["document_id"],
                content=row["content"],
                unit_title=row["unit_title"],
                section_path=row["section_path"],
                unit_ordinal=row["unit_ordinal"],
                token_count=row["token_count"],
                locator=dict(row["locator"] or {}),
            )
            for row in rows
        ]

    async def get_concept_ids_for_chunks(self, chunk_ids: Collection[str]) -> set[str]:
        if not chunk_ids:
            return set()
        document_ids = await self._mirror_document_ids()
        if not document_ids:
            return set()
        allowed_chunks = select(ExpNetqaChunk.id).where(
            ExpNetqaChunk.document_id.in_(set(document_ids)),
            *self._chunk_filters(),
        )
        rows = (
            (
                await self.db.execute(
                    select(ExpNetqaChunkConcept.concept_id)
                    .join(
                        ExpNetqaConcept,
                        ExpNetqaChunkConcept.concept_id == ExpNetqaConcept.id,
                    )
                    .where(
                        sql(ACTIVE, status=ExpNetqaConcept.status),
                        ExpNetqaChunkConcept.chunk_id.in_(set(chunk_ids)),
                        ExpNetqaChunkConcept.chunk_id.in_(allowed_chunks),
                    )
                )
            )
            .scalars()
            .all()
        )
        return set(rows)


async def _has_successful_build(db: AsyncSession, course_id: str) -> bool:
    row = (
        await db.execute(
            select(OntologyBuild.id)
            .where(
                OntologyBuild.course_space_id == course_id,
                sql(SUCCEEDED, status=OntologyBuild.status),
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    return row is not None


async def _reader_for_course(
    db: AsyncSession,
    user: User,
    course: CourseSpace,
) -> OntologyProfileReader | None:
    engine = course.ontology_engine or "standard"
    if engine == "netqa_v2_ed8":
        reader = NetqaReadOnlyProfileReader(db, user, course)
        if not await reader._mirror_document_ids():
            return None
        return reader
    if engine != "standard":
        return None
    if not await _has_successful_build(db, course.id):
        return None
    return ProductCourseProfileReader(db, user, course)


def _description_document_ids(description: str | None) -> set[str]:
    if not description:
        return set()
    try:
        payload = json.loads(description)
    except (TypeError, ValueError):
        return set()
    if not isinstance(payload, dict):
        return set()
    raw_ids = payload.get("source_doc_ids") or payload.get("doc_ids") or []
    if not isinstance(raw_ids, list):
        return set()
    return {str(item) for item in raw_ids if item}


async def _document_course_map(
    db: AsyncSession,
    user: User,
    document_ids: set[str],
) -> dict[str, set[str]]:
    if not document_ids:
        return {}
    rows = (
        await db.execute(
            select(Document.id, Document.course_space_id).where(
                Document.id.in_(document_ids),
                sql(NOT_DELETED, deleted_at=Document.deleted_at),
            )
        )
    ).all()
    accessible_courses = await course_service.list_accessible_courses(db, user)
    accessible_course_ids = {course.id for course in accessible_courses}
    course_map: dict[str, set[str]] = {}
    for document_id, course_id in rows:
        if course_id is not None and course_id in accessible_course_ids:
            course_map.setdefault(document_id, set()).add(course_id)

    for course in accessible_courses:
        referenced = _description_document_ids(course.description) & document_ids
        for document_id in referenced:
            course_map.setdefault(document_id, set()).add(course.id)
    return course_map


async def resolve_for_chat(
    db: AsyncSession,
    user: User,
    course_space_id: str | None,
    valid_doc_ids: Collection[str],
) -> OntologyProfileReader | None:
    """Resolve a read-only profile, or return None for a zero-impact fallback."""

    if not bool(getattr(settings, "ontology_unified_read_enabled", False)):
        if bool(getattr(settings, "ontology_rag_enabled", False)):
            logger.warning(
                "ONTOLOGY_RAG_ENABLED=true but UNIFIED_READ=false; "
                "ontology chat enrichment is disabled and core retrieval will be used"
            )
        return None

    if course_space_id:
        course = await course_service.get_accessible_course(db, user, course_space_id)
        return await _reader_for_course(db, user, course)

    document_ids = set(valid_doc_ids)
    if not document_ids:
        return None
    course_map = await _document_course_map(db, user, document_ids)
    if any(document_id not in course_map for document_id in document_ids):
        return None
    candidate_course_ids: set[str] = set()
    for course_ids in course_map.values():
        candidate_course_ids.update(course_ids)
    if len(candidate_course_ids) != 1:
        return None
    course_id = next(iter(candidate_course_ids))
    course = await course_service.get_accessible_course(db, user, course_id)
    return await _reader_for_course(db, user, course)

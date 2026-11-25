"""SQLAlchemy models for the isolated NetQA corpus (exp_ prefix).

These tables are intentionally separate from document_chunks: the main product's
analysis/progress statistics must not see experimental slices.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB

# JSONB on PostgreSQL, JSON on SQLite (tests / embedded fallback).
_JSON = JSONB().with_variant(JSON, "sqlite")
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base, _Vector


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class ExpNetqaDocument(Base):
    __tablename__ = "exp_netqa_documents"
    __table_args__ = (
        Index("ix_exp_netqa_documents_user", "user_id"),
        Index("ix_exp_netqa_documents_version", "corpus_version"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36))
    filename: Mapped[str] = mapped_column(String(255))
    source_type: Mapped[str] = mapped_column(String(32))
    corpus_version: Mapped[str] = mapped_column(String(32))
    file_sha256: Mapped[str] = mapped_column(String(64))
    page_count: Mapped[int] = mapped_column(Integer, default=0)
    char_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="ready")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class ExpNetqaUnit(Base):
    __tablename__ = "exp_netqa_units"

    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("exp_netqa_documents.id", ondelete="CASCADE"), primary_key=True
    )
    unit_type: Mapped[str] = mapped_column(String(16), primary_key=True)
    ordinal: Mapped[int] = mapped_column(Integer, primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    text_hash: Mapped[str] = mapped_column(String(64))
    unit_title: Mapped[str | None] = mapped_column(String(255))
    section_path: Mapped[str | None] = mapped_column(String(255))
    locator: Mapped[dict] = mapped_column(_JSON, default=dict)
    low_text: Mapped[bool] = mapped_column(Boolean, default=False)
    char_count: Mapped[int] = mapped_column(Integer, default=0)
    metadata_: Mapped[dict] = mapped_column(_JSON, name="metadata", default=dict)
    answer: Mapped[str | None] = mapped_column(Text)
    analysis: Mapped[str | None] = mapped_column(Text)


class ExpNetqaChunk(Base):
    __tablename__ = "exp_netqa_chunks"
    __table_args__ = (
        UniqueConstraint(
            "document_id", "unit_type", "unit_ordinal", "seq",
            name="uq_exp_netqa_chunks_unit_seq",
        ),
        Index("ix_exp_netqa_chunks_unit", "document_id", "unit_type", "unit_ordinal"),
        Index("ix_exp_netqa_chunks_hash", "content_hash"),
        Index(
            "ix_exp_netqa_chunks_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
            postgresql_where=text(
                "low_text = FALSE AND duplicate_of IS NULL "
                "AND subsumed_by IS NULL AND embedding IS NOT NULL"
            ),
        ),
    )

    id: Mapped[str] = mapped_column(String(96), primary_key=True)
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("exp_netqa_documents.id", ondelete="CASCADE")
    )
    unit_type: Mapped[str] = mapped_column(String(16))
    unit_ordinal: Mapped[int] = mapped_column(Integer)
    seq: Mapped[int] = mapped_column(Integer)
    unit_title: Mapped[str | None] = mapped_column(String(255))
    section_path: Mapped[str | None] = mapped_column(String(255))
    locator: Mapped[dict] = mapped_column(_JSON, default=dict)
    context_header: Mapped[str | None] = mapped_column(String(512))
    content: Mapped[str] = mapped_column(Text)
    token_count: Mapped[int] = mapped_column(Integer)
    unit_char_start: Mapped[int] = mapped_column(Integer)
    unit_char_end: Mapped[int] = mapped_column(Integer)
    content_hash: Mapped[str] = mapped_column(String(64))
    embedding: Mapped[list[float] | None] = mapped_column(_Vector(768), nullable=True)
    low_text: Mapped[bool] = mapped_column(Boolean, default=False)
    duplicate_of: Mapped[str | None] = mapped_column(String(96))
    subsumed_by: Mapped[str | None] = mapped_column(String(96))
    chunking_policy: Mapped[str] = mapped_column(String(32))
    metadata_: Mapped[dict] = mapped_column(_JSON, name="metadata", default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class ExpNetqaConcept(Base):
    """Teaching ontology concept (A-Box instance)."""

    __tablename__ = "exp_netqa_concepts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), index=True)
    concept_type: Mapped[str] = mapped_column(String(32), index=True)
    aliases: Mapped[list] = mapped_column(_JSON, default=list)
    section_path: Mapped[str | None] = mapped_column(String(128))
    description: Mapped[str | None] = mapped_column(Text)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    #: 候选状态机：active（默认，种子概念与人工终审通过）|
    #: pending（LLM 增量抽取的新候选，未终审）| rejected（人工驳回）。
    #: 实体链接只认 active——pending 概念不得进入检索路径。
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class ExpNetqaRelation(Base):
    """Candidate / verified teaching relation with evidence coordinates."""

    __tablename__ = "exp_netqa_relations"
    __table_args__ = (UniqueConstraint("source_id", "target_id", "relation_type"),)

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    source_id: Mapped[str] = mapped_column(String(64), index=True)
    target_id: Mapped[str] = mapped_column(String(64), index=True)
    relation_type: Mapped[str] = mapped_column(String(32), index=True)
    strength: Mapped[str] = mapped_column(String(16), default="weak")
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    signal: Mapped[str] = mapped_column(String(96), default="")
    evidence_chunk_ids: Mapped[list] = mapped_column(_JSON, default=list)
    evidence_question_ids: Mapped[list] = mapped_column(_JSON, default=list)
    #: LLM 复判结论（confirm | reject | uncertain）。None = 尚未复判。
    llm_verdict: Mapped[str | None] = mapped_column(String(16))
    #: LLM 给出的判定理由（人审时一并展示）。
    llm_reason: Mapped[str | None] = mapped_column(Text)
    #: LLM 引用的原文证据句。llm_judge 硬校验它必须是证据切片的真实连续子串，
    #: 否则判幻觉、强制维持 pending 并记 quote_mismatch。
    evidence_quote: Mapped[str | None] = mapped_column(Text)
    #: 人工终审溯源。reviewed_by 存用户 id，reviewed_at 为终审时间。
    reviewed_by: Mapped[str | None] = mapped_column(String(36))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class ExpNetqaChunkConcept(Base):
    """0-LLM chunk -> concept annotation (many-to-many)."""

    __tablename__ = "exp_netqa_chunk_concepts"

    chunk_id: Mapped[str] = mapped_column(String(96), primary_key=True)
    concept_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    occurrences: Mapped[int] = mapped_column(Integer, default=1)
    weight: Mapped[float] = mapped_column(Float, default=0.0)

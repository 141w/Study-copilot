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

"""add isolated NetQA corpus tables (exp_ prefix)

Revision ID: a3b4c5d6e7f8
Revises: f3a4b5c6d7e8
Create Date: 2026-10-25

These tables are intentionally separate from document_chunks. They store the
nine-slide-course corpus, unit-level text (one row per slide/page/section/
question), and span-based chunks with a partial HNSW index that only covers
retrievable rows.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "a3b4c5d6e7f8"
down_revision: str | Sequence[str] | None = "f3a4b5c6d7e8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.execute(
        """
        CREATE TABLE exp_netqa_documents (
            id VARCHAR(36) NOT NULL,
            user_id VARCHAR(36) NOT NULL,
            filename VARCHAR(255) NOT NULL,
            source_type VARCHAR(32) NOT NULL,
            corpus_version VARCHAR(32) NOT NULL,
            file_sha256 CHAR(64) NOT NULL,
            page_count INTEGER DEFAULT 0 NOT NULL,
            char_count INTEGER DEFAULT 0 NOT NULL,
            status VARCHAR(16) DEFAULT 'ready' NOT NULL,
            created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW() NOT NULL,
            PRIMARY KEY (id)
        )
        """
    )
    op.execute("CREATE INDEX ix_exp_netqa_documents_user ON exp_netqa_documents(user_id)")
    op.execute(
        "CREATE INDEX ix_exp_netqa_documents_version ON exp_netqa_documents(corpus_version)"
    )

    op.execute(
        """
        CREATE TABLE exp_netqa_units (
            document_id VARCHAR(36) NOT NULL,
            unit_type VARCHAR(16) NOT NULL,
            ordinal INTEGER NOT NULL,
            text TEXT NOT NULL,
            text_hash CHAR(64) NOT NULL,
            unit_title VARCHAR(255),
            section_path VARCHAR(255),
            locator JSONB DEFAULT '{}'::jsonb NOT NULL,
            low_text BOOLEAN DEFAULT FALSE NOT NULL,
            char_count INTEGER DEFAULT 0 NOT NULL,
            metadata JSONB DEFAULT '{}'::jsonb NOT NULL,
            answer TEXT,
            analysis TEXT,
            PRIMARY KEY (document_id, unit_type, ordinal),
            FOREIGN KEY (document_id) REFERENCES exp_netqa_documents(id) ON DELETE CASCADE
        )
        """
    )

    op.execute(
        """
        CREATE TABLE exp_netqa_chunks (
            id VARCHAR(96) NOT NULL,
            document_id VARCHAR(36) NOT NULL,
            unit_type VARCHAR(16) NOT NULL,
            unit_ordinal INTEGER NOT NULL,
            seq INTEGER NOT NULL,
            unit_title VARCHAR(255),
            section_path VARCHAR(255),
            locator JSONB DEFAULT '{}'::jsonb NOT NULL,
            context_header VARCHAR(512),
            content TEXT NOT NULL,
            token_count INTEGER NOT NULL,
            unit_char_start INTEGER NOT NULL,
            unit_char_end INTEGER NOT NULL,
            content_hash CHAR(64) NOT NULL,
            embedding vector(768),
            low_text BOOLEAN DEFAULT FALSE NOT NULL,
            duplicate_of VARCHAR(96),
            subsumed_by VARCHAR(96),
            chunking_policy VARCHAR(32) NOT NULL,
            metadata JSONB DEFAULT '{}'::jsonb NOT NULL,
            created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW() NOT NULL,
            PRIMARY KEY (id),
            UNIQUE (document_id, unit_type, unit_ordinal, seq),
            FOREIGN KEY (document_id) REFERENCES exp_netqa_documents(id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_exp_netqa_chunks_unit "
        "ON exp_netqa_chunks(document_id, unit_type, unit_ordinal)"
    )
    op.execute("CREATE INDEX ix_exp_netqa_chunks_hash ON exp_netqa_chunks(content_hash)")
    op.execute(
        """
        CREATE INDEX ix_exp_netqa_chunks_embedding
        ON exp_netqa_chunks USING hnsw (embedding vector_cosine_ops)
        WHERE low_text = FALSE
          AND duplicate_of IS NULL
          AND subsumed_by IS NULL
          AND embedding IS NOT NULL
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS exp_netqa_chunks")
    op.execute("DROP TABLE IF EXISTS exp_netqa_units")
    op.execute("DROP TABLE IF EXISTS exp_netqa_documents")

"""align exp_netqa columns/constraints with ORM models

Revision ID: b4c5d6e7f8a9
Revises: a3b4c5d6e7f8
Create Date: 2026-10-25

The initial migration used CHAR(64) and unnamed constraints, while the ORM
models declare String(64) and a named unique constraint. Align the database
with the models so create_all and alembic produce the same shape.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "b4c5d6e7f8a9"
down_revision: str | Sequence[str] | None = "a3b4c5d6e7f8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE exp_netqa_documents ALTER COLUMN file_sha256 TYPE VARCHAR(64)"
    )
    op.execute("ALTER TABLE exp_netqa_units ALTER COLUMN text_hash TYPE VARCHAR(64)")
    op.execute("ALTER TABLE exp_netqa_chunks ALTER COLUMN content_hash TYPE VARCHAR(64)")

    # The unit table's PK already enforces (document_id, unit_type, ordinal);
    # drop the redundant unique constraint emitted by the first migration.
    op.execute(
        "ALTER TABLE exp_netqa_units "
        "DROP CONSTRAINT IF EXISTS exp_netqa_units_document_id_unit_type_ordinal_key"
    )

    # Name the chunk unique constraint to match the ORM model.
    op.execute(
        "ALTER TABLE exp_netqa_chunks "
        "DROP CONSTRAINT IF EXISTS exp_netqa_chunks_document_id_unit_type_unit_ordinal_seq_key"
    )
    op.execute(
        "ALTER TABLE exp_netqa_chunks "
        "DROP CONSTRAINT IF EXISTS uq_exp_netqa_chunks_unit_seq"
    )
    op.execute(
        "ALTER TABLE exp_netqa_chunks "
        "ADD CONSTRAINT uq_exp_netqa_chunks_unit_seq "
        "UNIQUE (document_id, unit_type, unit_ordinal, seq)"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE exp_netqa_chunks "
        "DROP CONSTRAINT IF EXISTS uq_exp_netqa_chunks_unit_seq"
    )
    op.execute(
        "ALTER TABLE exp_netqa_chunks "
        "ADD CONSTRAINT exp_netqa_chunks_document_id_unit_type_unit_ordinal_seq_key "
        "UNIQUE (document_id, unit_type, unit_ordinal, seq)"
    )
    op.execute(
        "ALTER TABLE exp_netqa_units "
        "ADD CONSTRAINT exp_netqa_units_document_id_unit_type_ordinal_key "
        "UNIQUE (document_id, unit_type, ordinal)"
    )
    op.execute(
        "ALTER TABLE exp_netqa_documents ALTER COLUMN file_sha256 TYPE CHAR(64)"
    )
    op.execute("ALTER TABLE exp_netqa_units ALTER COLUMN text_hash TYPE CHAR(64)")
    op.execute("ALTER TABLE exp_netqa_chunks ALTER COLUMN content_hash TYPE CHAR(64)")

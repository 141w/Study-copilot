"""Add product-chat telemetry columns to the shared QA log.

Revision ID: d3e4f5a6b7c8
Revises: c2d3e4f5a6b7
Create Date: 2026-12-08

Existing NetQA rows keep their historical meaning through the safe
``netqa_ask`` default.  The new columns are nullable so downgrade remains safe.
"""

import sqlalchemy as sa

from alembic import op

revision: str = "d3e4f5a6b7c8"
down_revision: str | None = "c2d3e4f5a6b7"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "exp_netqa_qa_logs",
        sa.Column(
            "entry_channel",
            sa.String(length=32),
            nullable=True,
            server_default="netqa_ask",
        ),
    )
    op.add_column(
        "exp_netqa_qa_logs",
        sa.Column("ontology_profile", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "exp_netqa_qa_logs",
        sa.Column("hit_chunk_count", sa.Integer(), nullable=True, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("exp_netqa_qa_logs", "hit_chunk_count")
    op.drop_column("exp_netqa_qa_logs", "ontology_profile")
    op.drop_column("exp_netqa_qa_logs", "entry_channel")

"""backfill state defaults and enforce non-null

Revision ID: a9c0d1e2f3a4
Revises: a8d9e0f1a2b3
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "a9c0d1e2f3a4"
down_revision = "a8d9e0f1a2b3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE quizzes SET status = 'ready' WHERE status IS NULL")
    op.execute("UPDATE quizzes SET version = '1.0' WHERE version IS NULL")
    op.execute("UPDATE course_spaces SET version = '1.0' WHERE version IS NULL")
    for table in ("ontology_relations", "exp_netqa_relations"):
        op.execute(f"UPDATE {table} SET version = '1.0' WHERE version IS NULL")
    op.alter_column("quizzes", "status", existing_type=sa.String(length=16), nullable=False, server_default="ready")
    op.alter_column("quizzes", "version", existing_type=sa.String(length=32), nullable=False, server_default="1.0")
    op.alter_column("course_spaces", "version", existing_type=sa.String(length=32), nullable=False, server_default="1.0")
    for table in ("ontology_relations", "exp_netqa_relations"):
        op.alter_column(table, "version", existing_type=sa.String(length=32), nullable=False, server_default="1.0")


def downgrade() -> None:
    for table in ("exp_netqa_relations", "ontology_relations"):
        op.alter_column(table, "version", existing_type=sa.String(length=32), nullable=True, server_default=None)
    op.alter_column("course_spaces", "version", existing_type=sa.String(length=32), nullable=True, server_default=None)
    op.alter_column("quizzes", "version", existing_type=sa.String(length=32), nullable=True, server_default=None)
    op.alter_column("quizzes", "status", existing_type=sa.String(length=16), nullable=True, server_default=None)

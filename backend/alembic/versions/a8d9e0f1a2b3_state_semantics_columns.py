"""state semantics columns for relations/quizzes/courses

Revision ID: a8d9e0f1a2b3
Revises: a7c8d9e0f1a2
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "a8d9e0f1a2b3"
down_revision = "a7c8d9e0f1a2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("ontology_relations", "exp_netqa_relations"):
        op.add_column(table, sa.Column("valid_from", sa.DateTime(), nullable=True))
        op.add_column(table, sa.Column("valid_to", sa.DateTime(), nullable=True))
        op.add_column(table, sa.Column("version", sa.String(length=32), nullable=True))
    op.add_column("quizzes", sa.Column("status", sa.String(length=16), nullable=True))
    op.add_column("quizzes", sa.Column("version", sa.String(length=32), nullable=True))
    op.add_column("course_spaces", sa.Column("version", sa.String(length=32), nullable=True))


def downgrade() -> None:
    for table in ("exp_netqa_relations", "ontology_relations"):
        op.drop_column(table, "version")
        op.drop_column(table, "valid_to")
        op.drop_column(table, "valid_from")
    op.drop_column("quizzes", "version")
    op.drop_column("quizzes", "status")
    op.drop_column("course_spaces", "version")

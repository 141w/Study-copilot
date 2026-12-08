"""Add natural-key uniqueness for materialized inferred relations.

Revision ID: a6b7c8d9e0f1
Revises: f5a6b7c8d9e0
Create Date: 2026-12-08
"""

import sqlalchemy as sa
from alembic import op

revision: str = "a6b7c8d9e0f1"
down_revision: str | None = "f5a6b7c8d9e0"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "ontology_cache_state",
        sa.Column("domain", sa.String(length=32), nullable=False),
        sa.Column("scope_id", sa.String(length=64), nullable=False),
        sa.Column("epoch", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("domain", "scope_id", name="pk_ontology_cache_state"),
    )
    op.execute(
        "UPDATE ontology_inferred_relations SET status = 'active' WHERE status = 'inferred'"
    )
    op.alter_column(
        "ontology_inferred_relations",
        "status",
        server_default="active",
    )
    op.execute(
        """
        DELETE FROM ontology_inferred_relations
        WHERE id NOT IN (
            SELECT MIN(id)
            FROM ontology_inferred_relations
            GROUP BY domain, scope_id, source_id, target_id, relation_type, rule_code
        )
        """
    )
    op.create_unique_constraint(
        "uq_ontology_inferred_relation_natural_key",
        "ontology_inferred_relations",
        [
            "domain",
            "scope_id",
            "source_id",
            "target_id",
            "relation_type",
            "rule_code",
        ],
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS ontology_cache_state")
    op.alter_column(
        "ontology_inferred_relations",
        "status",
        server_default="inferred",
    )
    op.drop_constraint(
        "uq_ontology_inferred_relation_natural_key",
        "ontology_inferred_relations",
        type_="unique",
    )

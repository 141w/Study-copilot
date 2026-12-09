"""Add ontology inferred relations, entity links and aligned review columns.

Revision ID: e4f5a6b7c8d9
Revises: d3e4f5a6b7c8
Create Date: 2026-12-08
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "e4f5a6b7c8d9"
down_revision: str | None = "d3e4f5a6b7c8"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "ontology_concepts",
        sa.Column("status", sa.String(length=16), nullable=False, server_default="active"),
    )
    op.add_column(
        "ontology_concepts",
        sa.Column("section_path", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "ontology_relations",
        sa.Column("llm_verdict", sa.String(length=16), nullable=True),
    )
    op.add_column("ontology_relations", sa.Column("llm_reason", sa.Text(), nullable=True))
    op.add_column("ontology_relations", sa.Column("evidence_quote", sa.Text(), nullable=True))
    op.add_column("ontology_relations", sa.Column("reviewed_by", sa.String(length=36), nullable=True))
    op.add_column("ontology_relations", sa.Column("reviewed_at", sa.DateTime(), nullable=True))

    op.create_table(
        "ontology_inferred_relations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("domain", sa.String(length=32), nullable=False),
        sa.Column("scope_id", sa.String(length=64), nullable=False),
        sa.Column("source_id", sa.String(length=64), nullable=False),
        sa.Column("target_id", sa.String(length=64), nullable=False),
        sa.Column("relation_type", sa.String(length=32), nullable=False),
        sa.Column("rule_code", sa.String(length=8), nullable=False),
        sa.Column("rule_version", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="inferred"),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0"),
        sa.Column("depends_on_edge_keys", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("source_build_id", sa.String(length=36), nullable=True),
        sa.Column("computed_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("invalidated_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_ontology_inferred_scope_status",
        "ontology_inferred_relations",
        ["scope_id", "status"],
    )
    op.create_index(
        "ix_ontology_inferred_source_build",
        "ontology_inferred_relations",
        ["source_build_id"],
    )
    op.execute(
        "CREATE INDEX ix_ontology_inferred_depends_gin "
        "ON ontology_inferred_relations USING gin (depends_on_edge_keys)"
    )

    op.create_table(
        "ontology_entity_links",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("domain", sa.String(length=32), nullable=False),
        sa.Column("scope_id", sa.String(length=64), nullable=False),
        sa.Column("asset_type", sa.String(length=32), nullable=False),
        sa.Column("asset_id", sa.String(length=64), nullable=False),
        sa.Column("concept_id", sa.String(length=64), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="1"),
        sa.Column("source_kind", sa.String(length=32), nullable=False, server_default="0llm_match"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint(
            "scope_id",
            "asset_type",
            "asset_id",
            "concept_id",
            name="uq_ontology_entity_links_asset_concept",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_ontology_entity_links_scope_asset",
        "ontology_entity_links",
        ["scope_id", "asset_type", "asset_id"],
    )
    op.create_index(
        "ix_ontology_entity_links_concept",
        "ontology_entity_links",
        ["scope_id", "concept_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_ontology_entity_links_concept", table_name="ontology_entity_links")
    op.drop_index("ix_ontology_entity_links_scope_asset", table_name="ontology_entity_links")
    op.drop_table("ontology_entity_links")

    op.execute("DROP INDEX IF EXISTS ix_ontology_inferred_depends_gin")
    op.drop_index("ix_ontology_inferred_source_build", table_name="ontology_inferred_relations")
    op.drop_index("ix_ontology_inferred_scope_status", table_name="ontology_inferred_relations")
    op.drop_table("ontology_inferred_relations")

    op.drop_column("ontology_relations", "reviewed_at")
    op.drop_column("ontology_relations", "reviewed_by")
    op.drop_column("ontology_relations", "evidence_quote")
    op.drop_column("ontology_relations", "llm_reason")
    op.drop_column("ontology_relations", "llm_verdict")
    op.drop_column("ontology_concepts", "section_path")
    op.drop_column("ontology_concepts", "status")

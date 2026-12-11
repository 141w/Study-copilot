"""ontology action/state semantics

Revision ID: a7c8d9e0f1a2
Revises: a6b7c8d9e0f1
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "a7c8d9e0f1a2"
down_revision = "a6b7c8d9e0f1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ontology_action_specs",
        sa.Column("id", sa.String(length=128), primary_key=True),
        sa.Column("action_type", sa.String(length=64), nullable=False, unique=True),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("target_type", sa.String(length=64), nullable=False),
        sa.Column("input_schema", sa.JSON(), nullable=True),
        sa.Column("output_schema", sa.JSON(), nullable=True),
        sa.Column("preconditions", sa.JSON(), nullable=True),
        sa.Column("postconditions", sa.JSON(), nullable=True),
        sa.Column("effects", sa.JSON(), nullable=True),
        sa.Column("allowed_roles", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_ontology_action_specs_type", "ontology_action_specs", ["action_type"])
    op.create_index("ix_ontology_action_specs_status", "ontology_action_specs", ["status"])
    op.create_table(
        "ontology_action_runs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("action_spec_id", sa.String(length=128), nullable=True),
        sa.Column("action_type", sa.String(length=64), nullable=False),
        sa.Column("actor_id", sa.String(length=36), nullable=True),
        sa.Column("target_urn", sa.String(length=256), nullable=True),
        sa.Column("input_json", sa.JSON(), nullable=True),
        sa.Column("result_json", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("trace_id", sa.String(length=64), nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_ontology_action_runs_actor", "ontology_action_runs", ["actor_id"])
    op.create_index("ix_ontology_action_runs_status", "ontology_action_runs", ["status"])
    op.create_index("ix_ontology_action_runs_created", "ontology_action_runs", ["started_at"])
    op.create_table(
        "ontology_state_assertions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("subject_urn", sa.String(length=256), nullable=False),
        sa.Column("state_type", sa.String(length=64), nullable=False),
        sa.Column("value", sa.JSON(), nullable=True),
        sa.Column("valid_from", sa.DateTime(), nullable=True),
        sa.Column("valid_to", sa.DateTime(), nullable=True),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("recorded_by", sa.String(length=36), nullable=True),
        sa.Column("recorded_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_ontology_state_subject", "ontology_state_assertions", ["subject_urn"])
    op.create_index("ix_ontology_state_type", "ontology_state_assertions", ["state_type"])


def downgrade() -> None:
    op.drop_table("ontology_state_assertions")
    op.drop_table("ontology_action_runs")
    op.drop_table("ontology_action_specs")

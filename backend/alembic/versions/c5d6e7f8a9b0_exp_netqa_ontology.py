"""create exp_netqa ontology tables

Revision ID: c5d6e7f8a9b0
Revises: b4c5d6e7f8a9
Create Date: 2026-10-26

Three tables for the teaching ontology:

* ``exp_netqa_concepts``        - canonical concept (A-Box) with alias list
* ``exp_netqa_relations``       - candidate / verified relation with evidence
* ``exp_netqa_chunk_concepts``  - 0-LLM chunk -> concept annotation
"""

from collections.abc import Sequence

from alembic import op

revision: str = "c5d6e7f8a9b0"
down_revision: str | Sequence[str] | None = "b4c5d6e7f8a9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS exp_netqa_concepts (
            id VARCHAR(64) PRIMARY KEY,
            name VARCHAR(128) NOT NULL,
            concept_type VARCHAR(32) NOT NULL,
            aliases JSONB NOT NULL DEFAULT '[]'::jsonb,
            section_path VARCHAR(128),
            description TEXT,
            chunk_count INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_exp_netqa_concepts_name ON exp_netqa_concepts (name)")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_exp_netqa_concepts_type ON exp_netqa_concepts (concept_type)"
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS exp_netqa_relations (
            id VARCHAR(128) PRIMARY KEY,
            source_id VARCHAR(64) NOT NULL,
            target_id VARCHAR(64) NOT NULL,
            relation_type VARCHAR(32) NOT NULL,
            strength VARCHAR(16) NOT NULL DEFAULT 'weak',
            status VARCHAR(16) NOT NULL DEFAULT 'pending',
            confidence DOUBLE PRECISION NOT NULL DEFAULT 0,
            signal VARCHAR(32) NOT NULL DEFAULT '',
            evidence_chunk_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
            evidence_question_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
            created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT now(),
            CONSTRAINT uq_exp_netqa_relations_triple
                UNIQUE (source_id, target_id, relation_type)
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_exp_netqa_relations_source ON exp_netqa_relations (source_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_exp_netqa_relations_target ON exp_netqa_relations (target_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_exp_netqa_relations_type ON exp_netqa_relations (relation_type)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_exp_netqa_relations_status ON exp_netqa_relations (status)"
    )

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS exp_netqa_chunk_concepts (
            chunk_id VARCHAR(96) NOT NULL,
            concept_id VARCHAR(64) NOT NULL,
            occurrences INTEGER NOT NULL DEFAULT 1,
            weight DOUBLE PRECISION NOT NULL DEFAULT 0,
            PRIMARY KEY (chunk_id, concept_id)
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_exp_netqa_chunk_concepts_concept "
        "ON exp_netqa_chunk_concepts (concept_id)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS exp_netqa_chunk_concepts")
    op.execute("DROP TABLE IF EXISTS exp_netqa_relations")
    op.execute("DROP TABLE IF EXISTS exp_netqa_concepts")

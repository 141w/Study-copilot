"""Phase 2 schema contract: inferred edges stay separate and links are unique."""

from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

from app.db.database import (
    OntologyConcept,
    OntologyEntityLink,
    OntologyInferredRelation,
    OntologyRelation,
)

BACKEND = Path(__file__).resolve().parents[1]


def test_m2_migration_is_single_head_and_reversible_source_exists():
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    script = ScriptDirectory.from_config(cfg)
    assert len(script.get_heads()) == 1
    revision = script.get_revision("e4f5a6b7c8d9")
    assert revision is not None and revision.down_revision == "d3e4f5a6b7c8"
    m3 = script.get_revision("f5a6b7c8d9e0")
    assert m3 is not None and m3.down_revision == "e4f5a6b7c8d9"
    source = (BACKEND / "alembic/versions/e4f5a6b7c8d9_ontology_phase2.py").read_text()
    assert "def upgrade()" in source and "def downgrade()" in source
    assert "USING gin (depends_on_edge_keys)" in source


def test_m2_orm_contract():
    assert OntologyConcept.__table__.c.status.server_default is not None
    assert "section_path" in OntologyConcept.__table__.c
    assert {"llm_verdict", "llm_reason", "evidence_quote", "reviewed_by", "reviewed_at"} <= set(
        OntologyRelation.__table__.c.keys()
    )
    assert OntologyInferredRelation.__tablename__ != OntologyRelation.__tablename__
    assert {"depends_on_edge_keys", "rule_code", "rule_version", "status"} <= set(
        OntologyInferredRelation.__table__.c.keys()
    )
    unique = {
        tuple(constraint.columns.keys()) for constraint in OntologyEntityLink.__table__.constraints
    }
    assert ("scope_id", "asset_type", "asset_id", "concept_id") in unique

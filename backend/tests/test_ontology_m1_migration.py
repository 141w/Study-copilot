"""M1 telemetry migration is reversible and preserves historical QA rows."""

import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

BACKEND = Path(__file__).resolve().parents[1]
MIGRATION = (
    BACKEND
    / "alembic/versions/d3e4f5a6b7c8_add_product_chat_qa_telemetry.py"
)


def _load_migration():
    spec = importlib.util.spec_from_file_location("ontology_m1_migration", MIGRATION)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_m1_upgrade_and_downgrade_preserve_legacy_rows():
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(
            sa.text(
                "CREATE TABLE exp_netqa_qa_logs "
                "(id VARCHAR(36) PRIMARY KEY, query TEXT NOT NULL)"
            )
        )
        conn.execute(
            sa.text("INSERT INTO exp_netqa_qa_logs (id, query) VALUES (:id, :query)"),
            {"id": "legacy", "query": "historical question"},
        )
        migration = _load_migration()
        migration.op = Operations(MigrationContext.configure(conn))

        migration.upgrade()
        columns = {c["name"] for c in sa.inspect(conn).get_columns("exp_netqa_qa_logs")}
        assert {"entry_channel", "ontology_profile", "hit_chunk_count"} <= columns
        row = conn.execute(
            sa.text(
                "SELECT query, entry_channel, ontology_profile, hit_chunk_count "
                "FROM exp_netqa_qa_logs WHERE id = 'legacy'"
            )
        ).mappings().one()
        assert dict(row) == {
            "query": "historical question",
            "entry_channel": "netqa_ask",
            "ontology_profile": None,
            "hit_chunk_count": 0,
        }

        migration.downgrade()
        columns = {c["name"] for c in sa.inspect(conn).get_columns("exp_netqa_qa_logs")}
        assert columns == {"id", "query"}
        assert conn.execute(sa.text("SELECT count(*) FROM exp_netqa_qa_logs")).scalar_one() == 1


def test_qa_log_model_exposes_telemetry_columns():
    from app.db.database import ExpNetqaQaLog

    table = ExpNetqaQaLog.__table__
    assert {"entry_channel", "ontology_profile", "hit_chunk_count"} <= set(table.columns.keys())
    assert table.c.entry_channel.server_default is not None

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

from app.experimental.netqa.models import ExpNetqaChunk


def test_create_all_ddl_uses_pgvector_and_hnsw():
    table = ExpNetqaChunk.__table__
    ddl = str(CreateTable(table).compile(dialect=postgresql.dialect()))
    assert "embedding vector(768)" in ddl
    assert "ix_exp_netqa_chunks_document_id" not in ddl
    indexes = "\n".join(
        str(CreateIndex(ix).compile(dialect=postgresql.dialect()))
        for ix in table.indexes
    )
    assert "USING hnsw" in indexes
    assert "ix_exp_netqa_chunks_unit" in indexes

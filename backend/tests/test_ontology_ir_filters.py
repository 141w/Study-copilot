"""Equivalence tests for shared thin-IR retrieval filters."""

from __future__ import annotations

from sqlalchemy import Column, Integer, MetaData, String, Table, create_engine, select

from app.ontology.ir.evaluator import evaluate
from app.ontology.ir.filters import (
    ACTIVE,
    COURSE_CHUNK,
    NETQA_CHUNK,
    NON_PARENT_CHUNK,
    PRODUCT_DOCUMENT,
    SCAFFOLD_RELATION,
    TEXT_CHUNK,
    VECTOR_CHUNK,
    raw_sql,
    sql,
)


def test_filter_constants_match_legacy_python_semantics() -> None:
    assert evaluate(ACTIVE, {"status": "active"})
    assert not evaluate(ACTIVE, {"status": "pending"})
    assert evaluate(COURSE_CHUNK, {"is_parent": False, "index_status": "ready"})
    assert not evaluate(COURSE_CHUNK, {"is_parent": None, "index_status": "ready"})
    assert evaluate(PRODUCT_DOCUMENT, {"deleted_at": None, "status": "ready"})
    assert not evaluate(PRODUCT_DOCUMENT, {"deleted_at": "2026-01-01", "status": "ready"})
    assert evaluate(NETQA_CHUNK, {"low_text": False, "duplicate_of": None, "subsumed_by": None, "embedding": [0.1]})
    assert not evaluate(NETQA_CHUNK, {"low_text": True, "duplicate_of": None, "subsumed_by": None, "embedding": [0.1]})
    assert evaluate(SCAFFOLD_RELATION, {"status": "active", "relation_type": "ContrastsWith"})
    assert not evaluate(SCAFFOLD_RELATION, {"status": "stale", "relation_type": "ContrastsWith"})
    assert not evaluate(SCAFFOLD_RELATION, {"status": "active", "relation_type": "PartOf"})


def test_raw_filters_preserve_null_and_channel_semantics_on_sqlite() -> None:
    engine = create_engine("sqlite://")
    metadata = MetaData()
    chunks = Table(
        "document_chunks",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("is_parent", String),
        Column("embedding", String),
    )
    metadata.create_all(engine)
    rows = [
        {"id": 1, "is_parent": None, "embedding": "[0.1]"},
        {"id": 2, "is_parent": "0", "embedding": "[0.1]"},
        {"id": 3, "is_parent": "1", "embedding": "[0.1]"},
        {"id": 4, "is_parent": "0", "embedding": None},
        {"id": 5, "is_parent": None, "embedding": None},
    ]
    with engine.begin() as conn:
        conn.execute(chunks.insert(), rows)
    vector_where = raw_sql(VECTOR_CHUNK, "document_chunks", ("is_parent", "embedding"))
    text_where = raw_sql(TEXT_CHUNK, "document_chunks", ("is_parent", "embedding"))
    with engine.connect() as conn:
        vector_ids = set(conn.exec_driver_sql(f"SELECT id FROM document_chunks WHERE {vector_where}").scalars())
        text_ids = set(conn.exec_driver_sql(f"SELECT id FROM document_chunks WHERE {text_where}").scalars())
    assert vector_ids == {1, 2}
    assert text_ids == {1, 2, 4, 5}
    assert vector_where.startswith("(") and text_where.startswith("(")
    with engine.connect() as conn:
        scoped_ids = set(
            conn.exec_driver_sql(
                f"SELECT id FROM document_chunks WHERE id IN (2) AND {text_where}"
            ).scalars()
        )
    assert scoped_ids == {2}
    assert evaluate(NON_PARENT_CHUNK, {"is_parent": None})
    engine.dispose()


def test_sqlalchemy_filter_compiles_for_orm_columns() -> None:
    engine = create_engine("sqlite://")
    metadata = MetaData()
    chunks = Table(
        "course_chunks",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("is_parent", String),
        Column("index_status", String),
    )
    metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(chunks.insert(), [{"id": 1, "is_parent": "0", "index_status": "ready"}])
    predicate = sql(COURSE_CHUNK, is_parent=chunks.c.is_parent, index_status=chunks.c.index_status)
    with engine.connect() as conn:
        assert conn.execute(select(chunks.c.id).where(predicate)).scalars().all() == [1]
    engine.dispose()

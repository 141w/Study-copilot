"""课程知识图谱：迁移链与 ORM 约束（S1）。

这两条是评审 P0 的回归护栏：

* alembic 必须保持单 head——2026-09 曾因双 head 导致启动迁移卡死；
* ontology_chunk_concepts 主键必须含 course_space_id，否则同一份课件被两门课程
  引用时第二门课程建图会撞主键（初版方案的实际缺陷）。
"""

from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

from app.db import Base

BACKEND = Path(__file__).resolve().parents[1]
#: 产品侧课程图谱迁移。后续每次新增迁移都会让 head 前移，
#: 所以这里钉的是「链上必须包含它」而非「它就是 head」——
#: 否则每加一个迁移这个测试就误报一次（曾发生过）。
COURSE_ONTOLOGY_REVISION = "0f1e2d3c4b5a"
#: 实验通道本体初始迁移，产品侧迁移必须挂在它之后。
EXP_ONTOLOGY_REVISION = "c5d6e7f8a9b0"


def _script() -> ScriptDirectory:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    return ScriptDirectory.from_config(cfg)


def test_alembic_has_single_head():
    """单 head 是不变量；具体 revision id 随新迁移前移，不该在此钉死。"""
    heads = _script().get_heads()
    assert len(heads) == 1, f"expected exactly one head, got {heads}"


def test_course_ontology_migration_is_in_the_chain():
    """产品图谱迁移必须仍在链上，且挂在实验通道迁移之后（两条链不交错）。"""
    script = _script()
    rev = script.get_revision(COURSE_ONTOLOGY_REVISION)
    assert rev is not None
    assert rev.down_revision == EXP_ONTOLOGY_REVISION


def test_ontology_tables_registered():
    for name in (
        "ontology_builds",
        "ontology_concepts",
        "ontology_relations",
        "ontology_chunk_concepts",
    ):
        assert name in Base.metadata.tables


def test_chunk_concept_pk_includes_course_space():
    table = Base.metadata.tables["ontology_chunk_concepts"]
    assert [c.name for c in table.primary_key.columns] == [
        "course_space_id",
        "chunk_id",
        "lexicon_id",
    ]


def test_chunk_concept_cascades_from_document_chunk():
    table = Base.metadata.tables["ontology_chunk_concepts"]
    # 不能用 next(iter(...))：两条外键的迭代顺序不保证（单跑与全量跑会挑到不同的一条）
    fk = next(fk for fk in table.foreign_keys if fk.parent.name == "chunk_id")
    assert fk.column.table.name == "document_chunks"
    assert fk.ondelete == "CASCADE"


def test_concept_and_relation_pk_shapes():
    concepts = Base.metadata.tables["ontology_concepts"]
    assert [c.name for c in concepts.primary_key.columns] == ["course_space_id", "lexicon_id"]
    relations = Base.metadata.tables["ontology_relations"]
    assert [c.name for c in relations.primary_key.columns] == [
        "course_space_id",
        "source_id",
        "target_id",
        "relation_type",
    ]

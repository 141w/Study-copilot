"""course ontology (product channel)

Revision ID: 0f1e2d3c4b5a
Revises: c5d6e7f8a9b0
Create Date: 2026-11-03

课程知识图谱产品侧四表（plan: docs/2-ARCHITECTURE/course-knowledge-graph-plan.md）。
与实验通道 exp_netqa_* 三表同构，差异只有两处：

* 每行带 (user_id, course_space_id)，按课程实例化并按租户隔离；
* 新增 ontology_builds 承载运行记录 / 并发闸门 / 过期判定。

相对初版方案的两处强制修正：

* ontology_chunk_concepts 主键含 course_space_id——同一份课件被两门课程引用时
  不再撞主键（初版 (chunk_id, lexicon_id) 在第二门课程建图时必然冲突）；
* ontology_chunk_concepts.chunk_id 外键 CASCADE——切片删除自动连带清理标注，
  不需要在 document_service 里逐处补钩子。

并发闸门用 PG 部分唯一索引实现（同一课程同时只允许一条 pending/running）。
该索引只在迁移里建、不进 ORM metadata：SQLite 测试库不支持 WHERE 子句的部分索引，
若写进模型会让 create_all 生成「每课程只能有一行」的普通唯一索引，破坏重复构建。
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0f1e2d3c4b5a"
down_revision: str | None = "c5d6e7f8a9b0"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "ontology_builds",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("course_space_id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("doc_set_hash", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("concept_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("relation_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("active_relation_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("chunk_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("annotated_chunk_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("coverage", sa.Float(), nullable=False, server_default="0"),
        sa.Column("cq_passed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cq_total", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cq_report", postgresql.JSONB(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["course_space_id"], ["course_spaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ontology_builds_course_space_id", "ontology_builds", ["course_space_id"])
    op.create_index("ix_ontology_builds_user_id", "ontology_builds", ["user_id"])
    op.create_index("ix_ontology_builds_status", "ontology_builds", ["status"])
    # 并发闸门：同一课程同时最多一条未终态构建。部分索引只在 PG 有效。
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_ontology_builds_open "
        "ON ontology_builds (course_space_id) "
        "WHERE status IN ('pending', 'running')"
    )

    op.create_table(
        "ontology_concepts",
        sa.Column("course_space_id", sa.String(), nullable=False),
        sa.Column("lexicon_id", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("build_id", sa.String(), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("concept_type", sa.String(length=32), nullable=False),
        sa.Column("aliases", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("chunk_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["course_space_id"], ["course_spaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("course_space_id", "lexicon_id", name="pk_ontology_concepts"),
    )
    op.create_index("ix_ontology_concepts_user_id", "ontology_concepts", ["user_id"])
    op.create_index("ix_ontology_concepts_build_id", "ontology_concepts", ["build_id"])
    op.create_index(
        "ix_ontology_concepts_course_type", "ontology_concepts", ["course_space_id", "concept_type"]
    )
    op.create_index(
        "ix_ontology_concepts_course_name", "ontology_concepts", ["course_space_id", "name"]
    )

    op.create_table(
        "ontology_relations",
        sa.Column("course_space_id", sa.String(), nullable=False),
        sa.Column("source_id", sa.String(length=64), nullable=False),
        sa.Column("target_id", sa.String(length=64), nullable=False),
        sa.Column("relation_type", sa.String(length=32), nullable=False),
        sa.Column("strength", sa.String(length=16), nullable=False, server_default="weak"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("build_id", sa.String(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0"),
        sa.Column("signal", sa.String(length=96), nullable=False, server_default=""),
        sa.Column("evidence_chunk_ids", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["course_space_id"], ["course_spaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint(
            "course_space_id",
            "source_id",
            "target_id",
            "relation_type",
            name="pk_ontology_relations",
        ),
    )
    op.create_index("ix_ontology_relations_user_id", "ontology_relations", ["user_id"])
    op.create_index("ix_ontology_relations_build_id", "ontology_relations", ["build_id"])
    op.create_index(
        "ix_ontology_relations_course_source", "ontology_relations", ["course_space_id", "source_id"]
    )
    op.create_index(
        "ix_ontology_relations_course_target", "ontology_relations", ["course_space_id", "target_id"]
    )
    op.create_index(
        "ix_ontology_relations_course_type", "ontology_relations", ["course_space_id", "relation_type"]
    )
    op.create_index(
        "ix_ontology_relations_course_status", "ontology_relations", ["course_space_id", "status"]
    )

    op.create_table(
        "ontology_chunk_concepts",
        sa.Column("course_space_id", sa.String(), nullable=False),
        sa.Column("chunk_id", sa.String(), nullable=False),
        sa.Column("lexicon_id", sa.String(length=64), nullable=False),
        sa.Column("build_id", sa.String(), nullable=False),
        sa.Column("occurrences", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("weight", sa.Float(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(["course_space_id"], ["course_spaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["chunk_id"], ["document_chunks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint(
            "course_space_id", "chunk_id", "lexicon_id", name="pk_ontology_chunk_concepts"
        ),
    )
    op.create_index("ix_ontology_chunk_concepts_chunk_id", "ontology_chunk_concepts", ["chunk_id"])
    op.create_index(
        "ix_ontology_chunk_concepts_build_id", "ontology_chunk_concepts", ["build_id"]
    )
    op.create_index(
        "ix_ontology_chunk_concepts_course_concept",
        "ontology_chunk_concepts",
        ["course_space_id", "lexicon_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_ontology_chunk_concepts_course_concept", table_name="ontology_chunk_concepts")
    op.drop_index("ix_ontology_chunk_concepts_build_id", table_name="ontology_chunk_concepts")
    op.drop_index("ix_ontology_chunk_concepts_chunk_id", table_name="ontology_chunk_concepts")
    op.drop_table("ontology_chunk_concepts")

    op.drop_index("ix_ontology_relations_course_status", table_name="ontology_relations")
    op.drop_index("ix_ontology_relations_course_type", table_name="ontology_relations")
    op.drop_index("ix_ontology_relations_course_target", table_name="ontology_relations")
    op.drop_index("ix_ontology_relations_course_source", table_name="ontology_relations")
    op.drop_index("ix_ontology_relations_build_id", table_name="ontology_relations")
    op.drop_index("ix_ontology_relations_user_id", table_name="ontology_relations")
    op.drop_table("ontology_relations")

    op.drop_index("ix_ontology_concepts_course_name", table_name="ontology_concepts")
    op.drop_index("ix_ontology_concepts_course_type", table_name="ontology_concepts")
    op.drop_index("ix_ontology_concepts_build_id", table_name="ontology_concepts")
    op.drop_index("ix_ontology_concepts_user_id", table_name="ontology_concepts")
    op.drop_table("ontology_concepts")

    op.execute("DROP INDEX IF EXISTS uq_ontology_builds_open")
    op.drop_index("ix_ontology_builds_status", table_name="ontology_builds")
    op.drop_index("ix_ontology_builds_user_id", table_name="ontology_builds")
    op.drop_index("ix_ontology_builds_course_space_id", table_name="ontology_builds")
    op.drop_table("ontology_builds")

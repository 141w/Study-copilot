"""dual-role: users role/class, course bridge, quiz assignment, 3 dual-role tables

Revision ID: c2d3e4f5a6b7
Revises: b1c2d3e4f5a6
Create Date: 2026-11-27

Wave 1「双端鉴权、课程桥接与问答落库底座」表结构支撑（挂当前唯一 Head b1c2d3e4f5a6）：

* users 扩列 role / student_no / class_name —— 教师端(T1–T5)与学生端(S1–S4)角色分流，
  班级维度聚合的默认注册为 student，教师账号由 CLI 脚本提权。
* course_spaces 扩列 ontology_engine / is_public_course —— 课程绑定桥接：内置
  《计算机网络（第 8 版）》课程标 netqa_v2_ed8 + is_public_course，自动路由到
  netqa 完整双驱动底座；其它自建课程仍走标准轻量图谱。
* quizzes 扩列 created_by / assigned_class / concept_ids —— 教师按班级发布测验与
  按本体知识点聚合错题率。
* 新建 exp_netqa_qa_logs / exp_netqa_tbox_extensions / exp_netqa_action_logs
  —— 问答结构化日志、T-Box 受控扩展、Action 统一审计。

新增列全部带安全默认值/可空，不影响存量数据；新表与既有 exp_netqa_* 三表同构，
JSON 列在 SQLite（单测 create_all）与 PostgreSQL（JSONB 语义等价）均可用。
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c2d3e4f5a6b7"
down_revision: str | None = "b1c2d3e4f5a6"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # ── users 角色分流 ──────────────────────────────────────────────
    op.add_column(
        "users",
        sa.Column("role", sa.String(length=16), nullable=False, server_default="student"),
    )
    op.add_column("users", sa.Column("student_no", sa.String(length=32), nullable=True))
    op.add_column("users", sa.Column("class_name", sa.String(length=64), nullable=True))
    op.create_index("ix_users_role", "users", ["role"])

    # ── course_spaces 课程绑定桥接 ─────────────────────────────────
    op.add_column(
        "course_spaces",
        sa.Column("ontology_engine", sa.String(length=32), nullable=False, server_default="standard"),
    )
    op.add_column(
        "course_spaces",
        sa.Column("is_public_course", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_index("ix_course_spaces_ontology_engine", "course_spaces", ["ontology_engine"])

    # ── quizzes 班级发布 ───────────────────────────────────────────
    op.add_column("quizzes", sa.Column("created_by", sa.String(length=36), nullable=True))
    op.add_column("quizzes", sa.Column("assigned_class", sa.String(length=64), nullable=True))
    op.add_column("quizzes", sa.Column("concept_ids", sa.JSON(), nullable=True))
    op.create_index("ix_quizzes_assigned_class", "quizzes", ["assigned_class"])

    # ── exp_netqa_qa_logs 问答结构化日志 ───────────────────────────
    op.create_table(
        "exp_netqa_qa_logs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("course_space_id", sa.String(length=36), nullable=True),
        sa.Column("class_name", sa.String(length=64), nullable=True),
        sa.Column("query", sa.Text(), nullable=False),
        sa.Column("mode", sa.String(length=16), nullable=False, server_default="full"),
        sa.Column("llm_only", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("corpus_version", sa.String(length=64), nullable=True),
        sa.Column("matched_concept_ids", sa.JSON(), nullable=True),
        sa.Column("scaffold_concept_ids", sa.JSON(), nullable=True),
        sa.Column("has_contrast", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("latency_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_exp_netqa_qa_logs_user", "exp_netqa_qa_logs", ["user_id"])
    op.create_index("ix_exp_netqa_qa_logs_class", "exp_netqa_qa_logs", ["class_name"])
    op.create_index("ix_exp_netqa_qa_logs_created", "exp_netqa_qa_logs", ["created_at"])
    op.create_index(
        "ix_exp_netqa_qa_logs_course_space_id", "exp_netqa_qa_logs", ["course_space_id"]
    )

    # ── exp_netqa_tbox_extensions T-Box 受控扩展 ───────────────────
    op.create_table(
        "exp_netqa_tbox_extensions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False, server_default="class"),
        sa.Column("code_name", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=128), nullable=False),
        sa.Column("parent_class", sa.String(length=64), nullable=True),
        sa.Column("domain_class", sa.String(length=64), nullable=True),
        sa.Column("range_class", sa.String(length=64), nullable=True),
        sa.Column("axioms", sa.JSON(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("proposed_by", sa.String(length=36), nullable=True),
        sa.Column("reviewed_by", sa.String(length=36), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("kind", "code_name", name="uq_exp_netqa_tbox_ext_kind_code"),
    )
    op.create_index("ix_exp_netqa_tbox_ext_status", "exp_netqa_tbox_extensions", ["status"])

    # ── exp_netqa_action_logs Action 统一审计 ─────────────────────
    op.create_table(
        "exp_netqa_action_logs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("actor_id", sa.String(length=36), nullable=True),
        sa.Column("actor_role", sa.String(length=16), nullable=True),
        sa.Column("action_type", sa.String(length=48), nullable=False),
        sa.Column("target_type", sa.String(length=32), nullable=True),
        sa.Column("target_id", sa.String(length=64), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=True),
        sa.Column("validation_passed", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("error_msg", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_exp_netqa_action_logs_actor", "exp_netqa_action_logs", ["actor_id"])
    op.create_index("ix_exp_netqa_action_logs_type", "exp_netqa_action_logs", ["action_type"])
    op.create_index("ix_exp_netqa_action_logs_created", "exp_netqa_action_logs", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_exp_netqa_action_logs_created", table_name="exp_netqa_action_logs")
    op.drop_index("ix_exp_netqa_action_logs_type", table_name="exp_netqa_action_logs")
    op.drop_index("ix_exp_netqa_action_logs_actor", table_name="exp_netqa_action_logs")
    op.drop_table("exp_netqa_action_logs")

    op.drop_index("ix_exp_netqa_tbox_ext_status", table_name="exp_netqa_tbox_extensions")
    op.drop_table("exp_netqa_tbox_extensions")

    op.drop_index("ix_exp_netqa_qa_logs_course_space_id", table_name="exp_netqa_qa_logs")
    op.drop_index("ix_exp_netqa_qa_logs_created", table_name="exp_netqa_qa_logs")
    op.drop_index("ix_exp_netqa_qa_logs_class", table_name="exp_netqa_qa_logs")
    op.drop_index("ix_exp_netqa_qa_logs_user", table_name="exp_netqa_qa_logs")
    op.drop_table("exp_netqa_qa_logs")

    op.drop_index("ix_quizzes_assigned_class", table_name="quizzes")
    op.drop_column("quizzes", "concept_ids")
    op.drop_column("quizzes", "assigned_class")
    op.drop_column("quizzes", "created_by")

    op.drop_index("ix_course_spaces_ontology_engine", table_name="course_spaces")
    op.drop_column("course_spaces", "is_public_course")
    op.drop_column("course_spaces", "ontology_engine")

    op.drop_index("ix_users_role", table_name="users")
    op.drop_column("users", "class_name")
    op.drop_column("users", "student_no")
    op.drop_column("users", "role")

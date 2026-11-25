"""netqa stage1: concept status + relation review fields

Revision ID: b1c2d3e4f5a6
Revises: 0f1e2d3c4b5a
Create Date: 2026-11-25

新任务书 Stage 1「规则初筛—LLM 抽取复判—人工终审」协同流水线的表结构支撑。

* exp_netqa_concepts.status：概念候选状态机（active | pending | rejected）。
  存量 523 条种子概念默认 active，LLM 增量抽取的新概念进 pending 候选池，
  人工终审后转 active 或 rejected。实体链接只认 active。
* exp_netqa_relations：LLM 复判与人工审核溯源字段。
  - llm_verdict：LLM 复判结论（confirm | reject | uncertain）
  - llm_reason：LLM 给出的理由
  - evidence_quote：LLM 引用的原文证据句（由 llm_judge 硬校验为证据切片真实子串）
  - reviewed_by / reviewed_at：人工终审人与时间
  新增列全部可空，不影响既有 582 条关系；不在 ORM 层加 PG 专属部分索引，
  保证 SQLite 内存单测 create_all 兼容（与 0f1e2d3c4b5a 同一约定）。

注意：不再需要 ALTER COLUMN signal TYPE VARCHAR(128)。v2.0 计划曾要求该补丁，
但 0f1e2d3c4b5a:108 已将 signal 扩为 String(96)，与 ORM 定义一致。
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b1c2d3e4f5a6"
down_revision: str | None = "0f1e2d3c4b5a"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "exp_netqa_concepts",
        sa.Column("status", sa.String(length=16), nullable=False, server_default="active"),
    )
    op.create_index(
        "ix_exp_netqa_concepts_status",
        "exp_netqa_concepts",
        ["status"],
    )

    op.add_column(
        "exp_netqa_relations",
        sa.Column("llm_verdict", sa.String(length=16), nullable=True),
    )
    op.add_column(
        "exp_netqa_relations",
        sa.Column("llm_reason", sa.Text(), nullable=True),
    )
    op.add_column(
        "exp_netqa_relations",
        sa.Column("evidence_quote", sa.Text(), nullable=True),
    )
    op.add_column(
        "exp_netqa_relations",
        sa.Column("reviewed_by", sa.String(length=36), nullable=True),
    )
    op.add_column(
        "exp_netqa_relations",
        sa.Column("reviewed_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("exp_netqa_relations", "reviewed_at")
    op.drop_column("exp_netqa_relations", "reviewed_by")
    op.drop_column("exp_netqa_relations", "evidence_quote")
    op.drop_column("exp_netqa_relations", "llm_reason")
    op.drop_column("exp_netqa_relations", "llm_verdict")
    op.drop_index("ix_exp_netqa_concepts_status", table_name="exp_netqa_concepts")
    op.drop_column("exp_netqa_concepts", "status")


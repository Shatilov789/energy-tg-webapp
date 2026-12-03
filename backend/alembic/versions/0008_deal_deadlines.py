"""deadlines: by when an object has to be done (one per object now; stage deadlines later)

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-03 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "deal_deadlines",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("deal_id", sa.Integer(), nullable=False),
        sa.Column("progress_id", sa.Integer(), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("set_by_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["deal_id"], ["deals.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["progress_id"], ["deal_stage_progress.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["set_by_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_deal_deadlines_deal_id", "deal_deadlines", ["deal_id"])
    op.create_index(
        "uq_deal_deadlines_object",
        "deal_deadlines",
        ["deal_id"],
        unique=True,
        postgresql_where=sa.text("progress_id IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_deal_deadlines_object", table_name="deal_deadlines")
    op.drop_index("ix_deal_deadlines_deal_id", table_name="deal_deadlines")
    op.drop_table("deal_deadlines")

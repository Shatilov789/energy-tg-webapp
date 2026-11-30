"""stage messages: @ mentions; drop the unused recipient column

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-30 21:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "deal_stage_mentions",
        sa.Column("message_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["message_id"], ["deal_stage_comments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("message_id", "user_id"),
    )
    op.create_index(op.f("ix_deal_stage_mentions_user_id"), "deal_stage_mentions", ["user_id"], unique=False)
    # Never written since the stage chat (#30): mentions replace it.
    op.drop_index(op.f("ix_deal_stage_comments_recipient_id"), table_name="deal_stage_comments")
    op.drop_constraint("deal_stage_comments_recipient_id_fkey", "deal_stage_comments", type_="foreignkey")
    op.drop_column("deal_stage_comments", "recipient_id")


def downgrade() -> None:
    op.add_column("deal_stage_comments", sa.Column("recipient_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "deal_stage_comments_recipient_id_fkey", "deal_stage_comments", "users", ["recipient_id"], ["id"]
    )
    op.create_index(op.f("ix_deal_stage_comments_recipient_id"), "deal_stage_comments", ["recipient_id"], unique=False)
    op.drop_index(op.f("ix_deal_stage_mentions_user_id"), table_name="deal_stage_mentions")
    op.drop_table("deal_stage_mentions")

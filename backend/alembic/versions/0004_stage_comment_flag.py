"""stage messages: mark comments, shown highlighted in the stage chat

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-30 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "deal_stage_comments",
        sa.Column("is_comment", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    # Before the stage chat (2026-11-30) the only way to write here was the comment sent with "Далі".
    op.execute(
        """
        UPDATE deal_stage_comments SET is_comment = true
        WHERE is_system_event = false AND created_at < '2026-11-30'
        """
    )


def downgrade() -> None:
    op.drop_column("deal_stage_comments", "is_comment")

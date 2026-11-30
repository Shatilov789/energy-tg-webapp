"""notifications: link to the stage message, so the app can highlight it

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-30 20:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("notifications", sa.Column("message_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "notifications_message_id_fkey",
        "notifications",
        "deal_stage_comments",
        ["message_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("notifications_message_id_fkey", "notifications", type_="foreignkey")
    op.drop_column("notifications", "message_id")

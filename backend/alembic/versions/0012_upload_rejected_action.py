"""audit log: an action for a rejected upload

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-23 12:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TYPE auditaction ADD VALUE IF NOT EXISTS 'UPLOAD_REJECTED'")


def downgrade() -> None:
    """PostgreSQL cannot drop an enum value; an unused one does no harm."""

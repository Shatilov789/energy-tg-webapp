"""roles: permissions, processes, executors; current workers get full access

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-27 18:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FULL_ACCESS = "Повний доступ"


def upgrade() -> None:
    op.create_table(
        "roles",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("all_processes", sa.Boolean(), nullable=False),
        sa.Column("all_executors", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    for table, column, length in (
        ("role_permissions", "permission", 20),
        ("role_processes", "process", 50),
        ("role_executors", "executor", 100),
    ):
        op.create_table(
            table,
            sa.Column("role_id", sa.Integer(), nullable=False),
            sa.Column(column, sa.String(length=length), nullable=False),
            sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("role_id", column),
        )
    op.create_table(
        "user_roles",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "role_id"),
    )
    op.create_index(op.f("ix_user_roles_role_id"), "user_roles", ["role_id"], unique=False)
    grant_full_access(op.get_bind())


def grant_full_access(connection: sa.Connection) -> None:
    """Workers could do all of this before roles, so nobody loses access."""
    name = {"name": FULL_ACCESS}
    connection.execute(
        sa.text("INSERT INTO roles (name, all_processes, all_executors) VALUES (:name, TRUE, TRUE)"), name
    )
    for permission in ("view", "comment", "advance", "objects", "deadlines"):
        connection.execute(
            sa.text(
                "INSERT INTO role_permissions (role_id, permission) SELECT id, :permission FROM roles "
                "WHERE name = :name"
            ),
            {**name, "permission": permission},
        )
    connection.execute(
        sa.text(
            "INSERT INTO user_roles (user_id, role_id) SELECT users.id, roles.id FROM users, roles "
            "WHERE users.role = 'WORKER' AND roles.name = :name"
        ),
        name,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_user_roles_role_id"), table_name="user_roles")
    for table in ("user_roles", "role_executors", "role_processes", "role_permissions", "roles"):
        op.drop_table(table)

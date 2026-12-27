"""Roles the administrator creates: what they allow and where. Everything else is forbidden.

A role is a set of permissions, the processes it works in and the stage executors whose
stages it may complete. A person may have several roles.
"""

import enum
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, String, Table, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.db.base import Base


class Permission(str, enum.Enum):
    """One checkbox of a role. Stored as its value; any of them includes VIEW."""

    VIEW = "view"
    COMMENT = "comment"
    ADVANCE = "advance"
    OBJECTS = "objects"
    DEADLINES = "deadlines"


user_roles = Table(
    "user_roles",
    Base.metadata,
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("role_id", ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True, index=True),
)


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    # "All" also covers processes and executors added later; the lists below are then unused.
    all_processes: Mapped[bool] = mapped_column(Boolean, default=False)
    all_executors: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    permissions: Mapped[list["RolePermission"]] = relationship(cascade="all, delete-orphan", lazy="selectin")
    processes: Mapped[list["RoleProcess"]] = relationship(cascade="all, delete-orphan", lazy="selectin")
    executors: Mapped[list["RoleExecutor"]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class RolePermission(Base):
    __tablename__ = "role_permissions"

    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    permission: Mapped[str] = mapped_column(String(20), primary_key=True)


class RoleProcess(Base):
    __tablename__ = "role_processes"

    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    process: Mapped[str] = mapped_column(String(50), primary_key=True)


class RoleExecutor(Base):
    __tablename__ = "role_executors"

    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    executor: Mapped[str] = mapped_column(String(100), primary_key=True)

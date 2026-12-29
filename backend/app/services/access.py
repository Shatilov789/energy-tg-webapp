"""Answers whether a person may do something. The only place that knows the rules."""

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.role import Permission, Role, user_roles
from backend.app.models.user import User, UserRole


async def load_roles(db: AsyncSession, user: User) -> Sequence[Role]:
    """The roles assigned to the user, with everything they contain."""
    query = select(Role).join(user_roles, user_roles.c.role_id == Role.id).where(user_roles.c.user_id == user.id)
    return (await db.execute(query)).scalars().all()


def has_access(user: User, roles: Sequence[Role]) -> bool:
    """Whether the user may do anything at all."""
    return user.role == UserRole.ADMIN or any(role.permissions for role in roles)


def can(
    user: User,
    roles: Sequence[Role],
    permission: Permission,
    process: str,
    executor: str | None = None,
) -> bool:
    """Whether the user may do this in the process. Completing a stage also needs its executor.

    One role has to allow it all: the permission of one role never works in the processes of another.
    """
    if user.role == UserRole.ADMIN:
        return True
    return any(_allows(role, permission, process, executor) for role in roles)


def _allows(role: Role, permission: Permission, process: str, executor: str | None) -> bool:
    granted = {row.permission for row in role.permissions}
    if permission is Permission.VIEW:
        if not granted:
            return False
    elif permission.value not in granted:
        return False
    if not role.all_processes and process not in {row.process for row in role.processes}:
        return False
    if permission is Permission.ADVANCE and not role.all_executors:
        return executor in {row.executor for row in role.executors}
    return True

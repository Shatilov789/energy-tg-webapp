"""Creating, changing and deleting roles. What a role allows is decided in ``access``."""

from sqlalchemy import delete, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.role import Permission, Role, RoleExecutor, RolePermission, RoleProcess, user_roles
from backend.app.models.user import User
from backend.app.processes.executors import EXECUTORS
from backend.app.processes.registry import PROCESSES
from backend.app.schemas.role import RoleData, RoleResponse


class RoleNameTaken(Exception):
    """Another role already has this name."""


class UnknownRole(Exception):
    """A role that does not exist."""


class UnknownRoleOption(Exception):
    """A process or an executor that does not exist."""


async def list_roles(db: AsyncSession) -> list[RoleResponse]:
    roles = (await db.execute(select(Role).order_by(Role.name))).scalars().all()
    query = select(user_roles.c.role_id, func.count()).group_by(user_roles.c.role_id)
    counts = dict((await db.execute(query)).tuples().all())
    return [to_response(role, counts.get(role.id, 0)) for role in roles]


async def count_users(db: AsyncSession, role: Role) -> int:
    query = select(func.count()).select_from(user_roles).where(user_roles.c.role_id == role.id)
    return (await db.execute(query)).scalar_one()


async def role_ids_by_user(db: AsyncSession) -> dict[int, list[int]]:
    query = select(user_roles.c.user_id, user_roles.c.role_id).order_by(user_roles.c.role_id)
    result: dict[int, list[int]] = {}
    for user_id, role_id in (await db.execute(query)).tuples():
        result.setdefault(user_id, []).append(role_id)
    return result


async def set_user_roles(db: AsyncSession, user: User, role_ids: list[int]) -> list[Role]:
    """Give the person exactly these roles."""
    wanted = set(role_ids)
    roles = (await db.execute(select(Role).where(Role.id.in_(wanted)).order_by(Role.id))).scalars().all()
    if len(roles) != len(wanted):
        raise UnknownRole
    await db.execute(delete(user_roles).where(user_roles.c.user_id == user.id))
    if roles:
        await db.execute(insert(user_roles), [{"user_id": user.id, "role_id": role.id} for role in roles])
    return list(roles)


async def create_role(db: AsyncSession, data: RoleData) -> Role:
    await _check(db, data, role_id=None)
    role = Role(permissions=[], processes=[], executors=[])
    _fill(role, data)
    db.add(role)
    await db.flush()
    return role


async def update_role(db: AsyncSession, role: Role, data: RoleData) -> Role:
    await _check(db, data, role_id=role.id)
    _fill(role, data)
    await db.flush()
    return role


async def delete_role(db: AsyncSession, role: Role) -> None:
    """The people who had the role lose what it allowed."""
    # Explicit, because SQLite in the tests does not cascade.
    await db.execute(delete(user_roles).where(user_roles.c.role_id == role.id))
    await db.delete(role)
    await db.flush()


def to_response(role: Role, user_count: int) -> RoleResponse:
    granted = {row.permission for row in role.permissions}
    return RoleResponse(
        id=role.id,
        name=role.name,
        permissions=[p for p in Permission if p.value in granted],
        all_processes=role.all_processes,
        processes=[name for name in PROCESSES if name in {row.process for row in role.processes}],
        all_executors=role.all_executors,
        executors=[name for name in EXECUTORS if name in {row.executor for row in role.executors}],
        user_count=user_count,
    )


async def _check(db: AsyncSession, data: RoleData, role_id: int | None) -> None:
    if set(data.processes) - set(PROCESSES) or set(data.executors) - set(EXECUTORS):
        raise UnknownRoleOption
    query = select(Role.id).where(Role.name == data.name)
    if role_id is not None:
        query = query.where(Role.id != role_id)
    if (await db.execute(query)).first():
        raise RoleNameTaken


def _fill(role: Role, data: RoleData) -> None:
    permissions = set(data.permissions)
    # Any permission includes viewing; store it, so that the role shows what it really allows.
    if permissions:
        permissions.add(Permission.VIEW)
    role.name = data.name
    role.all_processes = data.all_processes
    role.all_executors = data.all_executors
    _sync(role.permissions, "permission", {p.value for p in permissions}, RolePermission)
    _sync(role.processes, "process", set() if data.all_processes else set(data.processes), RoleProcess)
    _sync(role.executors, "executor", set() if data.all_executors else set(data.executors), RoleExecutor)


def _sync(rows: list, field: str, wanted: set[str], model: type) -> None:
    """Add and remove rows in place: replacing the whole list would insert a kept key again."""
    for row in list(rows):
        if getattr(row, field) not in wanted:
            rows.remove(row)
    present = {getattr(row, field) for row in rows}
    rows.extend(model(**{field: value}) for value in sorted(wanted - present))

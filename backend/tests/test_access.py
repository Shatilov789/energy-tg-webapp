"""Roles: everything is forbidden until a role allows it."""

import importlib.util
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.role import Permission, Role, RoleExecutor, RolePermission, RoleProcess
from backend.app.models.user import User
from backend.app.services.access import can, load_roles

MIGRATION = Path(__file__).parents[1] / "alembic" / "versions" / "0013_roles.py"


def _role(*permissions: Permission, processes=("СЕС",), executors=("Майстер",), name="role") -> Role:
    return Role(
        name=name,
        all_processes=False,
        all_executors=False,
        permissions=[RolePermission(permission=p.value) for p in permissions],
        processes=[RoleProcess(process=p) for p in processes],
        executors=[RoleExecutor(executor=e) for e in executors],
    )


def test_without_roles_everything_is_forbidden(worker_user: User):
    assert not any(can(worker_user, [], permission, "СЕС", "Майстер") for permission in Permission)


def test_administrator_needs_no_role(admin_user: User):
    assert all(can(admin_user, [], permission, "СЕС", "Майстер") for permission in Permission)


def test_any_permission_includes_view(worker_user: User):
    roles = [_role(Permission.COMMENT)]
    assert can(worker_user, roles, Permission.VIEW, "СЕС")
    assert not can(worker_user, roles, Permission.OBJECTS, "СЕС")
    assert not can(worker_user, [_role()], Permission.VIEW, "СЕС")


def test_role_works_only_in_its_processes(worker_user: User):
    roles = [_role(Permission.ADVANCE), _role(Permission.VIEW, processes=("Комерція",))]
    assert can(worker_user, roles, Permission.ADVANCE, "СЕС", "Майстер")
    assert can(worker_user, roles, Permission.VIEW, "Комерція")
    assert not can(worker_user, roles, Permission.ADVANCE, "Комерція", "Майстер")


def test_stage_is_completed_only_for_the_roles_executors(worker_user: User):
    roles = [_role(Permission.ADVANCE)]
    assert not can(worker_user, roles, Permission.ADVANCE, "СЕС", "Бухгалтер")
    assert not can(worker_user, roles, Permission.ADVANCE, "СЕС")


async def test_migration_gives_current_workers_full_access(db: AsyncSession, admin_user: User, worker_user: User):
    spec = importlib.util.spec_from_file_location("roles_migration", MIGRATION)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)

    await (await db.connection()).run_sync(migration.grant_full_access)
    await db.commit()

    roles = await load_roles(db, worker_user)
    assert [role.name for role in roles] == ["Повний доступ"]
    assert all(can(worker_user, roles, permission, "Новий процес", "Новий виконавець") for permission in Permission)
    assert await load_roles(db, admin_user) == []

"""Admin endpoints — roles."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.security import require_admin
from backend.app.db.session import get_db
from backend.app.models.audit import AuditAction
from backend.app.models.role import Role
from backend.app.models.user import User
from backend.app.processes.executors import EXECUTORS
from backend.app.processes.registry import PROCESSES
from backend.app.schemas.error import RESPONSES_AUTH, RESPONSES_CRUD, RESPONSES_CRUD_CONFLICT
from backend.app.schemas.role import RoleData, RoleOptions, RoleResponse
from backend.app.services import roles
from backend.app.services.audit import log_action

router = APIRouter(prefix="/admin/roles", tags=["admin"], dependencies=[Depends(require_admin)])

NAME_TAKEN = HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Роль із такою назвою вже є")
UNKNOWN_OPTION = HTTPException(status_code=422, detail="Невідомий процес або виконавець")


async def _role_or_404(db: AsyncSession, role_id: int) -> Role:
    role = await db.get(Role, role_id)
    if not role:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Роль не знайдено")
    return role


@router.get("", response_model=list[RoleResponse], responses=RESPONSES_AUTH)
async def list_roles(db: AsyncSession = Depends(get_db)):
    return await roles.list_roles(db)


@router.get("/options", response_model=RoleOptions, responses=RESPONSES_AUTH)
async def role_options():
    return RoleOptions(processes=list(PROCESSES), executors=list(EXECUTORS))


@router.post("", response_model=RoleResponse, status_code=status.HTTP_201_CREATED, responses=RESPONSES_CRUD_CONFLICT)
async def create_role(data: RoleData, admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    try:
        role = await roles.create_role(db, data)
    except roles.RoleNameTaken:
        raise NAME_TAKEN from None
    except roles.UnknownRoleOption:
        raise UNKNOWN_OPTION from None
    await _log(db, admin, AuditAction.CREATE, role)
    return roles.to_response(role, 0)


@router.put("/{role_id}", response_model=RoleResponse, responses=RESPONSES_CRUD_CONFLICT)
async def update_role(
    role_id: int, data: RoleData, admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db)
):
    role = await _role_or_404(db, role_id)
    try:
        await roles.update_role(db, role, data)
    except roles.RoleNameTaken:
        raise NAME_TAKEN from None
    except roles.UnknownRoleOption:
        raise UNKNOWN_OPTION from None
    await _log(db, admin, AuditAction.UPDATE, role)
    return roles.to_response(role, await roles.count_users(db, role))


@router.delete("/{role_id}", status_code=status.HTTP_204_NO_CONTENT, responses=RESPONSES_CRUD)
async def delete_role(role_id: int, admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    role = await _role_or_404(db, role_id)
    await _log(db, admin, AuditAction.DELETE, role)
    await roles.delete_role(db, role)


async def _log(db: AsyncSession, admin: User, action: AuditAction, role: Role) -> None:
    await log_action(
        db,
        user_id=admin.id,
        action=action,
        entity_type="role",
        entity_id=role.id,
        details={"name": role.name, "permissions": sorted(row.permission for row in role.permissions)},
    )

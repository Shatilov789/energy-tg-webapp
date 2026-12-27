"""Central API router — aggregates all endpoint routers."""

from fastapi import APIRouter

from backend.app.api.endpoints import (
    admin,
    auth,
    deadline_admin,
    deals,
    documents,
    files,
    notifications,
    photos,
    process_admin,
    role_admin,
    stage_messages,
    users,
)

api_router = APIRouter(prefix="/api")

api_router.include_router(auth.router)
api_router.include_router(admin.router)
api_router.include_router(deadline_admin.router)
api_router.include_router(process_admin.router)
api_router.include_router(role_admin.router)
api_router.include_router(notifications.router)
api_router.include_router(users.router)
api_router.include_router(deals.router)
api_router.include_router(stage_messages.router)
api_router.include_router(photos.router)
api_router.include_router(documents.router)
api_router.include_router(files.router)

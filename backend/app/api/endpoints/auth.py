"""Authentication endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.security import get_current_user
from backend.app.db.session import get_db
from backend.app.models.user import User
from backend.app.schemas.error import RESPONSES_AUTH
from backend.app.schemas.user import MeResponse, UserResponse
from backend.app.services.access import has_access, load_roles

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/me", response_model=MeResponse, responses=RESPONSES_AUTH)
async def get_me(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Get current authenticated user info."""
    allowed = has_access(current_user, await load_roles(db, current_user))
    return MeResponse(**UserResponse.model_validate(current_user).model_dump(), has_access=allowed)

"""Stage photo files: HTTP layer over backend.app.services.stage_photos.

Files are served only to a signed-in user, never by a public link. The web app fetches them with
its auth header and shows them from a blob URL, because a plain <img src> sends no headers.
"""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.endpoints.files import link_to, photo_file_name
from backend.app.core.security import get_current_user
from backend.app.db.session import get_db
from backend.app.models.user import User
from backend.app.schemas.error import RESPONSES_CRUD
from backend.app.schemas.stage_message import DownloadLink
from backend.app.services import photo_files, stage_photos
from backend.app.services.download_links import FileKind

router = APIRouter(prefix="/photos", tags=["stage photos"])

_NOT_FOUND = "Фото не знайдено або його видалено"
_FORBIDDEN = "Видалити фото може лише той, хто його надіслав, або адмін"
# A photo never changes; a deleted one stays in the browser cache of whoever already saw it.
_CACHE = {"Cache-Control": "private, max-age=86400"}


@router.get("/{photo_id}", response_class=FileResponse, responses=RESPONSES_CRUD)
async def get_photo(photo_id: int, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """The photo, JPEG."""
    return await _file(db, photo_id, "photos")


@router.get("/{photo_id}/thumb", response_class=FileResponse, responses=RESPONSES_CRUD)
async def get_photo_thumb(
    photo_id: int, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    """The thumbnail, JPEG."""
    return await _file(db, photo_id, "thumbs")


@router.post("/{photo_id}/download-link", response_model=DownloadLink, responses=RESPONSES_CRUD)
async def get_photo_link(
    photo_id: int, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    """A short-lived link to download the photo (Telegram downloads, a plain browser)."""
    try:
        photo = await stage_photos.get_live_photo(db, photo_id)
    except stage_photos.PhotoNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from exc
    return link_to(FileKind.PHOTO, photo.id, current_user, photo_file_name(photo.id))


@router.delete("/{photo_id}", status_code=status.HTTP_204_NO_CONTENT, responses=RESPONSES_CRUD)
async def delete_photo(
    photo_id: int, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    """Delete a photo for everyone: the sender or an admin. The file goes to the archive."""
    try:
        await stage_photos.delete_photo(db, photo_id=photo_id, user=current_user)
    except stage_photos.PhotoNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from exc
    except stage_photos.PhotoDeleteForbidden as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, _FORBIDDEN) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


async def _file(db: AsyncSession, photo_id: int, kind: str) -> FileResponse:
    try:
        photo = await stage_photos.get_live_photo(db, photo_id)
    except stage_photos.PhotoNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from exc
    path = photo_files.file_path(photo.file_key, kind)
    if not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND)
    return FileResponse(path, media_type="image/jpeg", headers=_CACHE)

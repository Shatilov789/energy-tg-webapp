"""Downloads by short-lived link (services/download_links.py): stage photos and documents.

GET /api/files/{token} needs no auth header — the token is the permission. It is what the app hands
to Telegram's downloadFile or to an outside browser, so the file comes as an attachment with its name.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.db.session import get_db
from backend.app.models.user import User
from backend.app.schemas.error import RESPONSES_CRUD
from backend.app.schemas.stage_message import DownloadLink
from backend.app.services import document_files, download_links, photo_files, stage_documents, stage_photos
from backend.app.services.download_links import FileKind

router = APIRouter(prefix="/files", tags=["downloads"])

_LINK_INVALID = "Посилання недійсне або застаріло: спробуйте завантажити ще раз"
_GONE = "Файл видалено або він недоступний"
# Each link is personal and short-lived: no shared caches.
_NO_STORE = {"Cache-Control": "private, no-store"}


def link_to(kind: FileKind, file_id: int, user: User, file_name: str) -> DownloadLink:
    """A download link for `user`; the endpoints that hand out links call this."""
    token = download_links.make_token(kind, file_id, user.id)
    return DownloadLink(url=f"/api/files/{token}", file_name=file_name)


def photo_file_name(photo_id: int) -> str:
    return f"photo_{photo_id}.jpg"


@router.get("/{token}", response_class=FileResponse, responses=RESPONSES_CRUD)
async def download(token: str, db: AsyncSession = Depends(get_db)):
    """The file behind a download link, as an attachment."""
    try:
        target = download_links.read_token(token)
    except download_links.InvalidLink as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, _LINK_INVALID) from exc

    # A link outlives nothing: a user switched off since then gets nothing.
    user = await db.get(User, target.user_id)
    if user is None or not user.is_active or user.is_deleted:
        raise HTTPException(status.HTTP_403_FORBIDDEN, _LINK_INVALID)

    try:
        if target.kind == FileKind.PHOTO:
            photo = await stage_photos.get_live_photo(db, target.file_id)
            path, name, media_type = photo_files.file_path(photo.file_key), photo_file_name(photo.id), "image/jpeg"
        else:
            document = await stage_documents.get_live_document(db, target.file_id)
            path = document_files.file_path(document.file_key, document.extension)
            name, media_type = document.file_name, document_files.media_type(document.extension)
    except (stage_photos.PhotoNotFound, stage_documents.DocumentNotFound) as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _GONE) from exc
    if not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, _GONE)
    # filename= makes it an attachment; non-Latin names go in filename*=UTF-8''… for the browser.
    return FileResponse(path, media_type=media_type, filename=name, headers=_NO_STORE)

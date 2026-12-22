"""Stage documents: HTTP layer over backend.app.services.stage_documents.

A document is never served by a plain link: the app asks for a short-lived download link
(files.py) and hands it to Telegram or the browser.
"""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.endpoints.files import link_to
from backend.app.core.security import get_current_user
from backend.app.db.session import get_db
from backend.app.models.user import User
from backend.app.schemas.error import RESPONSES_CRUD
from backend.app.schemas.stage_message import DownloadLink
from backend.app.services import stage_documents
from backend.app.services.download_links import FileKind

router = APIRouter(prefix="/documents", tags=["stage documents"])

_NOT_FOUND = "Документ не знайдено або його видалено"
_FORBIDDEN = "Видалити документ може лише той, хто його надіслав, або адмін"


@router.post("/{document_id}/download-link", response_model=DownloadLink, responses=RESPONSES_CRUD)
async def get_document_link(
    document_id: int, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    """A short-lived link to download the document under its original name."""
    try:
        document = await stage_documents.get_live_document(db, document_id)
    except stage_documents.DocumentNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from exc
    return link_to(FileKind.DOCUMENT, document.id, current_user, document.file_name)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT, responses=RESPONSES_CRUD)
async def delete_document(
    document_id: int, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    """Delete a document for everyone: the sender or an admin. The file goes to the archive."""
    try:
        await stage_documents.delete_document(db, document_id=document_id, user=current_user)
    except stage_documents.DocumentNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from exc
    except stage_documents.DocumentDeleteForbidden as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, _FORBIDDEN) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)

"""Stage documents in the database: finding a document to download and deleting one.

Works like stage_photos: deleting is soft, the object log gets a line, the file moves to the
archive once the transaction commits; only the sender or an admin may delete.
"""

import asyncio
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.db.session import add_after_commit
from backend.app.models.audit import AuditAction
from backend.app.models.deal import DealStageComment
from backend.app.models.document import StageDocument
from backend.app.models.user import User, UserRole
from backend.app.services import document_files
from backend.app.services.audit import log_action

# audit_logs.entity_type of a deleted document; the object log reads these lines.
DOCUMENT_ENTITY = "stage_document"


class DocumentNotFound(Exception):
    """No such document, or it was deleted."""


class DocumentDeleteForbidden(Exception):
    """Only the sender of a document or an admin may delete it."""


async def get_live_document(db: AsyncSession, document_id: int) -> StageDocument:
    document = await db.get(StageDocument, document_id)
    if document is None or document.is_deleted:
        raise DocumentNotFound(document_id)
    return document


async def delete_document(db: AsyncSession, *, document_id: int, user: User) -> StageDocument:
    """Hide a document from everyone, keep its record and archive its file."""
    result = await db.execute(
        select(StageDocument)
        .where(StageDocument.id == document_id)
        .options(selectinload(StageDocument.message).selectinload(DealStageComment.progress))
    )
    document = result.scalar_one_or_none()
    if document is None or document.is_deleted:
        raise DocumentNotFound(document_id)
    if document.uploaded_by_id != user.id and user.role != UserRole.ADMIN:
        raise DocumentDeleteForbidden(document_id)

    document.deleted_at = datetime.now(UTC)
    document.deleted_by_id = user.id
    visit = document.message.progress
    await log_action(
        db,
        user_id=user.id,
        action=AuditAction.DELETE,
        entity_type=DOCUMENT_ENTITY,
        entity_id=document.id,
        deal_id=visit.deal_id,
        details={
            "progress_id": visit.id,
            "message_id": document.message_id,
            "uploaded_by_id": document.uploaded_by_id,
            "file_name": document.file_name,
        },
    )

    key, extension = document.file_key, document.extension

    async def archive() -> None:
        await asyncio.to_thread(document_files.archive_file, key, extension)

    # After the commit: a rolled-back delete must leave the file where the live document expects it.
    add_after_commit(db, archive)
    return document

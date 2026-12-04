"""Stage photos in the database: finding a photo to show and deleting one.

Deleting is soft: the photo disappears for everyone, the row keeps who deleted it and when,
the object log gets a line, and the files move to the archive once the transaction commits.
Only the person who sent the photo or an admin may delete it.
"""

import asyncio
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.db.session import add_after_commit
from backend.app.models.audit import AuditAction
from backend.app.models.deal import DealStageComment
from backend.app.models.photo import StagePhoto
from backend.app.models.user import User, UserRole
from backend.app.services import photo_files
from backend.app.services.audit import log_action

# audit_logs.entity_type of a deleted photo; the object log reads these lines.
PHOTO_ENTITY = "stage_photo"


class PhotoNotFound(Exception):
    """No such photo, or it was deleted."""


class PhotoDeleteForbidden(Exception):
    """Only the sender of a photo or an admin may delete it."""


async def get_live_photo(db: AsyncSession, photo_id: int) -> StagePhoto:
    photo = await db.get(StagePhoto, photo_id)
    if photo is None or photo.is_deleted:
        raise PhotoNotFound(photo_id)
    return photo


async def delete_photo(db: AsyncSession, *, photo_id: int, user: User) -> StagePhoto:
    """Hide a photo from everyone, keep its record and archive its files."""
    result = await db.execute(
        select(StagePhoto)
        .where(StagePhoto.id == photo_id)
        .options(selectinload(StagePhoto.message).selectinload(DealStageComment.progress))
    )
    photo = result.scalar_one_or_none()
    if photo is None or photo.is_deleted:
        raise PhotoNotFound(photo_id)
    if photo.uploaded_by_id != user.id and user.role != UserRole.ADMIN:
        raise PhotoDeleteForbidden(photo_id)

    photo.deleted_at = datetime.now(UTC)
    photo.deleted_by_id = user.id
    visit = photo.message.progress
    await log_action(
        db,
        user_id=user.id,
        action=AuditAction.DELETE,
        entity_type=PHOTO_ENTITY,
        entity_id=photo.id,
        deal_id=visit.deal_id,
        details={"progress_id": visit.id, "message_id": photo.message_id, "uploaded_by_id": photo.uploaded_by_id},
    )

    key = photo.file_key

    async def archive() -> None:
        await asyncio.to_thread(photo_files.archive_files, key)

    # After the commit: a rolled-back delete must leave the files where the live photo expects them.
    add_after_commit(db, archive)
    return photo

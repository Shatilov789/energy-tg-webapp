"""Rejected uploads, kept so that the admin can find out who sent what and why it was refused."""

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.audit import AuditAction
from backend.app.models.deal import Deal
from backend.app.models.user import User
from backend.app.services.audit import log_action

logger = logging.getLogger(__name__)


async def log_rejected_photo(
    db: AsyncSession, *, user: User, deal_id: int, file_name: str, size_bytes: int, reason: str
) -> None:
    """Write the refusal to the audit log and commit it at once.

    The request ends with an error, which rolls the session back, so waiting would lose the record.
    """
    logger.warning("Photo rejected: user=%s deal=%s file=%r reason=%s", user.id, deal_id, file_name, reason)
    # The deal id comes from the URL and may not exist; the foreign key would refuse it.
    deal = await db.get(Deal, deal_id)
    await log_action(
        db,
        user_id=user.id,
        action=AuditAction.UPLOAD_REJECTED,
        entity_type="photo_upload",
        deal_id=deal.id if deal else None,
        details={"file_name": file_name, "size_bytes": size_bytes, "reason": reason},
    )
    await db.commit()

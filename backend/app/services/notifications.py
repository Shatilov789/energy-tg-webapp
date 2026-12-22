"""Single entry point for notifying a user: an in-app record plus a Telegram push."""

from functools import partial
from urllib.parse import urlencode

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.db.session import add_after_commit
from backend.app.models.notification import Notification, NotificationType
from backend.app.models.user import User
from backend.app.services.bot import send_telegram_notification


async def notify(
    db: AsyncSession,
    *,
    user_id: int,
    notification_type: NotificationType,
    title: str,
    message: str,
    push_text: str,
    deal_id: int | None = None,
    progress_id: int | None = None,
    message_id: int | None = None,
) -> None:
    """Record a notification now and send its push only once the transaction has committed."""
    notification = Notification(
        user_id=user_id,
        type=notification_type,
        title=title,
        message=message,
        deal_id=deal_id,
        progress_id=progress_id,
        message_id=message_id,
    )
    db.add(notification)
    await db.flush()

    recipient = await db.get(User, user_id)
    if recipient:
        path = notification_path(
            deal_id=deal_id, progress_id=progress_id, message_id=message_id, notification_id=notification.id
        )
        add_after_commit(db, partial(send_telegram_notification, recipient.telegram_id, push_text, path=path))


async def resolve_action(db: AsyncSession, *, notification_type: NotificationType, deal_id: int) -> None:
    """The action an ACTION_TYPES notification asked for has been taken: it leaves «Активні» for everyone."""
    await db.execute(
        update(Notification)
        .where(Notification.type == notification_type, Notification.deal_id == deal_id)
        .values(is_read=True)
    )


def notification_path(
    *,
    deal_id: int | None,
    progress_id: int | None,
    message_id: int | None,
    notification_id: int | None = None,
) -> str:
    """The app page a notification opens; the same link the bell builds in NotificationsPage.

    `n` is the notification itself: opening the link marks it as read.
    """
    if deal_id is None:
        return ""
    params = {}
    if progress_id is not None:
        params["stage"] = progress_id
        if message_id is not None:
            params["message"] = message_id
    if notification_id is not None:
        params["n"] = notification_id
    return f"/deals/{deal_id}" + (f"?{urlencode(params)}" if params else "")

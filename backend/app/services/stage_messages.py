"""Messages under one visit to a deal stage (a DealStageProgress row).

Every visit has its own thread: when a deal loops back to a stage, the new visit starts empty.
Any active worker may read and write, on the current stage and on completed ones.
A reply quotes a message of the same thread and notifies that message's author.
An @ mention notifies each mentioned user; one person gets one notification per message
(a reply wins over a mention), and nobody is notified about their own message.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.models.deal import DealStageComment, DealStageProgress
from backend.app.models.notification import NotificationType
from backend.app.models.user import User
from backend.app.services.notifications import notify

# How much of a reply goes into the notification.
NOTIFICATION_PREVIEW_LENGTH = 200

_WITH_AUTHORS = (
    selectinload(DealStageComment.author),
    selectinload(DealStageComment.reply_to).selectinload(DealStageComment.author),
    selectinload(DealStageComment.mentioned_users),
)


class StageVisitNotFound(Exception):
    """The stage visit does not exist or belongs to another deal."""


class ReplyTargetNotFound(Exception):
    """The message being replied to is not in this stage visit's thread."""


class MentionTargetNotFound(Exception):
    """A mentioned user does not exist or is not active."""


async def list_messages(
    db: AsyncSession, *, deal_id: int, progress_id: int, after_id: int | None = None
) -> list[DealStageComment]:
    """Messages of a stage visit, oldest first; `after_id` returns only newer ones (for polling)."""
    await _get_visit(db, deal_id=deal_id, progress_id=progress_id)
    query = (
        select(DealStageComment)
        .where(
            DealStageComment.deal_stage_progress_id == progress_id,
            DealStageComment.is_system_event.is_(False),
        )
        .options(*_WITH_AUTHORS)
        # Messages saved in one second share created_at; ids keep the sending order.
        .order_by(DealStageComment.id)
    )
    if after_id is not None:
        query = query.where(DealStageComment.id > after_id)
    return list((await db.execute(query)).scalars().all())


async def add_message(
    db: AsyncSession,
    *,
    deal_id: int,
    progress_id: int,
    author: User,
    text: str,
    is_comment: bool = False,
    reply_to_id: int | None = None,
    mentioned_user_ids: list[int] | None = None,
) -> DealStageComment:
    """Save a message (or a stage comment) from `author` under a stage visit, with its author loaded."""
    visit = await _get_visit(db, deal_id=deal_id, progress_id=progress_id)
    target = await _get_reply_target(db, progress_id=progress_id, message_id=reply_to_id) if reply_to_id else None
    mentioned = await _get_mentioned_users(db, mentioned_user_ids or [])

    message = DealStageComment(
        deal_stage_progress_id=progress_id,
        author_id=author.id,
        comment_text=text,
        is_comment=is_comment,
        reply_to_id=target.id if target else None,
        mentioned_users=mentioned,
    )
    db.add(message)
    await db.flush()

    notified = {author.id}
    if target is not None and await _notify_reply(db, visit=visit, target=target, reply=message, author=author):
        notified.add(target.author.id)
    for user in mentioned:
        if user.id not in notified:
            await _notify_mention(db, visit=visit, message=message, author=author, recipient=user)
            notified.add(user.id)

    # Reload to pick up the server-side created_at and the relationships the response needs.
    result = await db.execute(
        select(DealStageComment)
        .where(DealStageComment.id == message.id)
        .options(*_WITH_AUTHORS)
        .execution_options(populate_existing=True)
    )
    return result.scalar_one()


async def _get_visit(db: AsyncSession, *, deal_id: int, progress_id: int) -> DealStageProgress:
    result = await db.execute(
        select(DealStageProgress)
        .where(DealStageProgress.id == progress_id, DealStageProgress.deal_id == deal_id)
        .options(selectinload(DealStageProgress.stage), selectinload(DealStageProgress.deal))
    )
    visit = result.scalar_one_or_none()
    if visit is None:
        raise StageVisitNotFound(progress_id)
    return visit


async def _get_reply_target(db: AsyncSession, *, progress_id: int, message_id: int) -> DealStageComment:
    result = await db.execute(
        select(DealStageComment)
        .where(
            DealStageComment.id == message_id,
            DealStageComment.deal_stage_progress_id == progress_id,
            DealStageComment.is_system_event.is_(False),
        )
        .options(selectinload(DealStageComment.author))
    )
    target = result.scalar_one_or_none()
    if target is None:
        raise ReplyTargetNotFound(message_id)
    return target


async def _get_mentioned_users(db: AsyncSession, user_ids: list[int]) -> list[User]:
    """The mentioned users, each once; every one must exist and be active."""
    unique_ids = set(user_ids)
    if not unique_ids:
        return []
    result = await db.execute(
        select(User).where(User.id.in_(unique_ids), User.is_active.is_(True), User.is_deleted.is_(False))
    )
    users = list(result.scalars().all())
    if len(users) != len(unique_ids):
        raise MentionTargetNotFound(sorted(unique_ids - {u.id for u in users}))
    return users


async def _notify_reply(
    db: AsyncSession, *, visit: DealStageProgress, target: DealStageComment, reply: DealStageComment, author: User
) -> bool:
    """Tell the author of the quoted message about the reply; False if nobody was notified."""
    recipient = target.author
    if recipient is None or recipient.id == author.id or not recipient.is_active:
        return False

    what = "ваш коментар" if target.is_comment else "ваше повідомлення"
    await _notify_about_message(
        db,
        visit=visit,
        message=reply,
        recipient=recipient,
        notification_type=NotificationType.STAGE_REPLY,
        title=f"{_full_name(author)} відповідає на {what}",
        push_mark="↩",
    )
    return True


async def _notify_mention(
    db: AsyncSession, *, visit: DealStageProgress, message: DealStageComment, author: User, recipient: User
) -> None:
    await _notify_about_message(
        db,
        visit=visit,
        message=message,
        recipient=recipient,
        notification_type=NotificationType.STAGE_MENTION,
        title=f"{_full_name(author)} згадує вас",
        push_mark="@",
    )


async def _notify_about_message(
    db: AsyncSession,
    *,
    visit: DealStageProgress,
    message: DealStageComment,
    recipient: User,
    notification_type: NotificationType,
    title: str,
    push_mark: str,
) -> None:
    """One notification about a stage message: where it is and how it starts; it links to the message."""
    where = f"Обʼєкт №{visit.deal.id} «{visit.deal.client_name}» · Етап {visit.stage.display_code}: {visit.stage.name}"
    text = message.comment_text
    preview = text[:NOTIFICATION_PREVIEW_LENGTH] + ("…" if len(text) > NOTIFICATION_PREVIEW_LENGTH else "")

    await notify(
        db,
        user_id=recipient.id,
        notification_type=notification_type,
        title=title,
        message=f"{where}\n{preview}",
        push_text=f"{push_mark} {title}\n{where}\n\n{preview}",
        deal_id=visit.deal.id,
        progress_id=visit.id,
        message_id=message.id,
    )


def _full_name(user: User) -> str:
    return " ".join(filter(None, [user.first_name, user.last_name]))

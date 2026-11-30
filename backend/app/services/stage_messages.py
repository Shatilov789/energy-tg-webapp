"""Messages under one visit to a deal stage (a DealStageProgress row).

Every visit has its own thread: when a deal loops back to a stage, the new visit starts empty.
Any active worker may read and write, on the current stage and on completed ones.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.models.deal import DealStageComment, DealStageProgress
from backend.app.models.user import User


class StageVisitNotFound(Exception):
    """The stage visit does not exist or belongs to another deal."""


async def list_messages(
    db: AsyncSession, *, deal_id: int, progress_id: int, after_id: int | None = None
) -> list[DealStageComment]:
    """Messages of a stage visit, oldest first; `after_id` returns only newer ones (for polling)."""
    await _ensure_visit(db, deal_id=deal_id, progress_id=progress_id)
    query = (
        select(DealStageComment)
        .where(
            DealStageComment.deal_stage_progress_id == progress_id,
            DealStageComment.is_system_event.is_(False),
        )
        .options(
            selectinload(DealStageComment.author),
            selectinload(DealStageComment.reply_to).selectinload(DealStageComment.author),
        )
        # Messages saved in one second share created_at; ids keep the sending order.
        .order_by(DealStageComment.id)
    )
    if after_id is not None:
        query = query.where(DealStageComment.id > after_id)
    return list((await db.execute(query)).scalars().all())


async def add_message(
    db: AsyncSession, *, deal_id: int, progress_id: int, author: User, text: str, is_comment: bool = False
) -> DealStageComment:
    """Save a message (or a stage comment) from `author` under a stage visit, with its author loaded."""
    await _ensure_visit(db, deal_id=deal_id, progress_id=progress_id)
    message = DealStageComment(
        deal_stage_progress_id=progress_id, author_id=author.id, comment_text=text, is_comment=is_comment
    )
    db.add(message)
    await db.flush()
    # Reload to pick up the server-side created_at and the relationships the response needs.
    result = await db.execute(
        select(DealStageComment)
        .where(DealStageComment.id == message.id)
        .options(
            selectinload(DealStageComment.author),
            selectinload(DealStageComment.reply_to).selectinload(DealStageComment.author),
        )
        .execution_options(populate_existing=True)
    )
    return result.scalar_one()


async def _ensure_visit(db: AsyncSession, *, deal_id: int, progress_id: int) -> None:
    progress = await db.get(DealStageProgress, progress_id)
    if progress is None or progress.deal_id != deal_id:
        raise StageVisitNotFound(progress_id)

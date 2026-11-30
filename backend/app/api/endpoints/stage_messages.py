"""Messages under a deal stage visit: HTTP layer over backend.app.services.stage_messages."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.security import get_current_user
from backend.app.db.session import get_db
from backend.app.models.deal import DealStageComment
from backend.app.models.user import User
from backend.app.schemas.error import RESPONSES_CRUD
from backend.app.schemas.stage_message import (
    QUOTE_LENGTH,
    MessageAuthor,
    MessageQuote,
    StageMessageCreate,
    StageMessageResponse,
)
from backend.app.services import stage_messages

router = APIRouter(prefix="/deals/{deal_id}/stages/{progress_id}/messages", tags=["stage messages"])

_NOT_FOUND = "Етап обʼєкта не знайдено"
_REPLY_TARGET_NOT_FOUND = "Повідомлення, на яке ви відповідаєте, не знайдено в цьому етапі"
_MENTION_NOT_FOUND = "Згаданого працівника не знайдено або він неактивний"


@router.get("", response_model=list[StageMessageResponse], responses=RESPONSES_CRUD)
async def list_stage_messages(
    deal_id: int,
    progress_id: int,
    after_id: int | None = Query(default=None, description="Only messages newer than this id (polling)"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List the messages of one stage visit, oldest first."""
    try:
        messages = await stage_messages.list_messages(db, deal_id=deal_id, progress_id=progress_id, after_id=after_id)
    except stage_messages.StageVisitNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from exc
    return [_to_response(message) for message in messages]


@router.post("", response_model=StageMessageResponse, status_code=status.HTTP_201_CREATED, responses=RESPONSES_CRUD)
async def create_stage_message(
    deal_id: int,
    progress_id: int,
    data: StageMessageCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Post a message under a stage visit, current or completed.

    A reply notifies the quoted author; an @ mention notifies each mentioned user.
    """
    try:
        message = await stage_messages.add_message(
            db,
            deal_id=deal_id,
            progress_id=progress_id,
            author=current_user,
            text=data.text,
            is_comment=data.is_comment,
            reply_to_id=data.reply_to_id,
            mentioned_user_ids=data.mentioned_user_ids,
        )
    except stage_messages.StageVisitNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from exc
    except stage_messages.ReplyTargetNotFound as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, _REPLY_TARGET_NOT_FOUND) from exc
    except stage_messages.MentionTargetNotFound as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, _MENTION_NOT_FOUND) from exc
    return _to_response(message)


def _to_author(user: User | None) -> MessageAuthor | None:
    if user is None:
        return None
    return MessageAuthor(id=user.id, first_name=user.first_name, last_name=user.last_name)


def _to_response(message: DealStageComment) -> StageMessageResponse:
    quote = None
    if message.reply_to is not None:
        quote = MessageQuote(
            id=message.reply_to.id,
            author=_to_author(message.reply_to.author),
            text=message.reply_to.comment_text[:QUOTE_LENGTH],
            is_comment=message.reply_to.is_comment,
        )
    return StageMessageResponse(
        id=message.id,
        author=_to_author(message.author),
        text=message.comment_text,
        is_comment=message.is_comment,
        created_at=message.created_at,
        reply_to=quote,
        mentions=[_to_author(user) for user in message.mentioned_users],
    )

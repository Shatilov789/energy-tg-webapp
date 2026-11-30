"""Schemas for messages under a deal stage visit."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, StringConstraints

MESSAGE_MAX_LENGTH = 2000
QUOTE_LENGTH = 100

MessageText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MESSAGE_MAX_LENGTH)]


class StageMessageCreate(BaseModel):
    text: MessageText
    # A stage comment: written in its own field, highlighted in the chat.
    is_comment: bool = False
    # The message this one answers; it must be in the same stage visit.
    reply_to_id: int | None = None


class MessageAuthor(BaseModel):
    id: int
    first_name: str
    last_name: str | None


class MessageQuote(BaseModel):
    """The message being replied to, shortened for the quote above a reply."""

    id: int
    author: MessageAuthor | None
    text: str
    is_comment: bool


class StageMessageResponse(BaseModel):
    id: int
    author: MessageAuthor | None
    text: str
    is_comment: bool
    created_at: datetime
    reply_to: MessageQuote | None = None

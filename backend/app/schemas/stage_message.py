"""Schemas for messages under a deal stage visit."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

MESSAGE_MAX_LENGTH = 2000
QUOTE_LENGTH = 100
MAX_MENTIONS = 20

MessageText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MESSAGE_MAX_LENGTH)]


class StageMessageCreate(BaseModel):
    text: MessageText
    # A stage comment: written in its own field, highlighted in the chat.
    is_comment: bool = False
    # The message this one answers; it must be in the same stage visit.
    reply_to_id: int | None = None
    # Users mentioned with @ in the text (ids, not names: names repeat and contain spaces).
    mentioned_user_ids: list[int] = Field(default_factory=list, max_length=MAX_MENTIONS)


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


class MessagePhoto(BaseModel):
    """A photo of a message; the files are at /api/photos/{id} and /api/photos/{id}/thumb."""

    id: int
    width: int
    height: int
    uploaded_by_id: int


class MessageDocument(BaseModel):
    """A document of a message; it is downloaded through a link (POST /api/documents/{id}/download-link)."""

    id: int
    file_name: str
    extension: str
    size_bytes: int
    uploaded_by_id: int


class DownloadLink(BaseModel):
    """A short-lived link to a file, usable without the auth header (Telegram downloads, browsers)."""

    url: str
    file_name: str


class StageMessageResponse(BaseModel):
    id: int
    author: MessageAuthor | None
    # Empty for a message that is files only.
    text: str
    is_comment: bool
    created_at: datetime
    reply_to: MessageQuote | None = None
    mentions: list[MessageAuthor] = []
    photos: list[MessagePhoto] = []
    documents: list[MessageDocument] = []

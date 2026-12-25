"""Messages under a deal stage visit: HTTP layer over backend.app.services.stage_messages."""

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import FormData, UploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.app.core.config import settings
from backend.app.core.security import get_current_user
from backend.app.db.session import get_db
from backend.app.models.deal import DealStageComment
from backend.app.models.user import User
from backend.app.schemas.error import RESPONSES_CRUD
from backend.app.schemas.stage_message import (
    MAX_MENTIONS,
    MESSAGE_MAX_LENGTH,
    QUOTE_LENGTH,
    MessageAuthor,
    MessageDocument,
    MessagePhoto,
    MessageQuote,
    StageMessageCreate,
    StageMessageResponse,
)
from backend.app.services import document_files, photo_files, stage_messages, upload_log

router = APIRouter(prefix="/deals/{deal_id}/stages/{progress_id}/messages", tags=["stage messages"])

_NOT_FOUND = "Етап обʼєкта не знайдено"
_REPLY_TARGET_NOT_FOUND = "Повідомлення, на яке ви відповідаєте, не знайдено в цьому етапі"
_MENTION_NOT_FOUND = "Згаданого працівника не знайдено або він неактивний"
_TEXT_TOO_LONG = f"Текст задовгий: до {MESSAGE_MAX_LENGTH} символів"
_TOO_MANY_MENTIONS = f"Не більше {MAX_MENTIONS} згадок в одному повідомленні"
_NO_FILES = "Додайте хоча б одне фото або документ"
_BAD_FORM = "Перевірте правильність введених даних"
# Room for the multipart headers and the text fields on top of the files themselves.
_FORM_OVERHEAD_BYTES = 1024 * 1024
_DOCUMENT_TYPES = ", ".join(ext.upper() for ext in document_files.DOCUMENT_TYPES)
# One photo is unpacked at a time, across all requests: that is what bounds the memory photos can take.
_photo_queue = asyncio.Semaphore(1)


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
    return await _add_message(
        db,
        deal_id=deal_id,
        progress_id=progress_id,
        author=current_user,
        text=data.text,
        is_comment=data.is_comment,
        reply_to_id=data.reply_to_id,
        mentioned_user_ids=data.mentioned_user_ids,
    )


@router.post(
    "/files", response_model=StageMessageResponse, status_code=status.HTTP_201_CREATED, responses=RESPONSES_CRUD
)
async def create_file_message(
    deal_id: int,
    progress_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Post a chat message with photos and/or documents.

    A multipart form: `photos` (JPG, PNG, HEIC), `documents`, `text`, `reply_to_id`, `mentioned_user_ids`.
    Replies and @ mentions work as for text. Photos are re-encoded; documents are kept as they came.

    The form is read here and not declared as parameters: FastAPI would then read the whole body
    before it checks who is sending it.
    """
    form = await _read_form(request)
    try:
        return await _add_file_message(db, current_user, deal_id, progress_id, form)
    finally:
        await form.close()


class _FileMessageFields(BaseModel):
    text: str = ""
    reply_to_id: int | None = None
    mentioned_user_ids: list[int] = []


def _message_too_large() -> HTTPException:
    return HTTPException(
        status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        f"Разом файли завеликі: до {settings.max_message_mb} МБ в одному повідомленні",
    )


async def _read_form(request: Request):
    if not request.headers.get("content-type", "").startswith("multipart/form-data"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, _BAD_FORM)
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > settings.max_message_mb * 1024 * 1024 + _FORM_OVERHEAD_BYTES:
        raise _message_too_large()
    try:
        # Twice the real limits, so that a few extra items still get the message that names the limit.
        return await request.form(
            max_files=2 * (settings.max_photos_per_message + settings.max_documents_per_message),
            max_fields=2 * MAX_MENTIONS,
        )
    except StarletteHTTPException as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, _BAD_FORM) from exc


async def _add_file_message(
    db: AsyncSession, current_user: User, deal_id: int, progress_id: int, form: FormData
) -> StageMessageResponse:
    try:
        fields = _FileMessageFields(
            text=form.get("text", ""),
            reply_to_id=form.get("reply_to_id") or None,
            mentioned_user_ids=form.getlist("mentioned_user_ids"),
        )
    except ValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, _BAD_FORM) from exc
    photos = [item for item in form.getlist("photos") if isinstance(item, UploadFile)]
    documents = [item for item in form.getlist("documents") if isinstance(item, UploadFile)]
    if sum(upload.size or 0 for upload in photos + documents) > settings.max_message_mb * 1024 * 1024:
        raise _message_too_large()
    text, reply_to_id, mentioned_user_ids = fields.text, fields.reply_to_id, fields.mentioned_user_ids

    caption = text.strip()
    if len(caption) > MESSAGE_MAX_LENGTH:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, _TEXT_TOO_LONG)
    if len(mentioned_user_ids) > MAX_MENTIONS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, _TOO_MANY_MENTIONS)
    if not photos and not documents:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, _NO_FILES)
    if len(photos) > settings.max_photos_per_message:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"Не більше {settings.max_photos_per_message} фото в одному повідомленні",
        )
    if len(documents) > settings.max_documents_per_message:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"Не більше {settings.max_documents_per_message} документів в одному повідомленні",
        )

    prepared_photos = [await _prepare_photo(db, current_user, deal_id, upload) for upload in photos]
    prepared_documents = [await _prepare_document(upload) for upload in documents]
    return await _add_message(
        db,
        deal_id=deal_id,
        progress_id=progress_id,
        author=current_user,
        text=caption,
        reply_to_id=reply_to_id,
        mentioned_user_ids=mentioned_user_ids,
        photos=prepared_photos,
        documents=prepared_documents,
    )


async def _prepare_photo(db: AsyncSession, user: User, deal_id: int, upload: UploadFile) -> photo_files.PreparedPhoto:
    # One byte past the limit is enough to know the file is too big, without reading all of it.
    raw = await upload.read(photo_files.max_photo_bytes() + 1)
    name = document_files.clean_file_name(upload.filename)
    try:
        async with _photo_queue:
            return await run_in_threadpool(photo_files.prepare_photo, raw)
    except photo_files.PhotoTooLarge as exc:
        message = f"Фото «{name}» завелике: до {settings.max_photo_mb} МБ"
        error = exc
    except photo_files.PhotoTooManyPixels as exc:
        message = (
            f"Фото «{name}» завелике: понад {photo_files.MAX_PHOTO_MEGAPIXELS} мегапікселів. "
            "Зменште його і надішліть ще раз"
        )
        error = exc
    except photo_files.InvalidPhoto as exc:
        message = f"Файл «{name}» не схожий на фото: підходять JPG, PNG і HEIC"
        error = exc
    await upload_log.log_rejected_photo(
        db,
        user=user,
        deal_id=deal_id,
        file_name=name,
        # The size of the whole file; `raw` stops at the limit.
        size_bytes=upload.size or len(raw),
        reason=f"{type(error).__name__}: {error}",
    )
    raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, message) from error


async def _prepare_document(upload: UploadFile) -> document_files.PreparedDocument:
    raw = await upload.read(document_files.max_document_bytes() + 1)
    try:
        return await run_in_threadpool(document_files.prepare_document, raw, upload.filename)
    except document_files.DocumentTooLarge as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"Документ «{document_files.clean_file_name(upload.filename)}» завеликий: до {settings.max_document_mb} МБ",
        ) from exc
    except document_files.InvalidDocument as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"Цей тип файлу не підтримується: «{exc.args[0]}». Підходять {_DOCUMENT_TYPES}",
        ) from exc


async def _add_message(db: AsyncSession, **fields) -> StageMessageResponse:
    try:
        message = await stage_messages.add_message(db, **fields)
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
            text=stage_messages.message_preview(message.reply_to)[:QUOTE_LENGTH],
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
        photos=[
            MessagePhoto(id=p.id, width=p.width, height=p.height, uploaded_by_id=p.uploaded_by_id)
            for p in message.live_photos
        ],
        documents=[
            MessageDocument(
                id=d.id,
                file_name=d.file_name,
                extension=d.extension,
                size_bytes=d.size_bytes,
                uploaded_by_id=d.uploaded_by_id,
            )
            for d in message.live_documents
        ],
    )

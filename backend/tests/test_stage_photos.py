"""Photos in the stage chat: sending, serving only to signed-in users, soft deletion."""

import json
from io import BytesIO
from pathlib import Path

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from backend.app.core.config import settings
from backend.app.db.session import run_after_commit
from backend.app.models.audit import AuditAction, AuditLog
from backend.app.models.notification import Notification, NotificationType
from backend.app.models.photo import StagePhoto
from backend.app.models.user import User
from backend.app.services import photo_files
from backend.tests.test_stage_messages import _auth, _create_deal, _post, _url, process  # noqa: F401

pytestmark = pytest.mark.usefixtures("process", "upload_dir")

ORIENTATION = 0x0112
GPS_INFO = 0x8825


def _jpeg(width: int = 320, height: int = 200, exif: Image.Exif | None = None) -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (width, height), "orange").save(buffer, "JPEG", exif=exif or Image.Exif())
    return buffer.getvalue()


def _png_with_alpha() -> bytes:
    buffer = BytesIO()
    Image.new("RGBA", (50, 40), (0, 0, 0, 0)).save(buffer, "PNG")
    return buffer.getvalue()


def _files(*photos: bytes) -> list[tuple[str, tuple[str, bytes, str]]]:
    return [("photos", (f"photo{i}.jpg", data, "image/jpeg")) for i, data in enumerate(photos)]


async def _send_photos(client: AsyncClient, user: User, deal_id: int, progress_id: int, *photos: bytes, **form):
    return await client.post(
        f"{_url(deal_id, progress_id)}/files", files=_files(*photos), data=form, headers=_auth(user)
    )


async def _open_stage(client: AsyncClient, user: User) -> tuple[int, int]:
    deal = await _create_deal(client, user)
    return deal["id"], deal["active_stages"][0]["id"]


async def _messages(client: AsyncClient, user: User, deal_id: int, progress_id: int) -> list[dict]:
    response = await client.get(_url(deal_id, progress_id), headers=_auth(user))
    assert response.status_code == 200, response.text
    return response.json()


async def _commit(db: AsyncSession) -> None:
    """The test client skips get_db's commit, so run it and the after-commit work here."""
    await db.commit()
    await run_after_commit(db)


async def test_send_photos_with_caption_and_fetch_them(client: AsyncClient, worker_user: User, upload_dir: Path):
    deal_id, progress_id = await _open_stage(client, worker_user)

    response = await _send_photos(
        client, worker_user, deal_id, progress_id, _jpeg(3000, 1500), _jpeg(), text="  Лічильник  "
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["text"] == "Лічильник"
    assert len(body["photos"]) == 2
    big = body["photos"][0]
    # The server caps the long side; the thumbnail is smaller still.
    assert (big["width"], big["height"]) == (settings.photo_max_side, settings.photo_max_side // 2)
    assert big["uploaded_by_id"] == worker_user.id

    photo = await client.get(f"/api/photos/{big['id']}", headers=_auth(worker_user))
    assert photo.status_code == 200
    assert photo.headers["content-type"] == "image/jpeg"
    thumb = await client.get(f"/api/photos/{big['id']}/thumb", headers=_auth(worker_user))
    assert max(Image.open(BytesIO(thumb.content)).size) == settings.photo_thumb_side

    assert len(list((upload_dir / "photos").iterdir())) == 2
    assert len(list((upload_dir / "thumbs").iterdir())) == 2
    assert (await _messages(client, worker_user, deal_id, progress_id))[0]["photos"] == body["photos"]


async def test_photo_is_turned_upright_and_loses_exif(client: AsyncClient, worker_user: User):
    exif = Image.Exif()
    exif[ORIENTATION] = 6  # stored sideways: turn 90° clockwise to show
    exif[GPS_INFO] = {1: "N", 2: (50.0, 27.0, 0.0)}
    deal_id, progress_id = await _open_stage(client, worker_user)

    body = (await _send_photos(client, worker_user, deal_id, progress_id, _jpeg(300, 100, exif))).json()
    assert (body["photos"][0]["width"], body["photos"][0]["height"]) == (100, 300)
    served = await client.get(f"/api/photos/{body['photos'][0]['id']}", headers=_auth(worker_user))
    assert dict(Image.open(BytesIO(served.content)).getexif()) == {}


async def test_png_and_heic_are_accepted_as_jpeg(client: AsyncClient, worker_user: User):
    from pillow_heif import from_pillow

    heic = BytesIO()
    from_pillow(Image.new("RGB", (64, 48), "blue")).save(heic, quality=50)
    deal_id, progress_id = await _open_stage(client, worker_user)

    response = await _send_photos(client, worker_user, deal_id, progress_id, _png_with_alpha(), heic.getvalue())
    assert response.status_code == 201, response.text
    for photo in response.json()["photos"]:
        served = await client.get(f"/api/photos/{photo['id']}", headers=_auth(worker_user))
        assert Image.open(BytesIO(served.content)).format == "JPEG"


async def test_rejects_non_photos_and_limits(
    client: AsyncClient, worker_user: User, upload_dir: Path, monkeypatch: pytest.MonkeyPatch
):
    deal_id, progress_id = await _open_stage(client, worker_user)

    not_a_photo = await _send_photos(client, worker_user, deal_id, progress_id, b"%PDF-1.4 not an image")
    assert not_a_photo.status_code == 422
    assert "JPG, PNG і HEIC" in not_a_photo.json()["detail"]

    gif = BytesIO()
    Image.new("RGB", (10, 10)).save(gif, "GIF")
    assert (await _send_photos(client, worker_user, deal_id, progress_id, gif.getvalue())).status_code == 422

    too_many = [_jpeg(20, 20)] * (settings.max_photos_per_message + 1)
    assert (await _send_photos(client, worker_user, deal_id, progress_id, *too_many)).status_code == 422

    long_caption = await _send_photos(client, worker_user, deal_id, progress_id, _jpeg(), text="а" * 2001)
    assert long_caption.status_code == 422

    no_photos = await client.post(
        f"{_url(deal_id, progress_id)}/files", data={"text": "без фото"}, headers=_auth(worker_user)
    )
    assert no_photos.status_code == 422

    monkeypatch.setattr(settings, "max_photo_mb", 0)
    too_big = await _send_photos(client, worker_user, deal_id, progress_id, _jpeg())
    assert too_big.status_code == 422
    assert "завелике" in too_big.json()["detail"]

    assert not (upload_dir / "photos").exists()
    assert await _messages(client, worker_user, deal_id, progress_id) == []


async def test_photos_need_sign_in(client: AsyncClient, worker_user: User):
    deal_id, progress_id = await _open_stage(client, worker_user)
    photo_id = (await _send_photos(client, worker_user, deal_id, progress_id, _jpeg())).json()["photos"][0]["id"]

    assert (await client.get(f"/api/photos/{photo_id}")).status_code == 401
    assert (await client.get(f"/api/photos/{photo_id}/thumb")).status_code == 401
    assert (await client.delete(f"/api/photos/{photo_id}")).status_code == 401
    assert (await client.post(f"{_url(deal_id, progress_id)}/files", files=_files(_jpeg()))).status_code == 401


async def test_only_sender_or_admin_deletes(
    client: AsyncClient, db: AsyncSession, worker_user: User, second_worker: User, admin_user: User
):
    deal_id, progress_id = await _open_stage(client, worker_user)
    photos = (await _send_photos(client, worker_user, deal_id, progress_id, _jpeg(), _jpeg())).json()["photos"]

    forbidden = await client.delete(f"/api/photos/{photos[0]['id']}", headers=_auth(second_worker))
    assert forbidden.status_code == 403
    assert (await client.delete(f"/api/photos/{photos[0]['id']}", headers=_auth(worker_user))).status_code == 204
    assert (await client.delete(f"/api/photos/{photos[1]['id']}", headers=_auth(admin_user))).status_code == 204
    # Already deleted: gone for everyone, the sender included.
    assert (await client.delete(f"/api/photos/{photos[0]['id']}", headers=_auth(worker_user))).status_code == 404

    rows = (await db.execute(select(StagePhoto).order_by(StagePhoto.id))).scalars().all()
    assert [row.deleted_by_id for row in rows] == [worker_user.id, admin_user.id]


async def test_deleted_photo_is_hidden_kept_and_logged(
    client: AsyncClient, db: AsyncSession, worker_user: User, upload_dir: Path
):
    deal_id, progress_id = await _open_stage(client, worker_user)
    photo_only = (await _send_photos(client, worker_user, deal_id, progress_id, _jpeg())).json()
    captioned = (await _send_photos(client, worker_user, deal_id, progress_id, _jpeg(), text="Акт")).json()
    await _commit(db)

    for message in (photo_only, captioned):
        response = await client.delete(f"/api/photos/{message['photos'][0]['id']}", headers=_auth(worker_user))
        assert response.status_code == 204
    await _commit(db)

    # A photo-only message disappears; one with a caption stays, without the photo.
    remaining = await _messages(client, worker_user, deal_id, progress_id)
    assert [(m["id"], m["text"], m["photos"]) for m in remaining] == [(captioned["id"], "Акт", [])]

    photo_id = photo_only["photos"][0]["id"]
    assert (await client.get(f"/api/photos/{photo_id}", headers=_auth(worker_user))).status_code == 404
    # Nothing is erased: the files moved to the archive.
    assert list((upload_dir / "photos").iterdir()) == []
    assert len(list((upload_dir / "archive" / "photos").iterdir())) == 2
    assert len(list((upload_dir / "archive" / "thumbs").iterdir())) == 2

    log = (await client.get(f"/api/deals/{deal_id}/log", headers=_auth(worker_user))).json()
    deleted = [event for event in log if event["kind"] == "photo_deleted"]
    assert len(deleted) == 2
    assert deleted[0]["progress_id"] == progress_id
    assert deleted[0]["stage_name"] == "First"
    assert deleted[0]["user_name"] == "Test Worker"


async def test_reply_to_photo_message_and_its_quote(client: AsyncClient, worker_user: User, second_worker: User):
    deal_id, progress_id = await _open_stage(client, worker_user)
    original = (await _send_photos(client, worker_user, deal_id, progress_id, _jpeg(), _jpeg())).json()

    reply = await _post(client, second_worker, deal_id, progress_id, "Бачу", reply_to_id=original["id"])
    assert reply.json()["reply_to"]["text"] == "Фото (2)"

    for photo in original["photos"]:
        await client.delete(f"/api/photos/{photo['id']}", headers=_auth(worker_user))
    messages = await _messages(client, worker_user, deal_id, progress_id)
    assert [m["reply_to"]["text"] for m in messages] == ["Фото видалено"]

    hidden = await _post(client, second_worker, deal_id, progress_id, "Ще раз", reply_to_id=original["id"])
    assert hidden.status_code == 422


async def test_photo_reply_and_mention_notify(
    client: AsyncClient, db: AsyncSession, worker_user: User, second_worker: User, admin_user: User
):
    deal_id, progress_id = await _open_stage(client, worker_user)
    original = (await _post(client, worker_user, deal_id, progress_id, "Покажіть щит")).json()

    response = await client.post(
        f"{_url(deal_id, progress_id)}/files",
        files=_files(_jpeg()),
        data={"reply_to_id": str(original["id"]), "mentioned_user_ids": [str(admin_user.id)]},
        headers=_auth(second_worker),
    )
    assert response.status_code == 201, response.text
    assert response.json()["mentions"][0]["id"] == admin_user.id

    notifications = (await db.execute(select(Notification).order_by(Notification.id))).scalars().all()
    by_user = {n.user_id: n for n in notifications}
    assert by_user[worker_user.id].type == NotificationType.STAGE_REPLY
    assert by_user[admin_user.id].type == NotificationType.STAGE_MENTION
    assert by_user[worker_user.id].message.endswith("\nФото")


def _png(width: int, height: int) -> bytes:
    """A one-bit picture: tiny as a file and cheap to build, however many pixels it has."""
    buffer = BytesIO()
    Image.new("1", (width, height)).save(buffer, "PNG")
    return buffer.getvalue()


@pytest.mark.parametrize("side", [5001, 14000])  # just over our limit; over Pillow's own
async def test_photo_with_too_many_pixels_is_refused_and_logged(
    client: AsyncClient, worker_user: User, db: AsyncSession, upload_dir: Path, side: int
):
    deal_id, progress_id = await _open_stage(client, worker_user)
    worker_id = worker_user.id  # the rollback below expires the object

    response = await _send_photos(client, worker_user, deal_id, progress_id, _jpeg(), _png(side, side))

    assert response.status_code == 422
    assert "«photo1.jpg»" in response.json()["detail"]
    assert "мегапікселів" in response.json()["detail"]
    # The whole message is refused, the good photo included.
    assert await _messages(client, worker_user, deal_id, progress_id) == []
    assert not (upload_dir / "photos").exists()

    await db.rollback()  # what get_db does after an error: the record must already be committed
    entry = (await db.execute(select(AuditLog).where(AuditLog.action == AuditAction.UPLOAD_REJECTED))).scalar_one()
    assert (entry.user_id, entry.deal_id) == (worker_id, deal_id)
    details = json.loads(entry.details)
    assert details["file_name"] == "photo1.jpg"
    assert details["reason"].startswith("PhotoTooManyPixels")


async def test_rejected_photo_for_a_missing_object_is_logged_without_it(
    client: AsyncClient, worker_user: User, db: AsyncSession
):
    response = await _send_photos(client, worker_user, 999, 999, b"not a photo")

    assert response.status_code == 422
    entry = (await db.execute(select(AuditLog))).scalar_one()
    assert entry.deal_id is None


def test_other_formats_are_not_accepted():
    buffer = BytesIO()
    Image.new("RGB", (10, 10)).save(buffer, "BMP")
    with pytest.raises(photo_files.InvalidPhoto):
        photo_files.prepare_photo(buffer.getvalue())


async def test_files_of_an_unknown_sender_are_not_read(client: AsyncClient, monkeypatch: pytest.MonkeyPatch):
    def refuse(*args, **kwargs):
        raise AssertionError("the body was read before the sender was checked")

    monkeypatch.setattr(Request, "form", refuse)
    monkeypatch.setattr(Request, "stream", refuse)

    response = await client.post(f"{_url(1, 1)}/files", files=_files(_jpeg()))
    assert response.status_code == 401, response.text


async def test_files_over_the_message_limit_are_refused(
    client: AsyncClient, worker_user: User, monkeypatch: pytest.MonkeyPatch
):
    deal_id, progress_id = await _open_stage(client, worker_user)
    monkeypatch.setattr(settings, "max_message_mb", 0)

    response = await _send_photos(client, worker_user, deal_id, progress_id, _jpeg())
    assert response.status_code == 413
    assert "Разом файли завеликі" in response.json()["detail"]


async def test_form_with_too_many_fields_is_refused(client: AsyncClient, worker_user: User):
    deal_id, progress_id = await _open_stage(client, worker_user)

    response = await _send_photos(client, worker_user, deal_id, progress_id, _jpeg(), mentioned_user_ids=["1"] * 500)
    assert response.status_code == 422
    assert response.json()["detail"] == "Перевірте правильність введених даних"

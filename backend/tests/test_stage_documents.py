"""Documents in the stage chat and download links (#46): type checks, soft deletion, downloads."""

import zipfile
from io import BytesIO
from pathlib import Path
from urllib.parse import quote

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import settings
from backend.app.models.document import StageDocument
from backend.app.models.user import User
from backend.app.services import document_files, download_links
from backend.app.services.download_links import FileKind
from backend.tests.test_stage_messages import _auth, _post, _url, process  # noqa: F401
from backend.tests.test_stage_photos import _commit, _jpeg, _messages, _open_stage

pytestmark = pytest.mark.usefixtures("process", "upload_dir")

PDF = b"%PDF-1.4\n1 0 obj << >> endobj\ntrailer << >>\n%%EOF\n"
OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 504


def _zip(entries: dict[str, bytes]) -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def _ooxml(folder: str) -> bytes:
    return _zip({"[Content_Types].xml": b"<Types/>", f"{folder}document.xml": b"<doc/>"})


def _odf(kind: str) -> bytes:
    return _zip({"mimetype": f"application/vnd.oasis.opendocument.{kind}".encode(), "content.xml": b"<x/>"})


async def _send(client: AsyncClient, user: User, deal_id: int, progress_id: int, *documents, photos=(), **form):
    files = [("documents", (name, data, "application/octet-stream")) for name, data in documents]
    files += [("photos", (f"p{i}.jpg", data, "image/jpeg")) for i, data in enumerate(photos)]
    return await client.post(f"{_url(deal_id, progress_id)}/files", files=files, data=form, headers=_auth(user))


async def _link(client: AsyncClient, user: User, kind: str, file_id: int) -> dict:
    response = await client.post(f"/api/{kind}/{file_id}/download-link", headers=_auth(user))
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize(
    "name, data",
    [
        ("акт.pdf", PDF),
        ("old.doc", OLE),
        ("old.xls", OLE),
        ("old.ppt", OLE),
        ("Договір.DOCX", _ooxml("word/")),
        ("table.xlsx", _ooxml("xl/")),
        ("slides.pptx", _ooxml("ppt/")),
        ("text.odt", _odf("text")),
        ("sheet.ods", _odf("spreadsheet")),
        ("show.odp", _odf("presentation")),
        ("note.rtf", b"{\\rtf1\\ansi Hello}"),
        ("utf8.txt", "Привіт, лічильник №5\r\n".encode()),
        ("cp1251.csv", "Назва;Кількість\n".encode("cp1251")),
        ("photos.zip", _zip({"a.jpg": b"anything"})),
    ],
)
def test_accepted_types(name: str, data: bytes):
    prepared = document_files.prepare_document(data, name)
    assert prepared.file_name == name
    assert prepared.extension == name.rsplit(".", 1)[1].lower()
    assert prepared.data == data


@pytest.mark.parametrize(
    "name, data",
    [
        ("virus.pdf", b"MZ\x90\x00\x03\x00\x00\x00"),  # a program renamed to .pdf
        ("photo.docx", _jpeg()),  # a picture renamed
        ("archive.docx", _zip({"a.txt": b"x"})),  # a ZIP that is not a Word file
        ("sheet.ods", _odf("text")),  # an OpenDocument text renamed to a spreadsheet
        ("binary.txt", b"abc\x00\x01def"),
        ("program.exe", b"MZ\x90\x00"),
        ("no-extension", PDF),
        ("empty.pdf", b""),
        ("broken.zip", b"PK\x03\x04 not really"),
    ],
)
def test_rejected_types(name: str, data: bytes):
    with pytest.raises(document_files.InvalidDocument):
        document_files.prepare_document(data, name)


def test_clean_file_name():
    assert document_files.clean_file_name("../../etc/passwd.pdf") == "passwd.pdf"
    assert document_files.clean_file_name("C:\\Users\\Іван\\акт.pdf") == "акт.pdf"
    assert document_files.clean_file_name("ак\u0000т\n.pdf") == "акт.pdf"
    assert document_files.clean_file_name(None) == "document"
    long_name = document_files.clean_file_name("а" * 300 + ".xlsx")
    assert len(long_name) == document_files.NAME_MAX_LENGTH and long_name.endswith(".xlsx")


async def test_send_documents_with_photo_and_caption(client: AsyncClient, worker_user: User, upload_dir: Path):
    deal_id, progress_id = await _open_stage(client, worker_user)

    response = await _send(
        client,
        worker_user,
        deal_id,
        progress_id,
        ("Акт №5.pdf", PDF),
        ("Кошторис.xlsx", _ooxml("xl/")),
        photos=[_jpeg()],
        text="  Документи  ",
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["text"] == "Документи"
    assert len(body["photos"]) == 1
    assert [(d["file_name"], d["extension"]) for d in body["documents"]] == [
        ("Акт №5.pdf", "pdf"),
        ("Кошторис.xlsx", "xlsx"),
    ]
    assert body["documents"][0]["size_bytes"] == len(PDF)
    assert body["documents"][0]["uploaded_by_id"] == worker_user.id
    # Kept as they came, under random names.
    stored = sorted(p.read_bytes() for p in (upload_dir / "documents").iterdir())
    assert PDF in stored
    assert (await _messages(client, worker_user, deal_id, progress_id))[0]["documents"] == body["documents"]


async def test_quote_names_the_files(client: AsyncClient, worker_user: User, second_worker: User):
    deal_id, progress_id = await _open_stage(client, worker_user)
    one = (await _send(client, worker_user, deal_id, progress_id, ("акт.pdf", PDF))).json()
    mixed = (
        await _send(client, worker_user, deal_id, progress_id, ("a.pdf", PDF), ("b.pdf", PDF), photos=[_jpeg()])
    ).json()

    first = await _post(client, second_worker, deal_id, progress_id, "Ок", reply_to_id=one["id"])
    second = await _post(client, second_worker, deal_id, progress_id, "Ок", reply_to_id=mixed["id"])
    assert first.json()["reply_to"]["text"] == "Документ: акт.pdf"
    assert second.json()["reply_to"]["text"] == "Фото · Документи (2)"


async def test_rejects_wrong_files_and_limits(
    client: AsyncClient, worker_user: User, upload_dir: Path, monkeypatch: pytest.MonkeyPatch
):
    deal_id, progress_id = await _open_stage(client, worker_user)

    renamed = await _send(client, worker_user, deal_id, progress_id, ("good.pdf", PDF), ("virus.pdf", b"MZ\x90"))
    assert renamed.status_code == 422
    assert "не підтримується" in renamed.json()["detail"]
    assert "virus.pdf" in renamed.json()["detail"]

    too_many = [("a.pdf", PDF)] * (settings.max_documents_per_message + 1)
    assert (await _send(client, worker_user, deal_id, progress_id, *too_many)).status_code == 422

    nothing = await client.post(f"{_url(deal_id, progress_id)}/files", data={"text": "x"}, headers=_auth(worker_user))
    assert nothing.status_code == 422

    monkeypatch.setattr(settings, "max_document_mb", 0)
    too_big = await _send(client, worker_user, deal_id, progress_id, ("акт.pdf", PDF))
    assert too_big.status_code == 422
    assert "завеликий" in too_big.json()["detail"]

    # A refused message leaves nothing behind: not even the good file sent with a bad one.
    assert not (upload_dir / "documents").exists()
    assert await _messages(client, worker_user, deal_id, progress_id) == []


async def test_download_link_gives_the_file_without_auth(client: AsyncClient, worker_user: User):
    deal_id, progress_id = await _open_stage(client, worker_user)
    body = (await _send(client, worker_user, deal_id, progress_id, ("Акт №5.pdf", PDF), photos=[_jpeg()])).json()

    link = await _link(client, worker_user, "documents", body["documents"][0]["id"])
    assert link["file_name"] == "Акт №5.pdf"
    assert link["url"].startswith("/api/files/")
    response = await client.get(link["url"])  # no auth header: Telegram fetches it like this
    assert response.status_code == 200
    assert response.content == PDF
    assert response.headers["content-type"] == "application/pdf"
    disposition = response.headers["content-disposition"]
    assert disposition.startswith("attachment;")
    assert f"filename*=utf-8''{quote('Акт №5.pdf')}" in disposition
    assert "no-store" in response.headers["cache-control"]

    photo_link = await _link(client, worker_user, "photos", body["photos"][0]["id"])
    photo = await client.get(photo_link["url"])
    assert photo.status_code == 200
    assert photo.headers["content-type"] == "image/jpeg"
    assert photo_link["file_name"] in photo.headers["content-disposition"]


async def test_download_link_refusals(
    client: AsyncClient, db: AsyncSession, worker_user: User, monkeypatch: pytest.MonkeyPatch
):
    deal_id, progress_id = await _open_stage(client, worker_user)
    document_id = (await _send(client, worker_user, deal_id, progress_id, ("a.pdf", PDF))).json()["documents"][0]["id"]

    # Asking for a link needs sign-in.
    assert (await client.post(f"/api/documents/{document_id}/download-link")).status_code == 401
    assert (await client.post("/api/documents/999/download-link", headers=_auth(worker_user))).status_code == 404

    url = (await _link(client, worker_user, "documents", document_id))["url"]
    signature = url.removeprefix("/api/files/").split(".")[1]
    # A forged token: the payload names another file, the signature is the old one.
    forged = download_links.make_token(FileKind.DOCUMENT, document_id + 1, worker_user.id).split(".")[0]
    assert (await client.get(f"/api/files/{forged}.{signature}")).status_code == 403
    assert (await client.get("/api/files/garbage")).status_code == 403

    monkeypatch.setattr(settings, "download_link_seconds", -1)
    expired = (await _link(client, worker_user, "documents", document_id))["url"]
    assert (await client.get(expired)).status_code == 403
    monkeypatch.setattr(settings, "download_link_seconds", 300)

    # A user switched off after getting the link gets nothing.
    worker_user.is_active = False
    await db.commit()
    assert (await client.get(url)).status_code == 403


async def test_link_to_deleted_document_is_gone(client: AsyncClient, db: AsyncSession, worker_user: User):
    deal_id, progress_id = await _open_stage(client, worker_user)
    document_id = (await _send(client, worker_user, deal_id, progress_id, ("a.pdf", PDF))).json()["documents"][0]["id"]
    url = (await _link(client, worker_user, "documents", document_id))["url"]

    assert (await client.delete(f"/api/documents/{document_id}", headers=_auth(worker_user))).status_code == 204
    await _commit(db)
    assert (await client.get(url)).status_code == 404


async def test_only_sender_or_admin_deletes(
    client: AsyncClient, db: AsyncSession, worker_user: User, second_worker: User, admin_user: User
):
    deal_id, progress_id = await _open_stage(client, worker_user)
    documents = (await _send(client, worker_user, deal_id, progress_id, ("a.pdf", PDF), ("b.pdf", PDF))).json()[
        "documents"
    ]

    assert (
        await client.delete(f"/api/documents/{documents[0]['id']}", headers=_auth(second_worker))
    ).status_code == 403
    assert (await client.delete(f"/api/documents/{documents[0]['id']}", headers=_auth(worker_user))).status_code == 204
    assert (await client.delete(f"/api/documents/{documents[1]['id']}", headers=_auth(admin_user))).status_code == 204
    assert (await client.delete(f"/api/documents/{documents[0]['id']}", headers=_auth(worker_user))).status_code == 404
    assert (await client.delete(f"/api/documents/{documents[0]['id']}")).status_code == 401

    rows = (await db.execute(select(StageDocument).order_by(StageDocument.id))).scalars().all()
    assert [row.deleted_by_id for row in rows] == [worker_user.id, admin_user.id]


async def test_deleted_document_is_hidden_archived_and_logged(
    client: AsyncClient, db: AsyncSession, worker_user: User, second_worker: User, upload_dir: Path
):
    deal_id, progress_id = await _open_stage(client, worker_user)
    original = (await _send(client, worker_user, deal_id, progress_id, ("акт.pdf", PDF))).json()
    await _post(client, second_worker, deal_id, progress_id, "Бачу", reply_to_id=original["id"])
    await _commit(db)

    document_id = original["documents"][0]["id"]
    assert (await client.delete(f"/api/documents/{document_id}", headers=_auth(worker_user))).status_code == 204
    await _commit(db)

    # The document-only message disappears; the reply's quote says what happened.
    messages = await _messages(client, worker_user, deal_id, progress_id)
    assert [m["reply_to"]["text"] for m in messages] == ["Документ видалено"]
    assert list((upload_dir / "documents").iterdir()) == []
    assert len(list((upload_dir / "archive" / "documents").iterdir())) == 1

    log = (await client.get(f"/api/deals/{deal_id}/log", headers=_auth(worker_user))).json()
    deleted = [event for event in log if event["kind"] == "document_deleted"]
    assert len(deleted) == 1
    assert deleted[0]["progress_id"] == progress_id
    assert deleted[0]["user_name"] == "Test Worker"

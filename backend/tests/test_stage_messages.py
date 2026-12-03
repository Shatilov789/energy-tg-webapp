"""Messages under a deal stage visit."""

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.deal import DealStageComment
from backend.app.models.notification import Notification, NotificationType
from backend.app.models.user import User
from backend.app.processes.catalog import seed_process
from backend.app.processes.definition import ProcessDefinition
from backend.app.processes.registry import PROCESSES

CHAT = ProcessDefinition(
    name="Chat",
    stages=[
        ("1", "c_first", "First", "Sales", False),
        ("2", "c_second", "Second", "Sales", False),
        ("3", "c_done", "Done", "Sales", False),
    ],
    transitions={
        "c_first": {"next": "c_second"},
        "c_second": {"next": "c_done"},
        "c_done": {"terminal": "completed"},
    },
)

# Any deadline far enough ahead to stay out of reminders.
FAR_FUTURE = "2099-01-01"


@pytest_asyncio.fixture
async def process(db: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(PROCESSES, CHAT.name, CHAT)
    await seed_process(db, CHAT)


def _auth(user: User) -> dict[str, str]:
    return {"X-Dev-Telegram-Id": str(user.telegram_id)}


async def _create_deal(client: AsyncClient, user: User) -> dict:
    response = await client.post(
        "/api/deals/",
        json={
            "process_type": CHAT.name,
            "client_name": "Client",
            "client_phone": "+380000000000",
            "due_date": FAR_FUTURE,
        },
        headers=_auth(user),
    )
    assert response.status_code == 201, response.text
    return response.json()


def _url(deal_id: int, progress_id: int) -> str:
    return f"/api/deals/{deal_id}/stages/{progress_id}/messages"


async def _post(client: AsyncClient, user: User, deal_id: int, progress_id: int, text: str, **extra):
    return await client.post(_url(deal_id, progress_id), json={"text": text, **extra}, headers=_auth(user))


async def _notifications(db: AsyncSession, user: User) -> list[Notification]:
    result = await db.execute(select(Notification).where(Notification.user_id == user.id))
    return list(result.scalars().all())


@pytest.mark.usefixtures("process")
async def test_post_and_list_messages(client: AsyncClient, worker_user: User, second_worker: User):
    deal = await _create_deal(client, worker_user)
    progress_id = deal["active_stages"][0]["id"]

    created = await _post(client, worker_user, deal["id"], progress_id, "  Привіт  ")
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["text"] == "Привіт"
    assert body["author"] == {"id": worker_user.id, "first_name": "Test", "last_name": "Worker"}
    assert body["created_at"]
    assert body["reply_to"] is None
    assert body["is_comment"] is False

    await _post(client, second_worker, deal["id"], progress_id, "Відповідь")

    listed = await client.get(_url(deal["id"], progress_id), headers=_auth(second_worker))
    assert listed.status_code == 200
    assert [(m["text"], m["author"]["id"]) for m in listed.json()] == [
        ("Привіт", worker_user.id),
        ("Відповідь", second_worker.id),
    ]


@pytest.mark.usefixtures("process")
async def test_after_id_returns_only_newer(client: AsyncClient, worker_user: User):
    deal = await _create_deal(client, worker_user)
    progress_id = deal["active_stages"][0]["id"]
    first = (await _post(client, worker_user, deal["id"], progress_id, "один")).json()
    await _post(client, worker_user, deal["id"], progress_id, "два")

    response = await client.get(
        _url(deal["id"], progress_id), params={"after_id": first["id"]}, headers=_auth(worker_user)
    )
    assert [m["text"] for m in response.json()] == ["два"]


@pytest.mark.usefixtures("process")
async def test_threads_are_per_stage_visit(client: AsyncClient, worker_user: User):
    deal = await _create_deal(client, worker_user)
    first_id = deal["active_stages"][0]["id"]
    await _post(client, worker_user, deal["id"], first_id, "на першому")

    advanced = await client.post(f"/api/deals/{deal['id']}/advance", json={}, headers=_auth(worker_user))
    second_id = advanced.json()["active_stages"][0]["id"]

    response = await client.get(_url(deal["id"], second_id), headers=_auth(worker_user))
    assert response.json() == []


@pytest.mark.usefixtures("process")
async def test_can_write_to_completed_stage(client: AsyncClient, worker_user: User):
    deal = await _create_deal(client, worker_user)
    first_id = deal["active_stages"][0]["id"]
    await client.post(f"/api/deals/{deal['id']}/advance", json={}, headers=_auth(worker_user))

    response = await _post(client, worker_user, deal["id"], first_id, "уточнення")
    assert response.status_code == 201


@pytest.mark.usefixtures("process")
async def test_advance_comment_shows_in_thread(client: AsyncClient, worker_user: User):
    deal = await _create_deal(client, worker_user)
    first_id = deal["active_stages"][0]["id"]
    await client.post(f"/api/deals/{deal['id']}/advance", json={"comment": "Готово"}, headers=_auth(worker_user))

    response = await client.get(_url(deal["id"], first_id), headers=_auth(worker_user))
    assert [(m["text"], m["author"]["id"], m["is_comment"]) for m in response.json()] == [
        ("Готово", worker_user.id, True)
    ]


@pytest.mark.usefixtures("process")
async def test_system_events_are_not_in_thread(client: AsyncClient, db: AsyncSession, worker_user: User):
    deal = await _create_deal(client, worker_user)
    progress_id = deal["active_stages"][0]["id"]
    db.add(DealStageComment(deal_stage_progress_id=progress_id, comment_text="event", is_system_event=True))
    await db.flush()

    response = await client.get(_url(deal["id"], progress_id), headers=_auth(worker_user))
    assert response.json() == []


@pytest.mark.usefixtures("process")
async def test_reply_stays_in_time_order_with_a_quote(client: AsyncClient, worker_user: User, second_worker: User):
    """Telegram-style replies: a flat list by time; a reply carries a short quote of the original."""
    deal = await _create_deal(client, worker_user)
    progress_id = deal["active_stages"][0]["id"]
    long_text = "Питання: " + "а" * 150
    question = (await _post(client, worker_user, deal["id"], progress_id, long_text)).json()
    await _post(client, second_worker, deal["id"], progress_id, "Інша тема")
    reply = await _post(
        client, second_worker, deal["id"], progress_id, "Відповідь на питання", reply_to_id=question["id"]
    )
    assert reply.status_code == 201, reply.text

    messages = (await client.get(_url(deal["id"], progress_id), headers=_auth(worker_user))).json()

    assert [m["text"] for m in messages] == [long_text, "Інша тема", "Відповідь на питання"]
    assert messages[0]["reply_to"] is None
    assert messages[1]["reply_to"] is None
    quote = messages[2]["reply_to"]
    assert quote["id"] == question["id"]
    assert quote["author"]["id"] == worker_user.id
    assert quote["text"] == long_text[:100]
    assert quote["is_comment"] is False


@pytest.mark.usefixtures("process")
async def test_comments_stay_in_the_thread_without_advancing(
    client: AsyncClient, db: AsyncSession, worker_user: User, second_worker: User
):
    """Several comments in a row: each one is marked, the stage stays in work, and it can be replied to."""
    deal = await _create_deal(client, worker_user)
    progress_id = deal["active_stages"][0]["id"]
    for text in ("Перший коментар", "Другий коментар"):
        response = await client.post(
            _url(deal["id"], progress_id), json={"text": text, "is_comment": True}, headers=_auth(worker_user)
        )
        assert response.status_code == 201
        assert response.json()["is_comment"] is True
    comment_id = response.json()["id"]
    await _post(client, second_worker, deal["id"], progress_id, "Прийняв", reply_to_id=comment_id)

    messages = (await client.get(_url(deal["id"], progress_id), headers=_auth(worker_user))).json()
    assert [(m["text"], m["is_comment"]) for m in messages] == [
        ("Перший коментар", True),
        ("Другий коментар", True),
        ("Прийняв", False),
    ]
    assert messages[2]["reply_to"]["is_comment"] is True

    current = (await client.get(f"/api/deals/{deal['id']}", headers=_auth(worker_user))).json()
    assert [s["id"] for s in current["active_stages"]] == [progress_id]


@pytest.mark.usefixtures("process")
async def test_stage_of_another_deal_is_404(client: AsyncClient, worker_user: User):
    deal = await _create_deal(client, worker_user)
    other = await _create_deal(client, worker_user)
    foreign_progress = other["active_stages"][0]["id"]

    assert (await client.get(_url(deal["id"], foreign_progress), headers=_auth(worker_user))).status_code == 404
    assert (await _post(client, worker_user, deal["id"], foreign_progress, "текст")).status_code == 404
    assert (await client.get(_url(deal["id"], 999999), headers=_auth(worker_user))).status_code == 404


@pytest.mark.usefixtures("process")
@pytest.mark.parametrize("text", ["", "   ", "x" * 2001])
async def test_invalid_text_is_422(client: AsyncClient, worker_user: User, text: str):
    deal = await _create_deal(client, worker_user)
    progress_id = deal["active_stages"][0]["id"]

    response = await _post(client, worker_user, deal["id"], progress_id, text)
    assert response.status_code == 422


@pytest.mark.usefixtures("process")
async def test_max_length_text_is_accepted(client: AsyncClient, worker_user: User):
    deal = await _create_deal(client, worker_user)
    progress_id = deal["active_stages"][0]["id"]

    response = await _post(client, worker_user, deal["id"], progress_id, "x" * 2000)
    assert response.status_code == 201


@pytest.mark.usefixtures("process")
async def test_inactive_worker_is_403(client: AsyncClient, db: AsyncSession, worker_user: User, second_worker: User):
    deal = await _create_deal(client, worker_user)
    progress_id = deal["active_stages"][0]["id"]
    second_worker.is_active = False
    await db.flush()

    assert (await client.get(_url(deal["id"], progress_id), headers=_auth(second_worker))).status_code == 403
    assert (await _post(client, second_worker, deal["id"], progress_id, "текст")).status_code == 403


@pytest.mark.usefixtures("process")
async def test_reply_notifies_the_quoted_author(
    client: AsyncClient, db: AsyncSession, worker_user: User, second_worker: User
):
    deal = await _create_deal(client, worker_user)
    progress_id = deal["active_stages"][0]["id"]
    question = (await _post(client, worker_user, deal["id"], progress_id, "Хто поїде?")).json()

    reply = (await _post(client, second_worker, deal["id"], progress_id, "Я поїду", reply_to_id=question["id"])).json()

    [notification] = await _notifications(db, worker_user)
    assert notification.type == NotificationType.STAGE_REPLY
    assert notification.deal_id == deal["id"]
    assert notification.progress_id == progress_id
    assert notification.message_id == reply["id"]
    assert notification.title == "Second Worker відповідає на ваше повідомлення"
    assert "Етап 1: First" in notification.message
    assert notification.message.endswith("Я поїду")
    assert await _notifications(db, second_worker) == []


@pytest.mark.usefixtures("process")
async def test_reply_to_a_comment_says_so(
    client: AsyncClient, db: AsyncSession, worker_user: User, second_worker: User
):
    deal = await _create_deal(client, worker_user)
    progress_id = deal["active_stages"][0]["id"]
    comment = (await _post(client, worker_user, deal["id"], progress_id, "Матеріали є", is_comment=True)).json()

    await _post(client, second_worker, deal["id"], progress_id, "Прийняв", reply_to_id=comment["id"])

    [notification] = await _notifications(db, worker_user)
    assert notification.title == "Second Worker відповідає на ваш коментар"


@pytest.mark.usefixtures("process")
async def test_reply_to_yourself_sends_nothing(client: AsyncClient, db: AsyncSession, worker_user: User):
    deal = await _create_deal(client, worker_user)
    progress_id = deal["active_stages"][0]["id"]
    own = (await _post(client, worker_user, deal["id"], progress_id, "Нагадаю собі")).json()

    response = await _post(client, worker_user, deal["id"], progress_id, "Доповнення", reply_to_id=own["id"])

    assert response.status_code == 201
    assert response.json()["reply_to"]["id"] == own["id"]
    assert await _notifications(db, worker_user) == []


@pytest.mark.usefixtures("process")
async def test_reply_to_an_inactive_author_sends_nothing(
    client: AsyncClient, db: AsyncSession, worker_user: User, second_worker: User
):
    deal = await _create_deal(client, worker_user)
    progress_id = deal["active_stages"][0]["id"]
    question = (await _post(client, second_worker, deal["id"], progress_id, "Питання")).json()
    second_worker.is_active = False
    await db.flush()

    await _post(client, worker_user, deal["id"], progress_id, "Відповідь", reply_to_id=question["id"])

    assert await _notifications(db, second_worker) == []


@pytest.mark.usefixtures("process")
async def test_reply_to_a_message_of_another_stage_is_422(client: AsyncClient, db: AsyncSession, worker_user: User):
    deal = await _create_deal(client, worker_user)
    first_id = deal["active_stages"][0]["id"]
    old = (await _post(client, worker_user, deal["id"], first_id, "На першому етапі")).json()
    advanced = await client.post(f"/api/deals/{deal['id']}/advance", json={}, headers=_auth(worker_user))
    second_id = advanced.json()["active_stages"][0]["id"]

    other_stage = await _post(client, worker_user, deal["id"], second_id, "Відповідь", reply_to_id=old["id"])
    missing = await _post(client, worker_user, deal["id"], second_id, "Відповідь", reply_to_id=999999)

    assert other_stage.status_code == 422
    assert missing.status_code == 422
    messages = (await client.get(_url(deal["id"], second_id), headers=_auth(worker_user))).json()
    assert messages == []


@pytest.mark.usefixtures("process")
async def test_mentions_notify_each_mentioned_user(
    client: AsyncClient, db: AsyncSession, worker_user: User, second_worker: User, admin_user: User
):
    deal = await _create_deal(client, worker_user)
    progress_id = deal["active_stages"][0]["id"]

    sent = await _post(
        client,
        worker_user,
        deal["id"],
        progress_id,
        "@Second Worker і @Test Admin, гляньте",
        mentioned_user_ids=[second_worker.id, admin_user.id, second_worker.id],
    )

    assert sent.status_code == 201, sent.text
    assert [m["id"] for m in sent.json()["mentions"]] == sorted([second_worker.id, admin_user.id])
    listed = (await client.get(_url(deal["id"], progress_id), headers=_auth(second_worker))).json()
    assert [m["id"] for m in listed[0]["mentions"]] == sorted([second_worker.id, admin_user.id])
    for user in (second_worker, admin_user):
        [notification] = await _notifications(db, user)
        assert notification.type == NotificationType.STAGE_MENTION
        assert notification.title == "Test Worker згадує вас"
        assert notification.message_id == sent.json()["id"]
    assert await _notifications(db, worker_user) == []


@pytest.mark.usefixtures("process")
async def test_mention_in_a_stage_comment(
    client: AsyncClient, db: AsyncSession, worker_user: User, second_worker: User
):
    deal = await _create_deal(client, worker_user)
    progress_id = deal["active_stages"][0]["id"]

    sent = await _post(
        client,
        worker_user,
        deal["id"],
        progress_id,
        "Матеріали є, @Second Worker забери",
        is_comment=True,
        mentioned_user_ids=[second_worker.id],
    )

    assert sent.json()["is_comment"] is True
    [notification] = await _notifications(db, second_worker)
    assert notification.type == NotificationType.STAGE_MENTION


@pytest.mark.usefixtures("process")
async def test_mentioning_yourself_sends_nothing(client: AsyncClient, db: AsyncSession, worker_user: User):
    deal = await _create_deal(client, worker_user)
    progress_id = deal["active_stages"][0]["id"]

    sent = await _post(
        client, worker_user, deal["id"], progress_id, "@Test Worker", mentioned_user_ids=[worker_user.id]
    )

    assert sent.status_code == 201
    assert await _notifications(db, worker_user) == []


@pytest.mark.usefixtures("process")
async def test_reply_and_mention_of_the_same_person_is_one_notification(
    client: AsyncClient, db: AsyncSession, worker_user: User, second_worker: User
):
    deal = await _create_deal(client, worker_user)
    progress_id = deal["active_stages"][0]["id"]
    question = (await _post(client, second_worker, deal["id"], progress_id, "Хто поїде?")).json()

    await _post(
        client,
        worker_user,
        deal["id"],
        progress_id,
        "@Second Worker я",
        reply_to_id=question["id"],
        mentioned_user_ids=[second_worker.id],
    )

    [notification] = await _notifications(db, second_worker)
    assert notification.type == NotificationType.STAGE_REPLY


@pytest.mark.usefixtures("process")
async def test_mention_of_a_missing_or_inactive_user_is_422(
    client: AsyncClient, db: AsyncSession, worker_user: User, second_worker: User
):
    deal = await _create_deal(client, worker_user)
    progress_id = deal["active_stages"][0]["id"]
    second_worker.is_active = False
    await db.flush()

    inactive = await _post(client, worker_user, deal["id"], progress_id, "@x", mentioned_user_ids=[second_worker.id])
    missing = await _post(client, worker_user, deal["id"], progress_id, "@x", mentioned_user_ids=[999999])

    assert inactive.status_code == 422
    assert missing.status_code == 422
    assert (await client.get(_url(deal["id"], progress_id), headers=_auth(worker_user))).json() == []

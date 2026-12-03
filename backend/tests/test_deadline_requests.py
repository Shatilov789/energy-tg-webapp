"""Requests to move an object's deadline: a worker asks, admins hear about it, one decides."""

from datetime import timedelta

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.notification import Notification, NotificationType
from backend.app.models.user import User, UserRole
from backend.app.processes.catalog import seed_process
from backend.app.processes.definition import ProcessDefinition
from backend.app.processes.registry import PROCESSES
from backend.app.services.deadlines import today

ASK = ProcessDefinition(
    name="Ask",
    stages=[
        ("1", "a_first", "First", "Sales", False),
        ("2", "a_done", "Done", "Sales", False),
    ],
    transitions={"a_first": {"next": "a_done"}, "a_done": {"terminal": "completed"}},
)


@pytest_asyncio.fixture
async def ask_process(db: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(PROCESSES, ASK.name, ASK)
    await seed_process(db, ASK)


def _auth(user: User) -> dict[str, str]:
    return {"X-Dev-Telegram-Id": str(user.telegram_id)}


def _in_days(days: int) -> str:
    return (today() + timedelta(days=days)).isoformat()


async def _create(client: AsyncClient, author: User) -> dict:
    response = await client.post(
        "/api/deals/",
        json={"process_type": "Ask", "client_name": "Client", "client_phone": "1", "due_date": _in_days(30)},
        headers=_auth(author),
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _ask(client: AsyncClient, user: User, deal_id: int, days: int = 45, reason: str = "Чекаємо обладнання"):
    return await client.post(
        f"/api/deals/{deal_id}/deadline-requests",
        json={"due_date": _in_days(days), "reason": reason},
        headers=_auth(user),
    )


async def _notifications(db: AsyncSession, kind: NotificationType) -> list[Notification]:
    return list((await db.execute(select(Notification).where(Notification.type == kind))).scalars().all())


@pytest.mark.asyncio
async def test_worker_asks_and_admins_are_notified(client, db, admin_user, worker_user, ask_process):
    deal = await _create(client, worker_user)

    response = await _ask(client, worker_user, deal["id"])
    assert response.status_code == 201, response.text
    pending = response.json()["pending_deadline_request"]
    assert pending["proposed_due_date"] == _in_days(45)
    assert pending["current_due_date"] == _in_days(30)
    assert pending["reason"] == "Чекаємо обладнання"
    assert pending["requested_by_name"] == "Test Worker"
    # The deadline itself does not move until an admin approves.
    assert response.json()["due_date"] == _in_days(30)

    sent = await _notifications(db, NotificationType.DEADLINE_REQUEST)
    assert [n.user_id for n in sent] == [admin_user.id]
    assert sent[0].title == "Test Worker просить перенести термін"
    assert sent[0].deal_id == deal["id"]

    shown = (await client.get(f"/api/deals/{deal['id']}", headers=_auth(admin_user))).json()
    assert shown["pending_deadline_request"]["id"] == pending["id"]


@pytest.mark.asyncio
async def test_request_validation(client, worker_user, ask_process):
    deal = await _create(client, worker_user)

    assert (await _ask(client, worker_user, deal["id"], reason="   ")).status_code == 422
    assert (await _ask(client, worker_user, deal["id"], days=-1)).status_code == 422
    assert (await _ask(client, worker_user, deal["id"], days=30)).status_code == 422  # the same date

    assert (await _ask(client, worker_user, deal["id"])).status_code == 201
    response = await _ask(client, worker_user, deal["id"], days=50)
    assert response.status_code == 409  # one open request at a time


@pytest.mark.asyncio
async def test_finished_object_takes_no_request(client, worker_user, ask_process):
    deal = await _create(client, worker_user)
    await client.post(f"/api/deals/{deal['id']}/advance", json={}, headers=_auth(worker_user))  # completed

    assert (await _ask(client, worker_user, deal["id"])).status_code == 409


@pytest.mark.asyncio
async def test_only_admin_decides(client, admin_user, worker_user, second_worker, ask_process):
    deal = await _create(client, worker_user)
    request_id = (await _ask(client, worker_user, deal["id"])).json()["pending_deadline_request"]["id"]

    for action in ("approve", "decline"):
        response = await client.post(
            f"/api/admin/deadlines/requests/{request_id}/{action}", headers=_auth(second_worker)
        )
        assert response.status_code == 403
    assert (await client.get("/api/admin/deadlines/requests", headers=_auth(worker_user))).status_code == 403


@pytest.mark.asyncio
async def test_approve_moves_the_deadline_and_tells_the_author(client, db, admin_user, worker_user, ask_process):
    deal = await _create(client, worker_user)
    request_id = (await _ask(client, worker_user, deal["id"])).json()["pending_deadline_request"]["id"]

    listed = (await client.get("/api/admin/deadlines/requests", headers=_auth(admin_user))).json()
    assert [(r["id"], r["client_name"]) for r in listed] == [(request_id, "Client")]

    response = await client.post(f"/api/admin/deadlines/requests/{request_id}/approve", headers=_auth(admin_user))
    assert response.status_code == 200
    assert response.json()["status"] == "approved"

    shown = (await client.get(f"/api/deals/{deal['id']}", headers=_auth(worker_user))).json()
    assert shown["due_date"] == _in_days(45)
    assert shown["pending_deadline_request"] is None
    assert (await client.get("/api/admin/deadlines/requests", headers=_auth(admin_user))).json() == []

    told = await _notifications(db, NotificationType.DEADLINE_REQUEST_DECIDED)
    assert [(n.user_id, n.title) for n in told] == [(worker_user.id, "Запит на термін прийнято")]

    again = await client.post(f"/api/admin/deadlines/requests/{request_id}/decline", headers=_auth(admin_user))
    assert again.status_code == 409


@pytest.mark.asyncio
async def test_decline_keeps_the_deadline(client, db, admin_user, worker_user, ask_process):
    deal = await _create(client, worker_user)
    request_id = (await _ask(client, worker_user, deal["id"])).json()["pending_deadline_request"]["id"]

    response = await client.post(f"/api/admin/deadlines/requests/{request_id}/decline", headers=_auth(admin_user))
    assert response.json()["status"] == "declined"

    shown = (await client.get(f"/api/deals/{deal['id']}", headers=_auth(worker_user))).json()
    assert shown["due_date"] == _in_days(30)
    assert shown["pending_deadline_request"] is None
    told = await _notifications(db, NotificationType.DEADLINE_REQUEST_DECIDED)
    assert told[0].title == "Запит на термін відхилено"
    assert "Причина" not in told[0].message  # declined without a reason: still told

    # Declined: a new request can be made.
    assert (await _ask(client, worker_user, deal["id"], days=40)).status_code == 201


@pytest.mark.asyncio
async def test_decline_reason_reaches_the_author_and_the_log(client, db, admin_user, worker_user, ask_process):
    deal = await _create(client, worker_user)
    request_id = (await _ask(client, worker_user, deal["id"])).json()["pending_deadline_request"]["id"]

    response = await client.post(
        f"/api/admin/deadlines/requests/{request_id}/decline",
        json={"reason": "  Клієнт уже погодив дату  "},
        headers=_auth(admin_user),
    )
    assert response.json()["decision_reason"] == "Клієнт уже погодив дату"

    told = await _notifications(db, NotificationType.DEADLINE_REQUEST_DECIDED)
    assert told[0].user_id == worker_user.id
    assert told[0].message.endswith("Причина: Клієнт уже погодив дату")

    log = (await client.get(f"/api/deals/{deal['id']}/log", headers=_auth(worker_user))).json()
    decided = next(e for e in log if e["kind"] == "deadline_request_decided")
    assert (decided["approved"], decided["reason"]) == (False, "Клієнт уже погодив дату")


@pytest.mark.asyncio
async def test_request_and_decision_go_into_the_log(client, admin_user, worker_user, ask_process):
    deal = await _create(client, worker_user)
    request_id = (await _ask(client, worker_user, deal["id"])).json()["pending_deadline_request"]["id"]
    await client.post(f"/api/admin/deadlines/requests/{request_id}/approve", headers=_auth(admin_user))

    log = (await client.get(f"/api/deals/{deal['id']}/log", headers=_auth(worker_user))).json()
    lines = [
        (e["kind"], e["user_name"], e["deadline_to"], e["reason"], e["approved"])
        for e in log
        if e["kind"].startswith("deadline")
    ]
    assert lines == [
        ("deadline", "Test Worker", _in_days(30), None, None),
        ("deadline_request", "Test Worker", _in_days(45), "Чекаємо обладнання", None),
        ("deadline_request_decided", "Test Admin", _in_days(45), None, True),
        ("deadline", "Test Admin", _in_days(45), None, None),
    ]


@pytest.mark.asyncio
async def test_request_notification_stays_active_until_decided(client, db, admin_user, worker_user, ask_process):
    second_admin = User(telegram_id=444000444, first_name="Second", last_name="Admin", role=UserRole.ADMIN)
    db.add(second_admin)
    await db.flush()

    deal = await _create(client, worker_user)
    request_id = (await _ask(client, worker_user, deal["id"])).json()["pending_deadline_request"]["id"]
    mine = next(n for n in await _notifications(db, NotificationType.DEADLINE_REQUEST) if n.user_id == admin_user.id)

    # Opening it or «read all» does not take it out of «Активні» while the request waits.
    await client.patch(f"/api/notifications/{mine.id}/read", headers=_auth(admin_user))
    await client.patch("/api/notifications/read-all", headers=_auth(admin_user))
    listed = (await client.get("/api/notifications/", headers=_auth(admin_user))).json()
    assert next(n for n in listed if n["id"] == mine.id)["is_read"] is False

    await client.post(f"/api/admin/deadlines/requests/{request_id}/decline", headers=_auth(admin_user))
    for admin in (admin_user, second_admin):
        listed = (await client.get("/api/notifications/", headers=_auth(admin))).json()
        assert all(n["is_read"] for n in listed if n["type"] == "deadline_request")

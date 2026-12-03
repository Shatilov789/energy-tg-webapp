"""Object deadlines: required at creation, moved by an admin, logged, and reminded about."""

from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.db import session as session_module
from backend.app.models.deadline import DealDeadline
from backend.app.models.notification import Notification, NotificationType
from backend.app.models.user import User
from backend.app.processes.catalog import seed_process
from backend.app.processes.definition import ProcessDefinition
from backend.app.processes.registry import PROCESSES
from backend.app.services import notifications, reminder_scheduler, reminders
from backend.app.services.deadlines import today

TERM = ProcessDefinition(
    name="Term",
    stages=[
        ("1", "d_first", "First", "Sales", False),
        ("2", "d_second", "Second", "Sales", True),
        ("3", "d_done", "Done", "Sales", False),
        ("4", "d_lost", "Lost", "Sales", False),
    ],
    transitions={
        "d_first": {"next": "d_second"},
        "d_second": {"yes": "d_done", "no": "d_lost"},
        "d_done": {"terminal": "completed"},
        "d_lost": {"terminal": "closed"},
    },
)


@pytest_asyncio.fixture
async def term_process(db: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(PROCESSES, TERM.name, TERM)
    await seed_process(db, TERM)


def _auth(user: User) -> dict[str, str]:
    return {"X-Dev-Telegram-Id": str(user.telegram_id)}


def _in_days(days: int) -> str:
    return (today() + timedelta(days=days)).isoformat()


async def _create(client: AsyncClient, author: User, *, due_in_days: int = 90) -> dict:
    response = await client.post(
        "/api/deals/",
        json={
            "process_type": "Term",
            "client_name": "Client",
            "client_phone": "+380000000000",
            "due_date": _in_days(due_in_days),
        },
        headers=_auth(author),
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _advance(client: AsyncClient, user: User, deal_id: int, **body) -> None:
    response = await client.post(f"/api/deals/{deal_id}/advance", json=body, headers=_auth(user))
    assert response.status_code == 200, response.text


async def _set_due(db: AsyncSession, deal_id: int, due: date) -> None:
    """Move a deadline straight in the database, as if it had been set long ago (tests only)."""
    deadline = (await db.execute(select(DealDeadline).where(DealDeadline.deal_id == deal_id))).scalar_one()
    deadline.due_date = due
    await db.flush()


async def _reminders(db: AsyncSession) -> list[Notification]:
    types = [NotificationType.DEADLINE_SOON, NotificationType.DEADLINE_OVERDUE]
    result = await db.execute(select(Notification).where(Notification.type.in_(types)))
    return list(result.scalars().all())


# ==================== Setting the deadline ====================


@pytest.mark.asyncio
async def test_deadline_is_required_and_returned(client, worker_user, term_process):
    response = await client.post(
        "/api/deals/",
        json={"process_type": "Term", "client_name": "C", "client_phone": "1"},
        headers=_auth(worker_user),
    )
    assert response.status_code == 422

    deal = await _create(client, worker_user, due_in_days=30)
    assert deal["due_date"] == _in_days(30)
    listed = (await client.get("/api/deals/", headers=_auth(worker_user))).json()
    assert listed[0]["due_date"] == _in_days(30)


@pytest.mark.asyncio
async def test_deadline_cannot_be_in_the_past(client, worker_user, term_process):
    response = await client.post(
        "/api/deals/",
        json={"process_type": "Term", "client_name": "C", "client_phone": "1", "due_date": _in_days(-1)},
        headers=_auth(worker_user),
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_only_admin_moves_the_deadline(client, admin_user, worker_user, term_process):
    deal = await _create(client, worker_user)

    response = await client.patch(
        f"/api/deals/{deal['id']}/deadline", json={"due_date": _in_days(120)}, headers=_auth(worker_user)
    )
    assert response.status_code == 403

    response = await client.patch(
        f"/api/deals/{deal['id']}/deadline", json={"due_date": _in_days(120)}, headers=_auth(admin_user)
    )
    assert response.status_code == 200
    assert response.json()["due_date"] == _in_days(120)


@pytest.mark.asyncio
async def test_deadline_changes_go_into_the_log(client, admin_user, worker_user, term_process):
    deal = await _create(client, worker_user, due_in_days=90)
    await client.patch(f"/api/deals/{deal['id']}/deadline", json={"due_date": _in_days(100)}, headers=_auth(admin_user))

    log = (await client.get(f"/api/deals/{deal['id']}/log", headers=_auth(worker_user))).json()
    deadline_events = [e for e in log if e["kind"] == "deadline"]
    assert [(e["deadline_from"], e["deadline_to"], e["user_name"]) for e in deadline_events] == [
        (None, _in_days(90), "Test Worker"),
        (_in_days(90), _in_days(100), "Test Admin"),
    ]


# ==================== Automatic reminders ====================


@pytest.mark.asyncio
async def test_far_deadline_sends_nothing(client, db, worker_user, term_process):
    await _create(client, worker_user, due_in_days=30)
    assert await reminders.send_auto_reminders(db) == 0


@pytest.mark.asyncio
async def test_soon_reminds_author_and_assignee_once(client, db, worker_user, second_worker, term_process):
    deal = await _create(client, worker_user, due_in_days=5)
    await _advance(client, second_worker, deal["id"])  # second_worker did «First», «Second» is theirs

    assert await reminders.send_auto_reminders(db) == 2
    sent = await _reminders(db)
    assert sorted(n.user_id for n in sent) == sorted([worker_user.id, second_worker.id])
    assert all(n.type == NotificationType.DEADLINE_SOON and n.deal_id == deal["id"] for n in sent)
    assert sent[0].title == "Термін спливає через 5 дн."

    # A week of checks later the deadline is still close: no second warning.
    later = datetime.now(UTC) + timedelta(days=2)
    assert await reminders.send_auto_reminders(db, later) == 0


@pytest.mark.asyncio
async def test_overdue_reminds_once_a_day(client, db, worker_user, term_process):
    deal = await _create(client, worker_user)
    await _set_due(db, deal["id"], today() - timedelta(days=2))

    now = datetime.now(UTC)
    assert await reminders.send_auto_reminders(db, now) == 1
    assert (await _reminders(db))[0].title == "Термін прострочено на 2 дн."
    assert await reminders.send_auto_reminders(db, now + timedelta(hours=12)) == 0
    assert await reminders.send_auto_reminders(db, now + timedelta(hours=24)) == 1


@pytest.mark.asyncio
async def test_moving_the_deadline_starts_reminders_over(client, db, admin_user, worker_user, term_process):
    deal = await _create(client, worker_user, due_in_days=5)
    assert await reminders.send_auto_reminders(db) == 1
    # The earlier warning was sent a while before the admin moves the date.
    for notification in await _reminders(db):
        notification.created_at = datetime.now(UTC) - timedelta(hours=1)
    await db.flush()

    await client.patch(f"/api/deals/{deal['id']}/deadline", json={"due_date": _in_days(6)}, headers=_auth(admin_user))
    assert await reminders.send_auto_reminders(db) == 1


@pytest.mark.asyncio
async def test_finished_object_is_not_reminded(client, db, worker_user, term_process):
    deal = await _create(client, worker_user)
    await _advance(client, worker_user, deal["id"])
    await _advance(client, worker_user, deal["id"], decision=False)  # closed
    await _set_due(db, deal["id"], today() - timedelta(days=3))

    assert await reminders.find_due_objects(db) == []


@pytest.mark.asyncio
async def test_inactive_author_is_not_reminded(client, db, worker_user, second_worker, term_process):
    deal = await _create(client, worker_user, due_in_days=3)
    await _advance(client, second_worker, deal["id"])
    worker_user.is_active = False
    await db.flush()

    assert await reminders.send_auto_reminders(db) == 1
    assert [n.user_id for n in await _reminders(db)] == [second_worker.id]


# ==================== Admin endpoints ====================


@pytest.mark.asyncio
async def test_worker_is_refused(client, worker_user):
    response = await client.get("/api/admin/deadlines", headers=_auth(worker_user))
    assert response.status_code == 403
    response = await client.post("/api/admin/deadlines/1/remind", json={"user_ids": [1]}, headers=_auth(worker_user))
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_due_list_and_manual_reminder(client, db, admin_user, worker_user, second_worker, term_process):
    soon = await _create(client, worker_user, due_in_days=4)
    overdue = await _create(client, worker_user)
    await _set_due(db, overdue["id"], today() - timedelta(days=1))
    await _create(client, worker_user, due_in_days=60)  # far away: not listed

    listed = (await client.get("/api/admin/deadlines", headers=_auth(admin_user))).json()
    assert [(d["deal_id"], d["level"], d["days_left"]) for d in listed] == [
        (overdue["id"], "overdue", -1),
        (soon["id"], "soon", 4),
    ]
    assert listed[0]["stage_name"] == "First"
    assert listed[0]["author_id"] == worker_user.id
    assert listed[0]["assignee_ids"] == [worker_user.id]
    assert listed[0]["default_recipient_ids"] == [worker_user.id]

    response = await client.post(
        f"/api/admin/deadlines/{overdue['id']}/remind",
        json={"user_ids": [second_worker.id, worker_user.id]},
        headers=_auth(admin_user),
    )
    assert response.json() == {"sent": 2}
    sent = await _reminders(db)
    assert all(n.title == "Test Admin нагадує про термін" for n in sent)
    assert all(n.type == NotificationType.DEADLINE_OVERDUE for n in sent)


@pytest.mark.asyncio
async def test_manual_reminder_errors(client, db, admin_user, worker_user, second_worker, term_process):
    far = await _create(client, worker_user, due_in_days=60)
    response = await client.post(
        f"/api/admin/deadlines/{far['id']}/remind", json={"user_ids": [worker_user.id]}, headers=_auth(admin_user)
    )
    assert response.status_code == 404

    soon = await _create(client, worker_user, due_in_days=2)
    second_worker.is_active = False
    await db.flush()
    response = await client.post(
        f"/api/admin/deadlines/{soon['id']}/remind", json={"user_ids": [second_worker.id]}, headers=_auth(admin_user)
    )
    assert response.status_code == 422


# ==================== Background check ====================


@pytest.mark.asyncio
async def test_background_check_commits_and_pushes(client, db, worker_user, term_process, monkeypatch):
    push = AsyncMock()
    monkeypatch.setattr(notifications, "send_telegram_notification", push)
    factory = async_sessionmaker(db.bind, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(session_module, "async_session", factory)

    deal = await _create(client, worker_user, due_in_days=3)
    await db.commit()

    assert await reminder_scheduler.check_deadlines() == 1
    push.assert_awaited_once()
    assert push.await_args.args[0] == worker_user.telegram_id
    assert push.await_args.kwargs["path"].startswith(f"/deals/{deal['id']}?stage=")

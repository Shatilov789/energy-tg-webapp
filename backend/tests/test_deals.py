"""Deal lifecycle through the API, driven by a small purpose-built process."""

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.deal import Stage
from backend.app.models.user import User
from backend.app.processes.catalog import seed_process
from backend.app.processes.definition import ProcessDefinition
from backend.app.processes.registry import PROCESSES

FLOW = ProcessDefinition(
    name="Flow",
    stages=[
        ("1", "t_start", "Start", "Sales", False),
        ("2", "t_gate", "Gate", "Sales", True),
        ("3", "t_split", "Split", "Sales", False),
        ("4", "t_left", "Left", "Sales", False),
        ("5", "t_right", "Right", "Sales", False),
        ("6", "t_done", "Done", "Sales", False),
        ("7", "t_lost", "Lost", "Sales", False),
    ],
    transitions={
        "t_start": {"next": "t_gate"},
        "t_gate": {"yes": "t_split", "no": "t_lost"},
        "t_split": {"parallel": ["t_left", "t_right"]},
        "t_left": {"next": "t_done"},
        "t_right": {"next": "t_done"},
        "t_done": {"terminal": "completed"},
        "t_lost": {"terminal": "closed"},
    },
)

MIXED = ProcessDefinition(
    name="Mixed",
    stages=[
        ("1", "m_split", "Split", "Sales", False),
        ("2", "m_open", "Open", "Sales", False),
        ("3", "m_done", "Done", "Sales", False),
    ],
    transitions={
        "m_split": {"parallel": ["m_done", "m_open"]},
        "m_open": {"next": "m_done"},
        "m_done": {"terminal": "completed"},
    },
)

# Any deadline far enough ahead to stay out of reminders.
FAR_FUTURE = "2099-01-01"


@pytest_asyncio.fixture
async def processes(db: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> None:
    for process in (FLOW, MIXED):
        monkeypatch.setitem(PROCESSES, process.name, process)
        await seed_process(db, process)


def _auth(user: User) -> dict[str, str]:
    return {"X-Dev-Telegram-Id": str(user.telegram_id)}


async def _create(client: AsyncClient, user: User, process_type: str = "Flow") -> dict:
    response = await client.post(
        "/api/deals/",
        json={
            "process_type": process_type,
            "client_name": "Client",
            "client_phone": "+380000000000",
            "due_date": FAR_FUTURE,
        },
        headers=_auth(user),
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _advance(client: AsyncClient, user: User, deal_id: int, **body):
    return await client.post(f"/api/deals/{deal_id}/advance", json=body, headers=_auth(user))


def _active_names(deal: dict) -> list[str]:
    return sorted(stage["stage_name"] for stage in deal["active_stages"])


@pytest.mark.asyncio
async def test_create_deal_starts_at_first_stage(client, worker_user, processes):
    deal = await _create(client, worker_user)
    assert deal["status"] == "active"
    assert _active_names(deal) == ["Start"]
    assert len(deal["history"]) == 1


@pytest.mark.asyncio
async def test_list_shows_progress_by_stage_position(client, worker_user, processes):
    deal = await _create(client, worker_user)
    await _advance(client, worker_user, deal["id"])  # Start -> Gate, stage 2 of 7

    listed = (await client.get("/api/deals/", headers=_auth(worker_user))).json()
    assert listed[0]["progress_percent"] == 29

    await _advance(client, worker_user, deal["id"], decision=False)  # Gate -> Lost: the deal closes
    listed = (await client.get("/api/deals/", headers=_auth(worker_user))).json()
    assert listed[0]["progress_percent"] is None


@pytest.mark.asyncio
async def test_create_deal_unknown_process(client, worker_user):
    response = await client.post(
        "/api/deals/",
        json={"process_type": "Nope", "client_name": "C", "client_phone": "1", "due_date": FAR_FUTURE},
        headers=_auth(worker_user),
    )
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_create_deal_requires_seeded_catalog(client, worker_user, monkeypatch):
    monkeypatch.setitem(PROCESSES, FLOW.name, FLOW)
    response = await client.post(
        "/api/deals/",
        json={"process_type": "Flow", "client_name": "C", "client_phone": "1", "due_date": FAR_FUTURE},
        headers=_auth(worker_user),
    )
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_get_missing_deal(client, worker_user):
    response = await client.get("/api/deals/999", headers=_auth(worker_user))
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_advance_linear_stage(client, worker_user, processes):
    deal = await _create(client, worker_user)
    response = await _advance(client, worker_user, deal["id"])
    assert response.status_code == 200
    body = response.json()
    assert _active_names(body) == ["Gate"]
    assert body["current_stage_is_decision"] is True
    assert body["history"][0]["status"] == "done"


@pytest.mark.asyncio
async def test_decision_stage_requires_decision(client, worker_user, processes):
    deal = await _create(client, worker_user)
    await _advance(client, worker_user, deal["id"])
    response = await _advance(client, worker_user, deal["id"])
    assert response.status_code == 409
    assert "рішення" in response.json()["detail"]


@pytest.mark.asyncio
async def test_no_branch_closes_deal_and_blocks_further_moves(client, worker_user, processes):
    deal = await _create(client, worker_user)
    await _advance(client, worker_user, deal["id"])
    closed = (await _advance(client, worker_user, deal["id"], decision=False)).json()
    assert closed["status"] == "closed"
    assert closed["active_stages"] == []

    response = await _advance(client, worker_user, deal["id"])
    assert response.status_code == 409


async def _to_fan_out(client: AsyncClient, user: User) -> dict:
    deal = await _create(client, user)
    await _advance(client, user, deal["id"])
    await _advance(client, user, deal["id"], decision=True)
    return (await _advance(client, user, deal["id"])).json()


@pytest.mark.asyncio
async def test_parallel_branches_need_progress_id(client, worker_user, processes):
    deal = await _to_fan_out(client, worker_user)
    assert _active_names(deal) == ["Left", "Right"]

    response = await _advance(client, worker_user, deal["id"])
    assert response.status_code == 409
    assert "progress_id" in response.json()["detail"]


@pytest.mark.asyncio
async def test_branches_keep_entry_order(client, worker_user, processes):
    # Both branch rows share created_at; the page relies on a stable order to open the first one.
    deal = await _to_fan_out(client, worker_user)
    active_ids = [stage["id"] for stage in deal["active_stages"]]
    history_ids = [stage["id"] for stage in deal["history"]]
    assert active_ids == sorted(active_ids)
    assert history_ids == sorted(history_ids)
    assert history_ids[-2:] == active_ids


@pytest.mark.asyncio
async def test_unknown_progress_id(client, worker_user, processes):
    deal = await _to_fan_out(client, worker_user)
    response = await _advance(client, worker_user, deal["id"], progress_id=999999)
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_stale_tab_gets_already_completed(client, worker_user, processes):
    deal = await _create(client, worker_user)
    first_id = deal["active_stages"][0]["id"]
    assert (await _advance(client, worker_user, deal["id"], progress_id=first_id)).status_code == 200

    response = await _advance(client, worker_user, deal["id"], progress_id=first_id)
    assert response.status_code == 409
    assert response.json()["detail"] == "Цей етап уже пройдено"


@pytest.mark.asyncio
async def test_stale_branch_tab_gets_already_completed(client, worker_user, processes):
    deal = await _to_fan_out(client, worker_user)
    left, _ = sorted(deal["active_stages"], key=lambda stage: stage["stage_name"])
    await _advance(client, worker_user, deal["id"], progress_id=left["id"])

    response = await _advance(client, worker_user, deal["id"], progress_id=left["id"])
    assert response.status_code == 409
    assert response.json()["detail"] == "Цей етап уже пройдено"


@pytest.mark.asyncio
async def test_and_join_completes_only_after_last_branch(client, worker_user, processes):
    deal = await _to_fan_out(client, worker_user)
    left, right = sorted(deal["active_stages"], key=lambda stage: stage["stage_name"])

    after_first = (await _advance(client, worker_user, deal["id"], progress_id=left["id"])).json()
    assert after_first["status"] == "active"
    assert _active_names(after_first) == ["Right"]

    after_second = (await _advance(client, worker_user, deal["id"], progress_id=right["id"])).json()
    assert after_second["status"] == "completed"
    assert after_second["active_stages"] == []


@pytest.mark.asyncio
async def test_terminal_reached_alongside_new_branch_keeps_deal_active(client, worker_user, processes):
    deal = await _create(client, worker_user, "Mixed")
    body = (await _advance(client, worker_user, deal["id"])).json()
    assert body["status"] == "active"
    assert _active_names(body) == ["Open"]


@pytest.mark.asyncio
async def test_comment_is_saved_on_completed_stage(client, worker_user, processes):
    deal = await _create(client, worker_user)
    body = (await _advance(client, worker_user, deal["id"], comment="Done by phone")).json()
    assert body["history"][0]["comments"][0]["comment_text"] == "Done by phone"


@pytest.mark.asyncio
async def test_deal_endpoints_require_auth(client):
    response = await client.get("/api/deals/")
    assert response.status_code == 401


def _catalog(*stages) -> ProcessDefinition:
    transitions = {stage[1]: {"terminal": "completed"} for stage in stages}
    return ProcessDefinition(name="Sync", stages=list(stages), transitions=transitions)


async def _stored_stages(db: AsyncSession) -> dict[str, Stage]:
    result = await db.execute(
        select(Stage).where(Stage.parent_process == "Sync").execution_options(populate_existing=True)
    )
    return {stage.stage_key: stage for stage in result.scalars()}


@pytest.mark.asyncio
async def test_catalog_sync_updates_changed_stage_and_adds_new_one(db: AsyncSession):
    await seed_process(db, _catalog(("1", "s_a", "Old name", "Sales", False)))
    await seed_process(db, _catalog(("1", "s_a", "New name", "РМ", False), ("2", "s_b", "Added", "РМ", False)))

    stages = await _stored_stages(db)
    assert stages["s_a"].name == "New name"
    assert stages["s_a"].role_owner == "РМ"
    assert stages["s_b"].order_index == 2


@pytest.mark.asyncio
async def test_catalog_sync_is_idempotent_and_keeps_removed_stage(db: AsyncSession):
    full = _catalog(("1", "s_a", "A", "Sales", False), ("2", "s_b", "B", "Sales", False))
    await seed_process(db, full)
    await seed_process(db, full)
    await seed_process(db, _catalog(("1", "s_b", "B", "Sales", False)))

    stages = await _stored_stages(db)
    assert set(stages) == {"s_a", "s_b"}


@pytest.mark.asyncio
async def test_new_deal_ignores_stage_removed_from_definition(client, worker_user, db, monkeypatch):
    await seed_process(db, _catalog(("1", "s_a", "A", "Sales", False), ("2", "s_b", "B", "Sales", False)))
    current = _catalog(("1", "s_b", "B", "Sales", False))
    await seed_process(db, current)
    monkeypatch.setitem(PROCESSES, current.name, current)

    deal = await _create(client, worker_user, "Sync")

    assert _active_names(deal) == ["B"]


@pytest.mark.asyncio
async def test_deal_on_removed_stage_gets_clear_conflict(client, worker_user, db, monkeypatch):
    original = _catalog(("1", "s_a", "A", "Sales", False))
    await seed_process(db, original)
    monkeypatch.setitem(PROCESSES, original.name, original)
    deal = await _create(client, worker_user, "Sync")

    monkeypatch.setitem(PROCESSES, original.name, _catalog(("1", "s_b", "B", "Sales", False)))
    response = await _advance(client, worker_user, deal["id"])

    assert response.status_code == 409


async def _log(client: AsyncClient, user: User, deal_id: int) -> list[dict]:
    response = await client.get(f"/api/deals/{deal_id}/log", headers=_auth(user))
    assert response.status_code == 200, response.text
    return response.json()


def _lines(log: list[dict]) -> list[tuple]:
    return [(e["kind"], e["stage_name"], e["user_name"], e["decision_label"]) for e in log]


@pytest.mark.asyncio
async def test_log_shows_stages_who_and_decision_in_order(client, worker_user, admin_user, processes):
    deal = await _create(client, worker_user)
    await _advance(client, worker_user, deal["id"])  # Start done by the worker
    await _advance(client, admin_user, deal["id"], decision=True)  # Gate: yes, by the admin

    assert _lines(await _log(client, worker_user, deal["id"])) == [
        ("created", None, "Test Worker", None),
        ("deadline", None, "Test Worker", None),
        ("stage_done", "Start", "Test Worker", None),
        ("stage_done", "Gate", "Test Admin", "Так"),
    ]


@pytest.mark.asyncio
async def test_log_ends_with_closing_not_the_terminal_stage(client, worker_user, processes):
    deal = await _create(client, worker_user)
    await _advance(client, worker_user, deal["id"])
    await _advance(client, worker_user, deal["id"], decision=False)  # Gate -> Lost

    log = await _log(client, worker_user, deal["id"])
    assert _lines(log)[-2:] == [
        ("stage_done", "Gate", "Test Worker", "Ні"),
        ("closed", "Lost", None, None),
    ]
    assert all(e["stage_name"] != "Lost" for e in log if e["kind"] == "stage_done")


@pytest.mark.asyncio
async def test_log_of_completed_deal_ends_once(client, worker_user, processes):
    deal = await _to_fan_out(client, worker_user)
    for stage in deal["active_stages"]:
        await _advance(client, worker_user, deal["id"], progress_id=stage["id"])

    kinds = [e["kind"] for e in await _log(client, worker_user, deal["id"])]
    assert kinds[-1] == "completed"
    assert kinds.count("completed") == 1


@pytest.mark.asyncio
async def test_log_of_missing_deal(client, worker_user):
    response = await client.get("/api/deals/999/log", headers=_auth(worker_user))
    assert response.status_code == 404


async def _set_criticality(client: AsyncClient, user: User, deal_id: int, level: str):
    return await client.patch(f"/api/deals/{deal_id}/criticality", json={"criticality": level}, headers=_auth(user))


@pytest.mark.asyncio
async def test_new_deal_is_normal_unless_chosen(client, worker_user, processes):
    assert (await _create(client, worker_user))["criticality"] == "normal"

    response = await client.post(
        "/api/deals/",
        json={
            "process_type": "Flow",
            "client_name": "Urgent",
            "client_phone": "1",
            "due_date": FAR_FUTURE,
            "criticality": "critical",
        },
        headers=_auth(worker_user),
    )
    assert response.status_code == 201
    assert response.json()["criticality"] == "critical"


@pytest.mark.asyncio
async def test_any_worker_changes_criticality_and_it_is_logged(client, worker_user, admin_user, processes):
    deal = await _create(client, admin_user)

    response = await _set_criticality(client, worker_user, deal["id"], "critical")
    assert response.status_code == 200, response.text
    assert response.json()["criticality"] == "critical"

    await _set_criticality(client, worker_user, deal["id"], "critical")  # the same level again: no new line
    lines = [
        (e["kind"], e["criticality_from"], e["criticality_to"], e["user_name"])
        for e in await _log(client, admin_user, deal["id"])
        if e["kind"] == "criticality"
    ]
    assert lines == [("criticality", "normal", "critical", "Test Worker")]


@pytest.mark.asyncio
async def test_level_chosen_at_creation_is_logged_after_creation(client, worker_user, processes):
    response = await client.post(
        "/api/deals/",
        json={
            "process_type": "Flow",
            "client_name": "Urgent",
            "client_phone": "1",
            "due_date": FAR_FUTURE,
            "criticality": "high",
        },
        headers=_auth(worker_user),
    )
    log = await _log(client, worker_user, response.json()["id"])
    assert [(e["kind"], e["criticality_to"]) for e in log] == [
        ("created", None),
        ("criticality", "high"),
        ("deadline", None),
    ]


@pytest.mark.asyncio
async def test_unknown_criticality_is_rejected(client, worker_user, processes):
    deal = await _create(client, worker_user)
    response = await _set_criticality(client, worker_user, deal["id"], "urgent")
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_criticality_of_closed_deal_cannot_change(client, worker_user, processes):
    deal = await _create(client, worker_user)
    await _advance(client, worker_user, deal["id"])
    await _advance(client, worker_user, deal["id"], decision=False)  # Gate -> Lost: closed

    response = await _set_criticality(client, worker_user, deal["id"], "high")
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_list_puts_critical_first_then_high(client, worker_user, processes):
    normal = await _create(client, worker_user)
    critical = await _create(client, worker_user)
    high = await _create(client, worker_user)
    await _set_criticality(client, worker_user, critical["id"], "critical")
    await _set_criticality(client, worker_user, high["id"], "high")

    response = await client.get("/api/deals/", headers=_auth(worker_user))
    assert [d["id"] for d in response.json()] == [critical["id"], high["id"], normal["id"]]

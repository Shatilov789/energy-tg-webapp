"""Process map for the admin (GET /api/admin/processes/{name})."""

import pytest
from httpx import AsyncClient

from backend.app.models.user import User
from backend.app.processes.registry import PROCESSES


def _headers(user: User) -> dict[str, str]:
    return {"X-Dev-Telegram-Id": str(user.telegram_id)}


@pytest.mark.asyncio
@pytest.mark.parametrize("name", list(PROCESSES))
async def test_graph_matches_the_engine(client: AsyncClient, admin_user: User, name: str):
    """Every arrow is a move the engine makes, and none is missing."""
    response = await client.get(f"/api/admin/processes/{name}", headers=_headers(admin_user))
    assert response.status_code == 200
    graph = response.json()
    process = PROCESSES[name]

    assert [stage["key"] for stage in graph["stages"]] == [stage[1] for stage in process.stages]
    arrows: dict[str, list[tuple[str, str]]] = {stage["key"]: [] for stage in graph["stages"]}
    for transition in graph["transitions"]:
        arrows[transition["source"]].append((transition["kind"], transition["target"]))

    for stage in graph["stages"]:
        key = stage["key"]
        assert stage["ends"] == process.terminal_status(key)
        if "yes" in process.transitions[key]:
            assert arrows[key] == [
                ("yes", process.resolve_next(key, True)[0]),
                ("no", process.resolve_next(key, False)[0]),
            ]
        else:
            assert [target for _, target in arrows[key]] == process.resolve_next(key, None)


@pytest.mark.asyncio
async def test_decision_with_its_own_labels(client: AsyncClient, admin_user: User):
    response = await client.get("/api/admin/processes/СЕС", headers=_headers(admin_user))
    labels = {t["kind"]: t["label"] for t in response.json()["transitions"] if t["source"] == "schedule_inspection"}
    assert labels == {"yes": "Онлайн", "no": "Виїзд на обʼєкт"}


@pytest.mark.asyncio
async def test_unknown_process(client: AsyncClient, admin_user: User):
    response = await client.get("/api/admin/processes/nope", headers=_headers(admin_user))
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_worker_is_refused(client: AsyncClient, worker_user: User):
    response = await client.get("/api/admin/processes/СЕС", headers=_headers(worker_user))
    assert response.status_code == 403

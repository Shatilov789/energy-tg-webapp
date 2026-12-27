"""The administrator creates, changes and deletes roles."""

from httpx import AsyncClient

from backend.app.models.user import User

ADMIN = {"X-Dev-Telegram-Id": "111111111"}
WORKER = {"X-Dev-Telegram-Id": "222222222"}

MOUNTER = {"name": "Монтажник СЕС", "permissions": ["advance"], "processes": ["СЕС"], "executors": ["Майстер"]}


async def test_only_the_administrator_manages_roles(client: AsyncClient, worker_user: User):
    assert (await client.get("/api/admin/roles", headers=WORKER)).status_code == 403
    assert (await client.post("/api/admin/roles", json=MOUNTER, headers=WORKER)).status_code == 403


async def test_create_change_and_delete(client: AsyncClient, admin_user: User):
    created = await client.post("/api/admin/roles", json=MOUNTER, headers=ADMIN)
    assert created.status_code == 201
    role = created.json()
    assert role["permissions"] == ["view", "advance"]
    assert role["user_count"] == 0

    changed = {**MOUNTER, "permissions": ["advance", "comment"], "processes": ["СЕС", "Комерція"], "executors": []}
    response = await client.put(f"/api/admin/roles/{role['id']}", json=changed, headers=ADMIN)
    assert response.status_code == 200
    listed = (await client.get("/api/admin/roles", headers=ADMIN)).json()
    assert listed == [response.json()]
    assert listed[0]["permissions"] == ["view", "comment", "advance"]
    assert sorted(listed[0]["processes"]) == ["Комерція", "СЕС"]
    assert listed[0]["executors"] == []

    assert (await client.delete(f"/api/admin/roles/{role['id']}", headers=ADMIN)).status_code == 204
    assert (await client.get("/api/admin/roles", headers=ADMIN)).json() == []


async def test_all_processes_replaces_the_list(client: AsyncClient, admin_user: User):
    data = {**MOUNTER, "all_processes": True, "all_executors": True}
    role = (await client.post("/api/admin/roles", json=data, headers=ADMIN)).json()
    assert role["all_processes"] and role["processes"] == [] and role["executors"] == []


async def test_name_is_required_and_unique(client: AsyncClient, admin_user: User):
    assert (await client.post("/api/admin/roles", json={"name": "  "}, headers=ADMIN)).status_code == 422
    await client.post("/api/admin/roles", json=MOUNTER, headers=ADMIN)
    assert (await client.post("/api/admin/roles", json=MOUNTER, headers=ADMIN)).status_code == 409


async def test_unknown_process_or_executor_is_refused(client: AsyncClient, admin_user: User):
    for wrong in ({"processes": ["Немає"]}, {"executors": ["Немає"]}):
        response = await client.post("/api/admin/roles", json={**MOUNTER, **wrong}, headers=ADMIN)
        assert response.status_code == 422


async def test_options(client: AsyncClient, admin_user: User):
    options = (await client.get("/api/admin/roles/options", headers=ADMIN)).json()
    assert "СЕС" in options["processes"] and "Майстер" in options["executors"]

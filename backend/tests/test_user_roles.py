"""The administrator gives roles to people; a person without roles has no access."""

from httpx import AsyncClient

from backend.app.models.user import User

ADMIN = {"X-Dev-Telegram-Id": "111111111"}
WORKER = {"X-Dev-Telegram-Id": "222222222"}


async def _role(client: AsyncClient, name: str, permissions: list[str]) -> int:
    data = {"name": name, "permissions": permissions, "all_processes": True}
    return (await client.post("/api/admin/roles", json=data, headers=ADMIN)).json()["id"]


async def _set(client: AsyncClient, user_id: int, role_ids: list[int], headers: dict = ADMIN):
    return await client.put(f"/api/admin/users/{user_id}/roles", json={"role_ids": role_ids}, headers=headers)


async def _me(client: AsyncClient, headers: dict) -> dict:
    return (await client.get("/api/auth/me", headers=headers)).json()


async def test_several_roles_are_given_and_taken_away(client: AsyncClient, admin_user: User, worker_user: User):
    assert (await _me(client, WORKER))["has_access"] is False
    first = await _role(client, "Перша", ["view"])
    second = await _role(client, "Друга", ["comment"])

    response = await _set(client, worker_user.id, [second, first, first])
    assert response.status_code == 200
    assert response.json()["role_ids"] == [first, second]
    listed = (await client.get("/api/admin/users", headers=ADMIN)).json()
    assert {u["id"]: u["role_ids"] for u in listed} == {admin_user.id: [], worker_user.id: [first, second]}
    assert (await _me(client, WORKER))["has_access"] is True

    assert (await _set(client, worker_user.id, [])).json()["role_ids"] == []
    assert (await _me(client, WORKER))["has_access"] is False


async def test_a_role_without_permissions_gives_no_access(client: AsyncClient, admin_user: User, worker_user: User):
    await _set(client, worker_user.id, [await _role(client, "Порожня", [])])
    assert (await _me(client, WORKER))["has_access"] is False


async def test_the_administrator_always_has_access(client: AsyncClient, admin_user: User):
    assert (await _me(client, ADMIN))["has_access"] is True


async def test_refusals(client: AsyncClient, admin_user: User, worker_user: User):
    role = await _role(client, "Роль", ["view"])
    assert (await _set(client, worker_user.id, [role], headers=WORKER)).status_code == 403
    assert (await _set(client, admin_user.id, [role])).status_code == 400
    assert (await _set(client, 999, [role])).status_code == 404
    assert (await _set(client, worker_user.id, [role, 999])).status_code == 404
    assert (await _me(client, WORKER))["has_access"] is False

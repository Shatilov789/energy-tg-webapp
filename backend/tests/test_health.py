"""Health check test.

The most basic check that the application starts and responds. A failure here points
at configuration or imports.
"""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_health_endpoint(client: AsyncClient):
    """GET /health returns 200 and status ok, without authentication."""
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"


def test_production_requires_bot_token():
    """The API refuses to start in production without a bot token; staging may run without one.

    Loading the settings never fails on this, so alembic works without the token.
    """
    from backend.app.core.config import Settings

    production = Settings(_env_file=None, app_env="production", telegram_bot_token="")
    with pytest.raises(RuntimeError, match="TELEGRAM_BOT_TOKEN"):
        production.check_api_runtime()
    Settings(_env_file=None, app_env="staging", telegram_bot_token="").check_api_runtime()
    Settings(
        _env_file=None, app_env="production", telegram_bot_token="123:abc", app_secret_key=_KEY
    ).check_api_runtime()


_KEY = "x" * 32


def test_production_requires_real_secret_key():
    """The key signs download links: production refuses the example values and short keys."""
    from backend.app.core.config import Settings

    for key in ("change-me", "change-me-in-production", "short-key"):
        settings = Settings(_env_file=None, app_env="production", telegram_bot_token="123:abc", app_secret_key=key)
        with pytest.raises(RuntimeError, match="APP_SECRET_KEY"):
            settings.check_api_runtime()
    # Staging (the test stack, CI) may keep the example value.
    Settings(_env_file=None, app_env="staging", app_secret_key="change-me").check_api_runtime()


@pytest.mark.asyncio
async def test_framework_errors_are_ukrainian(client: AsyncClient):
    """An unknown route or a wrong method answers in Ukrainian, not with Starlette's English phrase."""
    missing = await client.get("/api/no-such-route")
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Не знайдено"}

    wrong_method = await client.delete("/health")
    assert wrong_method.status_code == 405
    assert wrong_method.json() == {"detail": "Цей метод не підтримується"}
    assert "allow" in wrong_method.headers


def test_own_error_texts_stay():
    """Our own error texts pass through untouched."""
    from backend.app.api.errors import ukrainian_detail

    assert ukrainian_detail(404, "Обʼєкт не знайдено") == "Обʼєкт не знайдено"
    assert ukrainian_detail(599, "Network Connect Timeout") == "Network Connect Timeout"

"""The permanent button that opens the app from the chat with the bot."""

from unittest.mock import AsyncMock

import pytest
from telegram.error import TelegramError

from backend.app.core.config import settings
from backend.app.services.bot import _set_menu_button


async def test_button_opens_the_app(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "webapp_url", "https://crm.example.com/")
    bot = AsyncMock()
    await _set_menu_button(bot)

    # No chat_id: the button is the default for every chat.
    assert list(bot.set_chat_menu_button.await_args.kwargs) == ["menu_button"]
    button = bot.set_chat_menu_button.await_args.kwargs["menu_button"]
    assert button.text == "Відкрити CRM"
    assert button.web_app.url == "https://crm.example.com"


@pytest.mark.parametrize("url", ["", "http://localhost:5173"])
async def test_no_button_without_https(monkeypatch: pytest.MonkeyPatch, url: str):
    monkeypatch.setattr(settings, "webapp_url", url)
    bot = AsyncMock()
    await _set_menu_button(bot)
    bot.set_chat_menu_button.assert_not_awaited()


async def test_telegram_error_does_not_stop_the_bot(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "webapp_url", "https://crm.example.com")
    bot = AsyncMock()
    bot.set_chat_menu_button.side_effect = TelegramError("Timed out")
    await _set_menu_button(bot)

from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

import pytest

from bot.config import Config
from bot.db import Database


@dataclass
class FakeBot:
    """Записывает вызовы вместо обращения к Telegram API."""

    calls: list[tuple[str, dict[str, Any]]] = field(default_factory=list)

    def _record(self, _method: str, **kwargs: Any) -> None:
        self.calls.append((_method, kwargs))

    def called(self, name: str) -> list[dict[str, Any]]:
        return [kw for n, kw in self.calls if n == name]

    async def send_message(self, chat_id: int, text: str, **kwargs: Any) -> None:
        self._record("send_message", chat_id=chat_id, text=text, **kwargs)

    async def send_document(self, chat_id: int, document: Any, **kwargs: Any) -> None:
        self._record("send_document", chat_id=chat_id, document=document)

    async def create_chat_invite_link(self, chat_id: int, **kwargs: Any) -> SimpleNamespace:
        self._record("create_chat_invite_link", chat_id=chat_id, **kwargs)
        return SimpleNamespace(invite_link="https://t.me/+test-invite")

    async def ban_chat_member(self, chat_id: int, user_id: int, **kwargs: Any) -> None:
        self._record("ban_chat_member", chat_id=chat_id, user_id=user_id)

    async def unban_chat_member(self, chat_id: int, user_id: int, **kwargs: Any) -> None:
        self._record("unban_chat_member", chat_id=chat_id, user_id=user_id, **kwargs)

    async def get_chat(self, chat_id: int) -> SimpleNamespace:
        return SimpleNamespace(full_name="Іван Петренко", username="ivan_p")


@pytest.fixture
async def db():
    database = Database(":memory:")
    await database.connect()
    yield database
    await database.close()


@pytest.fixture
def bot() -> FakeBot:
    return FakeBot()


@pytest.fixture
def config() -> Config:
    return Config(bot_token="test", provider="demo", admin_ids=(1000,), channel_id=-100123)

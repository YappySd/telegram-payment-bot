from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from bot import texts
from bot.config import Config
from bot.db import Database


async def stats(message: Message, db: Database, config: Config) -> None:
    if message.from_user.id not in config.admin_ids:
        return
    await message.answer(texts.admin_stats(await db.stats()))


def build() -> Router:
    router = Router(name="admin")
    router.message.register(stats, Command("stats"))
    return router

"""Точка входа: python -m bot"""

from __future__ import annotations

import asyncio
import contextlib
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiohttp import web

from bot.config import load_config
from bot.db import Database
from bot.handlers import build_router
from bot.services.access import process_subscriptions
from bot.services.http import AiohttpClient
from bot.services.payments import build_provider
from bot.web import build_app

log = logging.getLogger("bot")


async def subscriptions_loop(bot: Bot, db: Database, interval: int) -> None:
    while True:
        try:
            reminded, removed = await process_subscriptions(bot, db)
            if reminded or removed:
                log.info("Подписки: напомнили %s, убрали %s", reminded, removed)
        except Exception:
            log.exception("Ошибка при проверке подписок")
        await asyncio.sleep(interval)


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    config = load_config()

    db = Database(config.db_path)
    await db.connect()
    http = AiohttpClient()
    bot = Bot(config.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    me = await bot.get_me()
    provider = build_provider(config, http, bot_username=me.username)

    dp = Dispatcher(db=db, config=config, provider=provider)
    dp.include_router(build_router())

    runner: web.AppRunner | None = None
    if config.needs_webhook_server:
        runner = web.AppRunner(build_app(bot, db, config, provider))
        await runner.setup()
        await web.TCPSite(runner, config.web_host, config.web_port).start()
        log.info("Приём уведомлений об оплате: %s/webhooks/%s", config.public_url, provider.name)

    expiry_task = asyncio.create_task(subscriptions_loop(bot, db, config.expiry_check_interval))
    log.info("Бот @%s запущен, способ оплаты: %s", me.username, provider.name)
    try:
        await dp.start_polling(bot)
    finally:
        expiry_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await expiry_task
        if runner:
            await runner.cleanup()
        await http.close()
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())

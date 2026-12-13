"""Выдача доступа после оплаты и снятие его по окончании подписки."""

from __future__ import annotations

import logging
import time

from aiogram import Bot
from aiogram.types import FSInputFile

from bot import keyboards, texts
from bot.config import Config
from bot.db import Database, Order
from bot.products import Product

log = logging.getLogger(__name__)

DEMO_CHANNEL_ID = 0  # подписка учитывается в БД, даже если канал не подключён


async def grant_access(bot: Bot, db: Database, config: Config, order: Order, product: Product) -> None:
    if product.kind == "file":
        await bot.send_message(order.user_id, texts.access_granted_file(product))
        if product.file_path and product.file_path.exists():
            await bot.send_document(order.user_id, FSInputFile(product.file_path))
        else:
            log.error("Файл товара %s не найден: %s", product.id, product.file_path)
        return

    channel_id = config.channel_id or DEMO_CHANNEL_ID
    expires_at = await db.extend_subscription(order.user_id, channel_id, product.duration_days or 30)

    if not config.channel_id:
        await bot.send_message(order.user_id, texts.access_granted_channel_demo(product, expires_at))
        return

    link = await bot.create_chat_invite_link(
        chat_id=config.channel_id,
        name=f"order {order.id}",
        member_limit=1,  # ссылку нельзя переслать другу
        expire_date=int(time.time()) + config.invite_ttl_hours * 3600,
    )
    # Если человек раньше был удалён из канала по окончании подписки — снимаем бан.
    await bot.unban_chat_member(config.channel_id, order.user_id, only_if_banned=True)
    await bot.send_message(
        order.user_id,
        texts.access_granted_channel(product, expires_at),
        reply_markup=keyboards.join(link.invite_link),
    )


async def process_subscriptions(bot: Bot, db: Database, now: int | None = None) -> tuple[int, int]:
    """Напоминает за сутки до конца подписки и убирает из канала тех, у кого она закончилась.

    Возвращает (сколько напомнили, сколько убрали).
    """
    reminded = removed = 0

    for sub in await db.subscriptions_to_remind(now=now):
        try:
            await bot.send_message(
                sub.user_id, texts.reminder(sub.expires_at), reply_markup=keyboards.renew()
            )
            reminded += 1
        except Exception:  # пользователь мог заблокировать бота
            log.warning("Не удалось напомнить пользователю %s", sub.user_id, exc_info=True)
        await db.mark_reminded(sub.user_id, sub.channel_id)

    for sub in await db.expired_subscriptions(now=now):
        if sub.channel_id != DEMO_CHANNEL_ID:
            try:
                # ban + unban = «исключить», при этом человек сможет вернуться после оплаты
                await bot.ban_chat_member(sub.channel_id, sub.user_id)
                await bot.unban_chat_member(sub.channel_id, sub.user_id, only_if_banned=True)
            except Exception:
                log.warning("Не удалось убрать %s из канала", sub.user_id, exc_info=True)
        await db.deactivate(sub.user_id, sub.channel_id)
        try:
            await bot.send_message(sub.user_id, texts.EXPIRED, reply_markup=keyboards.renew())
        except Exception:
            log.warning("Не удалось уведомить %s", sub.user_id, exc_info=True)
        removed += 1

    return reminded, removed

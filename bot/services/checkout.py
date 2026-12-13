"""Завершение оплаты: одна точка входа для webhook, кнопки «Проверить», демо и Stars."""

from __future__ import annotations

import html
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

from bot import texts
from bot.config import Config
from bot.db import Database, OrderStatus
from bot.products import get_product
from bot.services.access import grant_access

log = logging.getLogger(__name__)


async def complete_order(bot: Bot, db: Database, config: Config, order_id: str) -> bool:
    """Отмечает заказ оплаченным и выдаёт доступ. Повторные вызовы ничего не делают.

    Возвращает True, если именно этот вызов выдал доступ.
    """
    if not await db.mark_paid(order_id):
        return False

    order = await db.get_order(order_id)
    assert order is not None
    product = get_product(order.product_id)
    if product is None:
        log.error("Заказ %s оплачен, но товар %s не найден", order.id, order.product_id)
        return True

    await grant_access(bot, db, config, order, product)
    log.info("Заказ %s оплачен, доступ выдан пользователю %s", order.id, order.user_id)

    amount = f"{order.amount} ⭐" if order.currency == "XTR" else f"{order.amount / 100:.2f} грн"
    user = await _user_label(bot, order.user_id)
    for admin_id in config.admin_ids:
        try:
            await bot.send_message(
                admin_id, texts.admin_new_payment(user, product, amount, order.provider, order.id)
            )
        except Exception:
            log.warning("Не удалось уведомить админа %s", admin_id, exc_info=True)
    return True


async def fail_order(db: Database, order_id: str) -> bool:
    return await db.set_status(order_id, OrderStatus.FAILED)


async def _user_label(bot: Bot, user_id: int) -> str:
    try:
        chat = await bot.get_chat(user_id)
    except TelegramAPIError:
        return f"<code>{user_id}</code>"
    name = html.escape(chat.full_name or str(user_id))
    if chat.username:
        return f"{name} (@{chat.username})"
    return name

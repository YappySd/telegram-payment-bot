"""Сквозные сценарии: настоящие хендлеры aiogram, Telegram подменён."""

from dataclasses import replace

from aiogram import Dispatcher

from bot.db import OrderStatus
from bot.handlers import build_router
from bot.services.payments.demo import DemoProvider
from bot.services.payments.stars import StarsProvider
from tests.telegram_stub import (
    callback_update,
    make_bot,
    pre_checkout_update,
    successful_payment_update,
    text_update,
)


def make_dp(db, config, provider):
    dp = Dispatcher(db=db, config=config, provider=provider)
    dp.include_router(build_router())
    return dp


async def last_order(db):
    async with db.conn.execute("SELECT id FROM orders ORDER BY rowid DESC LIMIT 1") as cur:
        (order_id,) = await cur.fetchone()
    return await db.get_order(order_id)


async def test_demo_purchase_end_to_end(db, config):
    bot, session = make_bot()
    dp = make_dp(db, config, DemoProvider())

    await dp.feed_update(bot, text_update("/start"))
    assert "Вітаю, Іван" in session.sent("SendMessage")[0].text

    await dp.feed_update(bot, callback_update("product:club30"))
    await dp.feed_update(bot, callback_update("buy:club30"))
    order = await last_order(db)
    assert order.status == OrderStatus.PENDING and order.amount == 29900

    await dp.feed_update(bot, callback_update(f"demo_pay:{order.id}"))
    assert (await db.get_order(order.id)).status == OrderStatus.PAID
    assert len(session.sent("CreateChatInviteLink")) == 1
    granted = [m for m in session.sent("SendMessage") if m.chat_id == 42][-1]
    assert "Оплату отримано" in granted.text

    admin = [m for m in session.sent("SendMessage") if m.chat_id == 1000]
    assert len(admin) == 1 and "@ivan_p" in admin[0].text


async def test_cannot_pay_someone_elses_order(db, config):
    bot, session = make_bot()
    dp = make_dp(db, config, DemoProvider())
    await dp.feed_update(bot, callback_update("buy:guide", user_id=42))
    order = await last_order(db)

    await dp.feed_update(bot, callback_update(f"demo_pay:{order.id}", user_id=777))
    assert (await db.get_order(order.id)).status == OrderStatus.PENDING
    assert session.sent("SendDocument") == []


async def test_stars_purchase(db, config):
    bot, session = make_bot()
    dp = make_dp(db, replace(config, provider="stars"), StarsProvider())

    await dp.feed_update(bot, callback_update("buy:guide"))
    invoice = session.sent("SendInvoice")[0]
    assert invoice.currency == "XTR" and invoice.prices[0].amount == 75
    order = await last_order(db)

    await dp.feed_update(bot, pre_checkout_update(order.id, amount=1))  # подмена суммы
    assert session.sent("AnswerPreCheckoutQuery")[-1].ok is False

    await dp.feed_update(bot, pre_checkout_update(order.id, amount=75))
    assert session.sent("AnswerPreCheckoutQuery")[-1].ok is True

    await dp.feed_update(bot, successful_payment_update(order.id, amount=75))
    paid = await db.get_order(order.id)
    assert paid.status == OrderStatus.PAID and paid.provider_ref == "tg_charge_1"
    assert len(session.sent("SendDocument")) == 1


async def test_stats_only_for_admin(db, config):
    bot, session = make_bot()
    dp = make_dp(db, config, DemoProvider())
    await dp.feed_update(bot, text_update("/stats", user_id=42))
    assert session.sent("SendMessage") == []
    await dp.feed_update(bot, text_update("/stats", user_id=1000))
    assert "Статистика" in session.sent("SendMessage")[0].text

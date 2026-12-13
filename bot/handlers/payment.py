"""Создание заказа, оплата, проверка статуса, Telegram Stars."""

from __future__ import annotations

import logging

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, LabeledPrice, Message, PreCheckoutQuery

from bot import keyboards, texts
from bot.config import Config
from bot.db import Database, Order, OrderStatus
from bot.products import get_product
from bot.services.checkout import complete_order, fail_order
from bot.services.payments import PaymentProvider, PaymentStatus

log = logging.getLogger(__name__)


async def _own_order(call: CallbackQuery, db: Database) -> Order | None:
    order = await db.get_order(call.data.split(":", 1)[1])
    if order is None or order.user_id != call.from_user.id:
        await call.answer(texts.ORDER_NOT_FOUND, show_alert=True)
        return None
    return order


async def buy(call: CallbackQuery, bot: Bot, db: Database, provider: PaymentProvider) -> None:
    product = get_product(call.data.split(":", 1)[1])
    if product is None:
        await call.answer(texts.UNKNOWN_PRODUCT, show_alert=True)
        return

    order = await db.create_order(
        user_id=call.from_user.id,
        product_id=product.id,
        amount=provider.amount_for(product),
        currency=provider.currency,
        provider=provider.name,
    )
    try:
        invoice = await provider.create_invoice(order, product)
    except Exception:
        log.exception("Не удалось создать платёж для заказа %s", order.id)
        await fail_order(db, order.id)
        await call.answer(texts.PAYMENT_ERROR, show_alert=True)
        return
    await db.set_provider_ref(order.id, invoice.provider_ref)

    if provider.name == "stars":
        await bot.send_invoice(
            chat_id=call.from_user.id,
            title=product.title,
            description=product.description[:255],
            payload=order.id,
            currency="XTR",
            prices=[LabeledPrice(label=product.title, amount=order.amount)],
        )
    else:
        await call.message.edit_text(
            texts.invoice_message(product, provider.name, order.id),
            reply_markup=keyboards.payment(order.id, invoice.pay_url),
        )
    await call.answer()


async def check(
    call: CallbackQuery, bot: Bot, db: Database, config: Config, provider: PaymentProvider
) -> None:
    order = await _own_order(call, db)
    if order is None:
        return
    if order.status == OrderStatus.PAID:
        await call.answer(texts.ALREADY_PAID, show_alert=True)
        return

    status = await provider.get_status(order)
    if status == PaymentStatus.PAID:
        await call.message.delete_reply_markup()
        await complete_order(bot, db, config, order.id)
        await call.answer()
    elif status == PaymentStatus.FAILED:
        await fail_order(db, order.id)
        await call.message.edit_text(texts.PAYMENT_FAILED, reply_markup=keyboards.renew())
        await call.answer()
    else:
        await call.answer(texts.NOT_PAID_YET, show_alert=True)


async def demo_pay(
    call: CallbackQuery, bot: Bot, db: Database, config: Config, provider: PaymentProvider
) -> None:
    if provider.name != "demo":
        await call.answer()
        return
    order = await _own_order(call, db)
    if order is None:
        return
    await call.message.delete_reply_markup()
    if not await complete_order(bot, db, config, order.id):
        await call.answer(texts.ALREADY_PAID, show_alert=True)
        return
    await call.answer()


async def cancel(call: CallbackQuery, db: Database) -> None:
    order = await _own_order(call, db)
    if order is None:
        return
    await db.set_status(order.id, OrderStatus.CANCELLED)
    await call.message.edit_text(texts.ORDER_CANCELLED, reply_markup=keyboards.main_menu())
    await call.answer()


# ---------- Telegram Stars ----------


async def pre_checkout(query: PreCheckoutQuery, db: Database) -> None:
    order = await db.get_order(query.invoice_payload)
    ok = (
        order is not None
        and order.status == OrderStatus.PENDING
        and order.user_id == query.from_user.id
        and order.amount == query.total_amount
        and order.currency == query.currency
    )
    if ok:
        await query.answer(ok=True)
    else:
        await query.answer(ok=False, error_message=texts.ORDER_NOT_FOUND)


async def successful_payment(message: Message, bot: Bot, db: Database, config: Config) -> None:
    payment = message.successful_payment
    await db.set_provider_ref(payment.invoice_payload, payment.telegram_payment_charge_id)
    await complete_order(bot, db, config, payment.invoice_payload)


def build() -> Router:
    router = Router(name="payment")
    router.callback_query.register(buy, F.data.startswith("buy:"))
    router.callback_query.register(check, F.data.startswith("check:"))
    router.callback_query.register(demo_pay, F.data.startswith("demo_pay:"))
    router.callback_query.register(cancel, F.data.startswith("cancel:"))
    router.pre_checkout_query.register(pre_checkout)
    router.message.register(successful_payment, F.successful_payment)
    return router

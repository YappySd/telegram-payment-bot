"""Старт, каталог, карточка товара, «Мои подписки»."""

from __future__ import annotations

import html

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, Message

from bot import keyboards, texts
from bot.db import Database
from bot.products import get_product
from bot.services.access import DEMO_CHANNEL_ID
from bot.services.payments import PaymentProvider


def _start_text(name: str, provider: PaymentProvider) -> str:
    return texts.START.format(
        name=html.escape(name), provider=texts.PROVIDER_NAMES.get(provider.name, provider.name)
    )


async def start(message: Message, provider: PaymentProvider) -> None:
    await message.answer(
        _start_text(message.from_user.first_name, provider), reply_markup=keyboards.main_menu()
    )


async def menu(call: CallbackQuery, provider: PaymentProvider) -> None:
    await call.message.edit_text(
        _start_text(call.from_user.first_name, provider), reply_markup=keyboards.main_menu()
    )
    await call.answer()


async def catalog(call: CallbackQuery, provider: PaymentProvider) -> None:
    await call.message.answer(texts.CATALOG, reply_markup=keyboards.catalog(provider.name))
    await call.answer()


async def product_card(call: CallbackQuery, provider: PaymentProvider) -> None:
    product = get_product(call.data.split(":", 1)[1])
    if product is None:
        await call.answer(texts.UNKNOWN_PRODUCT, show_alert=True)
        return
    await call.message.edit_text(
        texts.product_card(product, provider.name),
        reply_markup=keyboards.product_card(product, provider.name),
    )
    await call.answer()


async def my_subscriptions(call: CallbackQuery, db: Database) -> None:
    subs = await db.user_subscriptions(call.from_user.id)
    if not subs:
        await call.answer(texts.NO_PURCHASES, show_alert=True)
        return
    title = "Закритий клуб" if subs[0].channel_id != DEMO_CHANNEL_ID else "Закритий клуб (демо)"
    items = [(title, sub.expires_at) for sub in subs]
    await call.message.answer(texts.my_subscriptions(items), reply_markup=keyboards.renew())
    await call.answer()


def build() -> Router:
    router = Router(name="menu")
    router.message.register(start, CommandStart())
    router.callback_query.register(menu, F.data == "menu")
    router.callback_query.register(catalog, F.data == "catalog")
    router.callback_query.register(product_card, F.data.startswith("product:"))
    router.callback_query.register(my_subscriptions, F.data == "my")
    return router

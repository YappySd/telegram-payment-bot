from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot import texts
from bot.products import PRODUCTS, Product


def main_menu() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=texts.BTN_CATALOG, callback_data="catalog")
    kb.button(text=texts.BTN_MY, callback_data="my")
    kb.adjust(1)
    return kb.as_markup()


def catalog(provider: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for product in PRODUCTS.values():
        kb.button(
            text=f"{product.title} · {texts.price_label(product, provider)}",
            callback_data=f"product:{product.id}",
        )
    kb.button(text=texts.BTN_BACK, callback_data="menu")
    kb.adjust(1)
    return kb.as_markup()


def product_card(product: Product, provider: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(
        text=texts.BTN_BUY.format(price=texts.price_label(product, provider)),
        callback_data=f"buy:{product.id}",
    )
    kb.button(text=texts.BTN_BACK, callback_data="catalog")
    kb.adjust(1)
    return kb.as_markup()


def payment(order_id: str, pay_url: str | None) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if pay_url:
        rows.append([InlineKeyboardButton(text=texts.BTN_PAY, url=pay_url)])
        rows.append([InlineKeyboardButton(text=texts.BTN_CHECK, callback_data=f"check:{order_id}")])
    else:
        rows.append([InlineKeyboardButton(text=texts.BTN_DEMO_PAY, callback_data=f"demo_pay:{order_id}")])
    rows.append([InlineKeyboardButton(text=texts.BTN_CANCEL, callback_data=f"cancel:{order_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def join(invite_link: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=texts.BTN_JOIN, url=invite_link)]]
    )


def renew() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=texts.BTN_RENEW, callback_data="catalog")]]
    )

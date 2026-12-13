"""Telegram Stars: оплата прямо в Telegram, без внешних сайтов и ключей.

Для цифровых товаров Telegram требует принимать оплату в Stars.
Статус приходит событием successful_payment, поэтому get_status смотрит в БД.
"""

from __future__ import annotations

from bot.db import Order, OrderStatus
from bot.products import Product
from bot.services.payments.base import Invoice, PaymentStatus


class StarsProvider:
    name = "stars"
    currency = "XTR"

    def amount_for(self, product: Product) -> int:
        return product.stars_price

    async def create_invoice(self, order: Order, product: Product) -> Invoice:
        return Invoice(provider_ref=f"stars-{order.id}", pay_url=None)

    async def get_status(self, order: Order) -> PaymentStatus:
        return PaymentStatus.PAID if order.status == OrderStatus.PAID else PaymentStatus.PENDING

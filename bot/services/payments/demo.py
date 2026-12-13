"""Демо-режим: работает без ключей, оплата подтверждается кнопкой в боте."""

from __future__ import annotations

from bot.db import Order, OrderStatus
from bot.products import Product
from bot.services.payments.base import Invoice, PaymentStatus


class DemoProvider:
    name = "demo"
    currency = "UAH"

    def amount_for(self, product: Product) -> int:
        return product.price

    async def create_invoice(self, order: Order, product: Product) -> Invoice:
        return Invoice(provider_ref=f"demo-{order.id}", pay_url=None)

    async def get_status(self, order: Order) -> PaymentStatus:
        return PaymentStatus.PAID if order.status == OrderStatus.PAID else PaymentStatus.PENDING

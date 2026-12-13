"""Общий интерфейс платёжных провайдеров."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from bot.db import Order
from bot.products import Product


class PaymentStatus(StrEnum):
    PENDING = "pending"
    PAID = "paid"
    FAILED = "failed"


@dataclass(frozen=True)
class Invoice:
    provider_ref: str  # id платежа у провайдера (по нему проверяем статус)
    pay_url: str | None  # ссылка на страницу оплаты; None — оплата внутри Telegram


class PaymentProvider(Protocol):
    name: str
    currency: str

    def amount_for(self, product: Product) -> int:
        """Сумма в минимальных единицах валюты провайдера."""

    async def create_invoice(self, order: Order, product: Product) -> Invoice: ...

    async def get_status(self, order: Order) -> PaymentStatus: ...

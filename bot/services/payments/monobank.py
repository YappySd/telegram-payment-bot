"""monobank (plata by mono): создание инвойса и проверка статуса.

Документация: https://api.monobank.ua/docs/acquiring.html
Тестовый токен выдаётся в кабинете https://api.monobank.ua/ — с ним платежи не списываются.

На webhook бот не доверяет телу запроса: по invoiceId он сам запрашивает
статус у monobank. Так поддельное уведомление ничего не даст.
"""

from __future__ import annotations

from bot.db import Order
from bot.products import Product
from bot.services.http import HttpClient
from bot.services.payments.base import Invoice, PaymentStatus

API = "https://api.monobank.ua/api/merchant"
UAH = 980

PAID = {"success"}
FAILED = {"failure", "reversed", "expired"}


class MonobankProvider:
    name = "monobank"
    currency = "UAH"

    def __init__(
        self,
        token: str,
        http: HttpClient,
        webhook_url: str,
        redirect_url: str | None = None,
        validity_seconds: int = 3600,
    ) -> None:
        self.token = token
        self.http = http
        self.webhook_url = webhook_url
        self.redirect_url = redirect_url
        self.validity_seconds = validity_seconds

    @property
    def headers(self) -> dict[str, str]:
        return {"X-Token": self.token}

    @staticmethod
    def map_status(status: str | None) -> PaymentStatus:
        if status in PAID:
            return PaymentStatus.PAID
        if status in FAILED:
            return PaymentStatus.FAILED
        return PaymentStatus.PENDING

    def amount_for(self, product: Product) -> int:
        return product.price  # monobank тоже принимает сумму в копейках

    async def create_invoice(self, order: Order, product: Product) -> Invoice:
        payload = {
            "amount": order.amount,
            "ccy": UAH,
            "merchantPaymInfo": {"reference": order.id, "destination": product.title},
            "webHookUrl": self.webhook_url,
            "validity": self.validity_seconds,
        }
        if self.redirect_url:
            payload["redirectUrl"] = self.redirect_url
        response = await self.http.post_json(f"{API}/invoice/create", payload, self.headers)
        return Invoice(provider_ref=response["invoiceId"], pay_url=response["pageUrl"])

    async def get_status(self, order: Order) -> PaymentStatus:
        if not order.provider_ref:
            return PaymentStatus.PENDING
        response = await self.http.get_json(
            f"{API}/invoice/status?invoiceId={order.provider_ref}", self.headers
        )
        return self.map_status(response.get("status"))

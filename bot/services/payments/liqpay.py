"""LiqPay (ПриватБанк): платёжная ссылка, проверка подписи callback и статуса.

Документация: https://www.liqpay.ua/documentation/api/aquiring/checkout/doc
Подпись: base64(sha1(private_key + data + private_key)).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from typing import Any
from urllib.parse import urlencode

from bot.db import Order
from bot.products import Product
from bot.services.http import HttpClient
from bot.services.payments.base import Invoice, PaymentStatus

CHECKOUT_URL = "https://www.liqpay.ua/api/3/checkout"
API_URL = "https://www.liqpay.ua/api/request"

PAID = {"success", "sandbox"}
FAILED = {"failure", "error", "reversed"}


class LiqPaySignatureError(ValueError):
    pass


class LiqPayProvider:
    name = "liqpay"
    currency = "UAH"

    def __init__(
        self,
        public_key: str,
        private_key: str,
        http: HttpClient,
        server_url: str,
        result_url: str | None = None,
        sandbox: bool = True,
    ) -> None:
        self.public_key = public_key
        self.private_key = private_key
        self.http = http
        self.server_url = server_url
        self.result_url = result_url
        self.sandbox = sandbox

    # ----- подпись -----

    def encode(self, params: dict[str, Any]) -> tuple[str, str]:
        data = base64.b64encode(json.dumps(params, ensure_ascii=False).encode()).decode()
        return data, self.sign(data)

    def sign(self, data: str) -> str:
        raw = (self.private_key + data + self.private_key).encode()
        return base64.b64encode(hashlib.sha1(raw).digest()).decode()

    def decode_callback(self, data: str, signature: str) -> dict[str, Any]:
        """Проверяет подпись уведомления и возвращает его содержимое."""
        if not hmac.compare_digest(self.sign(data), signature):
            raise LiqPaySignatureError("Неверная подпись LiqPay")
        return json.loads(base64.b64decode(data))

    @staticmethod
    def map_status(status: str | None) -> PaymentStatus:
        if status in PAID:
            return PaymentStatus.PAID
        if status in FAILED:
            return PaymentStatus.FAILED
        return PaymentStatus.PENDING

    # ----- API -----

    def amount_for(self, product: Product) -> int:
        return product.price

    async def create_invoice(self, order: Order, product: Product) -> Invoice:
        params: dict[str, Any] = {
            "version": 3,
            "public_key": self.public_key,
            "action": "pay",
            "amount": f"{order.amount / 100:.2f}",
            "currency": self.currency,
            "description": product.title,
            "order_id": order.id,
            "server_url": self.server_url,
        }
        if self.result_url:
            params["result_url"] = self.result_url
        if self.sandbox:
            params["sandbox"] = 1
        data, signature = self.encode(params)
        url = f"{CHECKOUT_URL}?{urlencode({'data': data, 'signature': signature})}"
        return Invoice(provider_ref=order.id, pay_url=url)

    async def get_status(self, order: Order) -> PaymentStatus:
        data, signature = self.encode(
            {"version": 3, "public_key": self.public_key, "action": "status", "order_id": order.id}
        )
        response = await self.http.post_form(API_URL, {"data": data, "signature": signature})
        return self.map_status(response.get("status"))

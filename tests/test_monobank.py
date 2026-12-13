import pytest

from bot.db import Order, OrderStatus
from bot.products import PRODUCTS
from bot.services.payments import PaymentStatus
from bot.services.payments.monobank import MonobankProvider


class FakeHttp:
    def __init__(self, response):
        self.response = response
        self.requests = []

    async def post_json(self, url, payload, headers=None):
        self.requests.append(("POST", url, payload, headers))
        return self.response

    async def get_json(self, url, headers=None):
        self.requests.append(("GET", url, None, headers))
        return self.response


def make_order(ref=None):
    return Order("abc123", 1, "guide", 14900, "UAH", "monobank", ref, OrderStatus.PENDING, 0, None)


async def test_create_invoice_sends_kopecks_and_webhook():
    http = FakeHttp({"invoiceId": "inv_1", "pageUrl": "https://pay.mbnk.biz/inv_1"})
    provider = MonobankProvider("test-token", http, webhook_url="https://example.com/webhooks/monobank")

    invoice = await provider.create_invoice(make_order(), PRODUCTS["guide"])

    _, url, payload, headers = http.requests[0]
    assert url.endswith("/invoice/create")
    assert payload["amount"] == 14900 and payload["ccy"] == 980
    assert payload["merchantPaymInfo"]["reference"] == "abc123"
    assert payload["webHookUrl"] == "https://example.com/webhooks/monobank"
    assert headers == {"X-Token": "test-token"}
    assert invoice.provider_ref == "inv_1"
    assert invoice.pay_url == "https://pay.mbnk.biz/inv_1"


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("success", PaymentStatus.PAID),
        ("processing", PaymentStatus.PENDING),
        ("hold", PaymentStatus.PENDING),
        ("failure", PaymentStatus.FAILED),
        ("expired", PaymentStatus.FAILED),
    ],
)
async def test_get_status(status, expected):
    http = FakeHttp({"status": status})
    provider = MonobankProvider("t", http, webhook_url="https://example.com/w")
    assert await provider.get_status(make_order(ref="inv_1")) == expected
    assert http.requests[0][1].endswith("invoiceId=inv_1")

import base64
import hashlib
import json
from urllib.parse import parse_qs, urlparse

import pytest

from bot.db import Order, OrderStatus
from bot.products import PRODUCTS
from bot.services.payments import PaymentStatus
from bot.services.payments.liqpay import LiqPayProvider, LiqPaySignatureError


class FakeHttp:
    def __init__(self, response):
        self.response = response
        self.requests = []

    async def post_form(self, url, form):
        self.requests.append((url, form))
        return self.response


def make_provider(http=None, sandbox=True):
    return LiqPayProvider(
        public_key="sandbox_pub",
        private_key="sandbox_priv",
        http=http or FakeHttp({}),
        server_url="https://example.com/webhooks/liqpay",
        sandbox=sandbox,
    )


def make_order(order_id="abc123", amount=29900):
    return Order(order_id, 1, "club30", amount, "UAH", "liqpay", None, OrderStatus.PENDING, 0, None)


def test_signature_matches_liqpay_formula():
    provider = make_provider()
    data = base64.b64encode(b'{"a":1}').decode()
    expected = base64.b64encode(
        hashlib.sha1(b"sandbox_priv" + data.encode() + b"sandbox_priv").digest()
    ).decode()
    assert provider.sign(data) == expected


async def test_checkout_link_contains_signed_params():
    provider = make_provider()
    invoice = await provider.create_invoice(make_order(), PRODUCTS["club30"])

    query = parse_qs(urlparse(invoice.pay_url).query)
    data, signature = query["data"][0], query["signature"][0]
    params = provider.decode_callback(data, signature)  # подпись сходится

    assert params["amount"] == "299.00"
    assert params["currency"] == "UAH"
    assert params["order_id"] == "abc123"
    assert params["sandbox"] == 1
    assert params["server_url"].endswith("/webhooks/liqpay")


async def test_sandbox_flag_can_be_disabled():
    provider = make_provider(sandbox=False)
    invoice = await provider.create_invoice(make_order(), PRODUCTS["club30"])
    query = parse_qs(urlparse(invoice.pay_url).query)
    assert "sandbox" not in json.loads(base64.b64decode(query["data"][0]))


def test_forged_callback_is_rejected():
    provider = make_provider()
    data = base64.b64encode(json.dumps({"order_id": "x", "status": "success"}).encode()).decode()
    with pytest.raises(LiqPaySignatureError):
        provider.decode_callback(data, "forged")


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("success", PaymentStatus.PAID),
        ("sandbox", PaymentStatus.PAID),
        ("failure", PaymentStatus.FAILED),
        ("reversed", PaymentStatus.FAILED),
        ("processing", PaymentStatus.PENDING),
        (None, PaymentStatus.PENDING),
    ],
)
def test_status_mapping(status, expected):
    assert LiqPayProvider.map_status(status) == expected


async def test_get_status_uses_signed_request():
    http = FakeHttp({"status": "success"})
    provider = make_provider(http)
    assert await provider.get_status(make_order()) == PaymentStatus.PAID
    _, form = http.requests[0]
    assert provider.decode_callback(form["data"], form["signature"])["action"] == "status"

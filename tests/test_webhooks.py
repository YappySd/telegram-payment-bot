import base64
import json
from dataclasses import replace

import pytest
from aiohttp.test_utils import TestClient, TestServer

from bot.db import OrderStatus
from bot.services.payments import PaymentStatus
from bot.services.payments.liqpay import LiqPayProvider
from bot.web import build_app


class StubMonobank:
    name = "monobank"
    currency = "UAH"

    def __init__(self, status):
        self.status = status
        self.checked = []

    async def get_status(self, order):
        self.checked.append(order.provider_ref)
        return self.status


@pytest.fixture
async def make_client():
    clients = []

    async def factory(app):
        client = TestClient(TestServer(app))
        await client.start_server()
        clients.append(client)
        return client

    yield factory
    for client in clients:
        await client.close()


def liqpay():
    return LiqPayProvider("pub", "priv", http=None, server_url="https://example.com/webhooks/liqpay")


def signed(provider, payload):
    data = base64.b64encode(json.dumps(payload).encode()).decode()
    return {"data": data, "signature": provider.sign(data)}


async def test_liqpay_callback_pays_order(bot, db, config, make_client):
    provider = liqpay()
    order = await db.create_order(42, "club30", 29900, "UAH", "liqpay")
    client = await make_client(build_app(bot, db, replace(config, provider="liqpay"), provider))

    form = signed(provider, {"order_id": order.id, "status": "sandbox"})
    resp = await client.post("/webhooks/liqpay", data=form)
    assert resp.status == 200
    assert (await db.get_order(order.id)).status == OrderStatus.PAID

    # LiqPay может прислать то же уведомление ещё раз — доступ не дублируется
    await client.post("/webhooks/liqpay", data=form)
    assert len(bot.called("create_chat_invite_link")) == 1


async def test_liqpay_forged_callback_rejected(bot, db, config, make_client):
    provider = liqpay()
    order = await db.create_order(42, "club30", 29900, "UAH", "liqpay")
    client = await make_client(build_app(bot, db, config, provider))

    data = base64.b64encode(json.dumps({"order_id": order.id, "status": "success"}).encode()).decode()
    resp = await client.post("/webhooks/liqpay", data={"data": data, "signature": "fake"})
    assert resp.status == 400
    assert (await db.get_order(order.id)).status == OrderStatus.PENDING
    assert bot.calls == []


async def test_liqpay_failure_marks_order_failed(bot, db, config, make_client):
    provider = liqpay()
    order = await db.create_order(42, "club30", 29900, "UAH", "liqpay")
    client = await make_client(build_app(bot, db, config, provider))

    await client.post("/webhooks/liqpay", data=signed(provider, {"order_id": order.id, "status": "failure"}))
    assert (await db.get_order(order.id)).status == OrderStatus.FAILED


async def test_monobank_webhook_checks_status_via_api(bot, db, config, make_client):
    provider = StubMonobank(PaymentStatus.PAID)
    order = await db.create_order(42, "guide", 14900, "UAH", "monobank")
    await db.set_provider_ref(order.id, "inv_77")
    client = await make_client(build_app(bot, db, config, provider))

    # даже если в теле написано success, бот сверяется с API
    resp = await client.post("/webhooks/monobank", json={"invoiceId": "inv_77", "status": "success"})
    assert resp.status == 200
    assert provider.checked == ["inv_77"]
    assert (await db.get_order(order.id)).status == OrderStatus.PAID
    assert len(bot.called("send_document")) == 1


async def test_monobank_fake_success_is_ignored(bot, db, config, make_client):
    provider = StubMonobank(PaymentStatus.PENDING)  # API говорит: ещё не оплачено
    order = await db.create_order(42, "guide", 14900, "UAH", "monobank")
    await db.set_provider_ref(order.id, "inv_78")
    client = await make_client(build_app(bot, db, config, provider))

    await client.post("/webhooks/monobank", json={"invoiceId": "inv_78", "status": "success"})
    assert (await db.get_order(order.id)).status == OrderStatus.PENDING
    assert bot.calls == []

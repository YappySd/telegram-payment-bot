"""HTTP-сервер для уведомлений об оплате от LiqPay и monobank."""

from __future__ import annotations

import logging

from aiogram import Bot
from aiohttp import web

from bot.config import Config
from bot.db import Database
from bot.services.checkout import complete_order, fail_order
from bot.services.payments import PaymentProvider, PaymentStatus
from bot.services.payments.liqpay import LiqPayProvider, LiqPaySignatureError

log = logging.getLogger(__name__)

BOT = web.AppKey("bot", Bot)
DB = web.AppKey("db", Database)
CONFIG = web.AppKey("config", Config)
PROVIDER = web.AppKey("provider", object)


async def _apply_status(app: web.Application, order_id: str, status: PaymentStatus) -> None:
    if status == PaymentStatus.PAID:
        await complete_order(app[BOT], app[DB], app[CONFIG], order_id)
    elif status == PaymentStatus.FAILED:
        await fail_order(app[DB], order_id)


async def liqpay_callback(request: web.Request) -> web.Response:
    provider = request.app[PROVIDER]
    if not isinstance(provider, LiqPayProvider):
        raise web.HTTPNotFound()
    form = await request.post()
    try:
        payload = provider.decode_callback(str(form.get("data", "")), str(form.get("signature", "")))
    except (LiqPaySignatureError, ValueError):
        log.warning("LiqPay: отклонено уведомление с неверной подписью")
        raise web.HTTPBadRequest(text="bad signature") from None

    order_id = str(payload.get("order_id", ""))
    if await request.app[DB].get_order(order_id) is None:
        log.warning("LiqPay: неизвестный заказ %s", order_id)
        return web.Response(text="unknown order")
    await _apply_status(request.app, order_id, provider.map_status(payload.get("status")))
    return web.Response(text="ok")


async def monobank_webhook(request: web.Request) -> web.Response:
    provider: PaymentProvider = request.app[PROVIDER]
    if provider.name != "monobank":
        raise web.HTTPNotFound()
    try:
        invoice_id = str((await request.json())["invoiceId"])
    except (ValueError, KeyError, TypeError):
        raise web.HTTPBadRequest(text="bad payload") from None

    order = await request.app[DB].get_order_by_ref(invoice_id)
    if order is None:
        log.warning("monobank: неизвестный инвойс %s", invoice_id)
        return web.Response(text="unknown invoice")
    # Телу запроса не доверяем: статус спрашиваем у monobank сами.
    await _apply_status(request.app, order.id, await provider.get_status(order))
    return web.Response(text="ok")


async def health(request: web.Request) -> web.Response:
    return web.json_response({"status": "ok"})


def build_app(bot: Bot, db: Database, config: Config, provider: PaymentProvider) -> web.Application:
    app = web.Application()
    app[BOT] = bot
    app[DB] = db
    app[CONFIG] = config
    app[PROVIDER] = provider
    app.router.add_post("/webhooks/liqpay", liqpay_callback)
    app.router.add_post("/webhooks/monobank", monobank_webhook)
    app.router.add_get("/health", health)
    return app

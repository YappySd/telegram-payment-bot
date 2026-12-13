from __future__ import annotations

from bot.config import Config
from bot.services.http import HttpClient
from bot.services.payments.base import Invoice, PaymentProvider, PaymentStatus
from bot.services.payments.demo import DemoProvider
from bot.services.payments.liqpay import LiqPayProvider
from bot.services.payments.monobank import MonobankProvider
from bot.services.payments.stars import StarsProvider

__all__ = [
    "Invoice",
    "PaymentProvider",
    "PaymentStatus",
    "build_provider",
]


def build_provider(config: Config, http: HttpClient, bot_username: str | None = None) -> PaymentProvider:
    back_to_bot = f"https://t.me/{bot_username}" if bot_username else None
    if config.provider == "liqpay":
        return LiqPayProvider(
            public_key=config.liqpay_public_key,
            private_key=config.liqpay_private_key,
            http=http,
            server_url=f"{config.public_url}/webhooks/liqpay",
            result_url=back_to_bot,
            sandbox=config.liqpay_sandbox,
        )
    if config.provider == "monobank":
        return MonobankProvider(
            token=config.monobank_token,
            http=http,
            webhook_url=f"{config.public_url}/webhooks/monobank",
            redirect_url=back_to_bot,
        )
    if config.provider == "stars":
        return StarsProvider()
    return DemoProvider()

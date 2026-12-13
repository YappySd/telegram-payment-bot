"""Настройки бота из переменных окружения (.env)."""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

PROVIDERS = ("demo", "liqpay", "monobank", "stars")


@dataclass(frozen=True)
class Config:
    bot_token: str
    provider: str = "demo"
    admin_ids: tuple[int, ...] = ()
    channel_id: int | None = None
    db_path: str = "data/bot.sqlite3"

    # Публичный адрес сервера, на который платёжка шлёт уведомления (webhook).
    public_url: str | None = None
    web_host: str = "0.0.0.0"
    web_port: int = 8080

    liqpay_public_key: str = ""
    liqpay_private_key: str = ""
    liqpay_sandbox: bool = True

    monobank_token: str = ""

    # Сколько часов живёт одноразовая ссылка-приглашение в канал.
    invite_ttl_hours: int = 24
    # Как часто проверять истёкшие подписки (секунды).
    expiry_check_interval: int = 600

    @property
    def needs_webhook_server(self) -> bool:
        return self.provider in ("liqpay", "monobank")


def _bool(value: str | None, default: bool) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def _int_or_none(value: str | None) -> int | None:
    return int(value) if value and value.strip() else None


def load_config() -> Config:
    load_dotenv()

    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("BOT_TOKEN не задан. Скопируйте .env.example в .env и заполните его.")

    provider = os.getenv("PAYMENT_PROVIDER", "demo").strip().lower() or "demo"
    if provider not in PROVIDERS:
        raise RuntimeError(f"PAYMENT_PROVIDER должен быть одним из: {', '.join(PROVIDERS)}")

    admin_ids = tuple(int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x)

    config = Config(
        bot_token=token,
        provider=provider,
        admin_ids=admin_ids,
        channel_id=_int_or_none(os.getenv("CHANNEL_ID")),
        db_path=os.getenv("DB_PATH", "data/bot.sqlite3"),
        public_url=(os.getenv("PUBLIC_URL") or "").rstrip("/") or None,
        web_host=os.getenv("WEB_HOST", "0.0.0.0"),
        web_port=int(os.getenv("WEB_PORT", "8080")),
        liqpay_public_key=os.getenv("LIQPAY_PUBLIC_KEY", ""),
        liqpay_private_key=os.getenv("LIQPAY_PRIVATE_KEY", ""),
        liqpay_sandbox=_bool(os.getenv("LIQPAY_SANDBOX"), True),
        monobank_token=os.getenv("MONOBANK_TOKEN", ""),
        invite_ttl_hours=int(os.getenv("INVITE_TTL_HOURS", "24")),
        expiry_check_interval=int(os.getenv("EXPIRY_CHECK_INTERVAL", "600")),
    )

    if provider == "liqpay" and not (config.liqpay_public_key and config.liqpay_private_key):
        raise RuntimeError("Для LiqPay нужны LIQPAY_PUBLIC_KEY и LIQPAY_PRIVATE_KEY.")
    if provider == "monobank" and not config.monobank_token:
        raise RuntimeError("Для monobank нужен MONOBANK_TOKEN.")
    if config.needs_webhook_server and not config.public_url:
        raise RuntimeError("Для LiqPay и monobank нужен PUBLIC_URL, куда придёт уведомление об оплате.")
    return config

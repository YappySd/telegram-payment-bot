"""Все тексты бота в одном месте: их легко поменять или перевести."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from bot.products import Product

KYIV = timezone(timedelta(hours=2))

START = (
    "Вітаю, {name}! 👋\n\n"
    "Тут можна оплатити доступ до закритого клубу або купити гайд. "
    "Оплата через {provider}, доступ видається автоматично одразу після оплати."
)

PROVIDER_NAMES = {
    "demo": "демо-режим",
    "liqpay": "LiqPay",
    "monobank": "monobank",
    "stars": "Telegram Stars ⭐",
}

CATALOG = "Оберіть, що хочете придбати:"
NO_PURCHASES = "У вас поки немає активних підписок."
UNKNOWN_PRODUCT = "Такого товару вже немає."
ORDER_NOT_FOUND = "Замовлення не знайдено."
NOT_PAID_YET = "Оплата ще не надійшла. Якщо ви вже оплатили, зачекайте хвилину і перевірте знову."
PAYMENT_FAILED = "Оплата не пройшла. Можна спробувати ще раз 👇"
ORDER_CANCELLED = "Замовлення скасовано."
ALREADY_PAID = "Це замовлення вже оплачене ✅"
PAYMENT_ERROR = "Не вдалося створити платіж. Спробуйте пізніше або напишіть у підтримку."

BTN_CATALOG = "🛍 Каталог"
BTN_MY = "🔑 Мої підписки"
BTN_BUY = "Купити за {price}"
BTN_PAY = "💳 Перейти до оплати"
BTN_CHECK = "🔄 Я оплатив, перевірити"
BTN_DEMO_PAY = "✅ Оплатити (демо)"
BTN_CANCEL = "✖️ Скасувати"
BTN_BACK = "← Назад"
BTN_JOIN = "➡️ Увійти в канал"
BTN_RENEW = "🔁 Продовжити"


def price_label(product: Product, provider: str) -> str:
    if provider == "stars":
        return f"{product.stars_price} ⭐"
    return f"{product.price_uah} грн"


def product_card(product: Product, provider: str) -> str:
    lines = [f"<b>{product.title}</b>", "", product.description, ""]
    lines.append(f"Ціна: <b>{price_label(product, provider)}</b>")
    return "\n".join(lines)


def invoice_message(product: Product, provider: str, order_id: str) -> str:
    if provider == "demo":
        tail = "Це демо: справжні гроші не списуються. Натисніть «Оплатити», щоб імітувати успішний платіж."
    else:
        tail = "Натисніть кнопку нижче, щоб оплатити. Після оплати доступ прийде сюди автоматично."
    return (
        f"Замовлення <code>#{order_id}</code>\n"
        f"{product.title} — <b>{price_label(product, provider)}</b>\n\n{tail}"
    )


def fmt_date(ts: int) -> str:
    return datetime.fromtimestamp(ts, KYIV).strftime("%d.%m.%Y")


def access_granted_channel(product: Product, expires_at: int) -> str:
    return (
        "Оплату отримано, дякую! ✅\n\n"
        f"<b>{product.title}</b>\n"
        f"Доступ діє до <b>{fmt_date(expires_at)}</b>.\n\n"
        "Посилання нижче одноразове: воно спрацює лише для вас."
    )


def access_granted_channel_demo(product: Product, expires_at: int) -> str:
    return (
        "Оплату отримано, дякую! ✅\n\n"
        f"<b>{product.title}</b>\n"
        f"Доступ діє до <b>{fmt_date(expires_at)}</b>.\n\n"
        "Канал у демо-режимі не підключено (CHANNEL_ID порожній). "
        "Зазвичай тут з'являється одноразове посилання-запрошення."
    )


def access_granted_file(product: Product) -> str:
    return f"Оплату отримано, дякую! ✅\n\nВаш файл: <b>{product.title}</b>"


def my_subscriptions(items: list[tuple[str, int]]) -> str:
    lines = ["<b>Ваші підписки</b>", ""]
    lines += [f"• {title} — до {fmt_date(expires_at)}" for title, expires_at in items]
    return "\n".join(lines)


def reminder(expires_at: int) -> str:
    return (
        f"Нагадування: доступ до клубу закінчується {fmt_date(expires_at)}. "
        "Продовжіть зараз, щоб не втратити доступ 👇"
    )


EXPIRED = "Термін доступу закінчився, тому вас прибрано з каналу. Повернутися можна будь-коли 👇"


def admin_new_payment(user: str, product: Product, amount: str, provider: str, order_id: str) -> str:
    return (
        "💰 <b>Нова оплата</b>\n"
        f"Покупець: {user}\n"
        f"Товар: {product.title}\n"
        f"Сума: {amount}\n"
        f"Спосіб: {PROVIDER_NAMES.get(provider, provider)}\n"
        f"Замовлення: <code>#{order_id}</code>"
    )


def admin_stats(stats: dict[str, int]) -> str:
    revenue = f"{stats['revenue'] / 100:,.2f}".replace(",", " ")
    return (
        "📊 <b>Статистика</b>\n\n"
        f"Оплачених замовлень: <b>{stats['paid']}</b>\n"
        f"Виручка: <b>{revenue} грн</b>\n"
        f"Покупців: <b>{stats['buyers']}</b>\n"
        f"Активних підписок: <b>{stats['active_subs']}</b>\n"
        f"Очікують оплати: <b>{stats['pending']}</b>"
    )

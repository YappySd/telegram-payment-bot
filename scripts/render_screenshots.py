"""Рисует скриншоты переписки для README из НАСТОЯЩИХ ответов бота.

Бот прогоняется через подменённый Telegram (tests/telegram_stub.py), а то,
что он отправил бы пользователю, рисуется в стиле Telegram.

    python scripts/render_screenshots.py
"""

from __future__ import annotations

import asyncio
import html
import os
import re
import sys
from dataclasses import replace
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from aiogram import Dispatcher  # noqa: E402

from bot.config import Config  # noqa: E402
from bot.db import DAY, Database  # noqa: E402
from bot.handlers import build_router  # noqa: E402
from bot.services.access import process_subscriptions  # noqa: E402
from bot.services.checkout import complete_order  # noqa: E402
from bot.services.payments.liqpay import LiqPayProvider  # noqa: E402
from tests.telegram_stub import callback_update, make_bot, text_update  # noqa: E402

OUT = ROOT / "docs" / "screenshots"
FONT_DIR = Path(os.getenv("FONT_DIR", "/usr/share/fonts/opentype/inter"))
EMOJI_FONT = Path(os.getenv("EMOJI_FONT", "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"))
MONO_FONT = Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf")

S = 2  # масштаб для чёткости
W = 430 * S
FS = 15 * S
PAD = 12 * S
BUBBLE_MAX = int(W * 0.80)

BG = (205, 220, 196)
HEADER = (82, 136, 193)
BOT_BUBBLE = (255, 255, 255)
USER_BUBBLE = (239, 253, 222)
TEXT = (20, 20, 20)
BUTTON = (120, 150, 110)
LINK = (36, 113, 189)


def font(name: str, size: int = FS) -> ImageFont.FreeTypeFont:
    path = FONT_DIR / name
    if path.exists():
        return ImageFont.truetype(str(path), size)
    return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", size)


FONTS = {
    "r": font("Inter-Regular.otf"),
    "b": font("Inter-SemiBold.otf"),
    "code": ImageFont.truetype(str(MONO_FONT), FS - 2 * S),
    "small": font("Inter-Regular.otf", 12 * S),
    "title": font("Inter-SemiBold.otf", 16 * S),
}
_emoji_cache: dict[str, Image.Image] = {}


def is_emoji(ch: str) -> bool:
    return ord(ch) >= 0x1F000 or ch in "✅⭐✖➡✔⚡"


def emoji_img(ch: str, size: int) -> Image.Image:
    key = f"{ch}{size}"
    if key not in _emoji_cache:
        f = ImageFont.truetype(str(EMOJI_FONT), 109)
        img = Image.new("RGBA", (140, 140), (0, 0, 0, 0))
        ImageDraw.Draw(img).text((0, 0), ch, font=f, embedded_color=True)
        img = img.crop(img.getbbox() or (0, 0, 1, 1))
        img.thumbnail((size, size), Image.LANCZOS)
        _emoji_cache[key] = img
    return _emoji_cache[key]


# ---------- разметка ----------


def parse_html(text: str) -> list[tuple[str, str]]:
    """'<b>x</b> y' -> [('x','b'), (' y','r')]"""
    runs, style = [], "r"
    for part in re.split(r"(</?b>|</?code>)", text):
        if part in ("<b>", "<code>"):
            style = part.strip("<>")
        elif part in ("</b>", "</code>"):
            style = "r"
        elif part:
            runs.append((html.unescape(part.replace("️", "")), style))
    return runs


def piece_width(text: str, style: str) -> int:
    w = 0
    for ch in text:
        if is_emoji(ch):
            w += FS + 2 * S
        else:
            w += FONTS[style].getlength(ch)
    return int(w)


def layout(runs: list[tuple[str, str]], max_w: int) -> list[list[tuple[str, str]]]:
    lines: list[list[tuple[str, str]]] = [[]]
    x = 0
    for text, style in runs:
        for i, para in enumerate(text.split("\n")):
            if i:
                lines.append([])
                x = 0
            for word in re.findall(r"\S+\s*|\s+", para):
                w = piece_width(word, style)
                if x + w > max_w and x > 0 and word.strip():
                    lines.append([])
                    x = 0
                lines[-1].append((word, style))
                x += w
    return lines


def draw_runs(img: Image.Image, d: ImageDraw.ImageDraw, x: int, y: int, line, color=TEXT) -> None:
    for text, style in line:
        for ch in text:
            if is_emoji(ch):
                e = emoji_img(ch, FS + 2 * S)
                img.paste(e, (x, y + 1 * S), e)
                x += FS + 2 * S
            else:
                d.text((x, y), ch, font=FONTS[style], fill=LINK if style == "code" else color)
                x += int(FONTS[style].getlength(ch))


def line_w(line) -> int:
    return sum(piece_width(t, s) for t, s in line)


LINE_H = int(FS * 1.42)


# ---------- элементы чата ----------


class Chat:
    def __init__(self, title: str, subtitle: str = "бот") -> None:
        self.title, self.subtitle = title, subtitle
        self.items: list[tuple] = []

    def bot(self, text: str, buttons: list[list[str]] | None = None) -> None:
        self.items.append(("bot", text, buttons or []))

    def user(self, text: str) -> None:
        self.items.append(("user", text, []))

    def note(self, text: str) -> None:
        self.items.append(("note", text, []))

    def _measure(self, kind: str, text: str, buttons) -> int:
        if kind == "note":
            return 26 * S
        lines = layout(parse_html(text), BUBBLE_MAX - 2 * PAD)
        h = len(lines) * LINE_H + 2 * PAD - 4 * S
        h += sum(40 * S + 4 * S for _ in buttons) + (4 * S if buttons else 0)
        return h + 8 * S

    def render(self, path: Path) -> None:
        header_h = 56 * S
        total = header_h + 12 * S + sum(self._measure(*it) for it in self.items) + 8 * S
        img = Image.new("RGB", (W, total), BG)
        d = ImageDraw.Draw(img)

        d.rectangle([0, 0, W, header_h], fill=HEADER)
        d.ellipse([12 * S, 9 * S, 50 * S, 47 * S], fill=(255, 255, 255))
        d.text((31 * S, 28 * S), self.title[0], font=FONTS["title"], fill=HEADER, anchor="mm")
        d.text((62 * S, 10 * S), self.title, font=FONTS["title"], fill=(255, 255, 255))
        d.text((62 * S, 32 * S), self.subtitle, font=FONTS["small"], fill=(220, 232, 245))

        y = header_h + 12 * S
        for kind, text, buttons in self.items:
            if kind == "note":
                tw = FONTS["small"].getlength(text)
                x0 = (W - tw) / 2 - 10 * S
                d.rounded_rectangle(
                    [x0, y, W - x0, y + 20 * S], radius=10 * S, fill=(120, 140, 110)
                )
                d.text((W / 2, y + 10 * S), text, font=FONTS["small"], fill="white", anchor="mm")
                y += 26 * S
                continue

            lines = layout(parse_html(text), BUBBLE_MAX - 2 * PAD)
            bw = max(line_w(ln) for ln in lines) + 2 * PAD
            if buttons:
                bw = BUBBLE_MAX
            bh = len(lines) * LINE_H + 2 * PAD - 4 * S
            x0 = 10 * S if kind == "bot" else W - 10 * S - bw
            fill = BOT_BUBBLE if kind == "bot" else USER_BUBBLE
            d.rounded_rectangle([x0, y, x0 + bw, y + bh], radius=14 * S, fill=fill)
            ty = y + PAD - 2 * S
            for ln in lines:
                draw_runs(img, d, x0 + PAD, ty, ln)
                ty += LINE_H
            y += bh + 4 * S

            for row in buttons:
                gap = 4 * S
                cell = (bw - gap * (len(row) - 1)) / len(row)
                for i, label in enumerate(row):
                    bx = x0 + i * (cell + gap)
                    d.rounded_rectangle([bx, y, bx + cell, y + 40 * S], radius=10 * S, fill=BUTTON)
                    runs = parse_html(html.escape(label))
                    lw = line_w(runs)
                    draw_runs(img, d, int(bx + (cell - lw) / 2), y + 10 * S, runs, color=(255, 255, 255))
                y += 44 * S
            y += 4 * S + (4 * S if buttons else 0)

        img.save(path, optimize=True)
        print("saved", path.relative_to(ROOT))


# ---------- сценарий ----------


def buttons_of(method) -> list[list[str]]:
    markup = getattr(method, "reply_markup", None)
    if not markup:
        return []
    return [[b.text for b in row] for row in markup.inline_keyboard]


async def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    db = Database(":memory:")
    await db.connect()
    config = Config(bot_token="x", provider="liqpay", admin_ids=(1000,), channel_id=-100123)
    provider = LiqPayProvider("sandbox_pub", "sandbox_priv", http=None, server_url="https://example.com/w")
    bot, session = make_bot()
    dp = Dispatcher(db=db, config=config, provider=provider)
    dp.include_router(build_router())

    async def step(update) -> list:
        before = len(session.requests)
        await dp.feed_update(bot, update)
        return [
            m
            for m in session.requests[before:]
            if type(m).__name__ in ("SendMessage", "EditMessageText") and getattr(m, "chat_id", 42) in (42, None)
        ]

    # 1. Старт и каталог
    chat = Chat("Pay Demo Bot")
    chat.user("/start")
    for m in await step(text_update("/start")):
        chat.bot(m.text, buttons_of(m))
    for m in await step(callback_update("catalog")):
        chat.bot(m.text, buttons_of(m))
    chat.render(OUT / "01-start.png")

    # 2. Карточка товара и оплата
    chat = Chat("Pay Demo Bot")
    (card,) = await step(callback_update("product:club30"))
    chat.bot(card.text, buttons_of(card))
    (invoice,) = await step(callback_update("buy:club30"))
    chat.bot(invoice.text, buttons_of(invoice))
    chat.note("покупець оплачує на сторінці LiqPay")
    chat.render(OUT / "02-payment.png")

    # 3. Доступ после оплаты (как после webhook от LiqPay) и напоминание
    async with db.conn.execute("SELECT id FROM orders ORDER BY rowid DESC LIMIT 1") as cur:
        (order_id,) = await cur.fetchone()
    before = len(session.requests)
    await complete_order(bot, db, config, order_id)
    new = session.requests[before:]
    chat = Chat("Pay Demo Bot")
    for m in new:
        if type(m).__name__ == "SendMessage" and m.chat_id == 42:
            chat.bot(m.text, buttons_of(m))
    admin_msgs = [m for m in new if type(m).__name__ == "SendMessage" and m.chat_id == 1000]

    sub = await db.get_subscription(42, -100123)
    chat.note("за добу до кінця підписки")
    before = len(session.requests)
    await process_subscriptions(bot, db, now=sub.expires_at - DAY // 2)
    for m in session.requests[before:]:
        chat.bot(m.text, buttons_of(m))
    chat.render(OUT / "03-access.png")

    # 4. Админ: уведомление и статистика
    chat = Chat("Pay Demo Bot", "бот · чат адміністратора")
    for m in admin_msgs:
        chat.bot(m.text, buttons_of(m))
    o2 = await db.create_order(43, "guide", 14900, "UAH", "liqpay")
    await complete_order(bot, db, replace(config, admin_ids=()), o2.id)
    chat.user("/stats")
    before = len(session.requests)
    await dp.feed_update(bot, text_update("/stats", user_id=1000))
    for m in session.requests[before:]:
        chat.bot(m.text, buttons_of(m))
    chat.render(OUT / "04-admin.png")

    await db.close()


if __name__ == "__main__":
    asyncio.run(main())

"""Подменная сессия aiogram: бот «разговаривает» с ней вместо Telegram.

Позволяет прогнать настоящие хендлеры через Dispatcher и посмотреть,
что бот отправил бы пользователю.
"""

from __future__ import annotations

import datetime as dt
import itertools
from typing import Any

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.base import BaseSession
from aiogram.enums import ParseMode
from aiogram.methods import TelegramMethod
from aiogram.types import (
    CallbackQuery,
    Chat,
    ChatFullInfo,
    ChatInviteLink,
    Message,
    PreCheckoutQuery,
    SuccessfulPayment,
    Update,
    User,
)

BOT_USER = User(id=1, is_bot=True, first_name="Pay Demo", username="pay_demo_bot")
_ids = itertools.count(100)


class RecordingSession(BaseSession):
    def __init__(self) -> None:
        super().__init__()
        self.requests: list[TelegramMethod[Any]] = []

    async def make_request(self, bot: Bot, method: TelegramMethod[Any], timeout: int | None = None) -> Any:
        self.requests.append(method)
        name = type(method).__name__
        if name == "GetMe":
            return BOT_USER
        if name == "GetChat":
            return ChatFullInfo(
                id=method.chat_id,
                type="private",
                first_name="Іван",
                last_name="Петренко",
                username="ivan_p",
                accent_color_id=0,
                max_reaction_count=0,
                accepted_gift_types={
                    "unlimited_gifts": True,
                    "limited_gifts": True,
                    "unique_gifts": True,
                    "premium_subscription": True,
                    "gifts_from_channels": True,
                },
            )
        if name == "CreateChatInviteLink":
            return ChatInviteLink(
                invite_link="https://t.me/+AbCdEf123",
                creator=BOT_USER,
                creates_join_request=False,
                is_primary=False,
                is_revoked=False,
                member_limit=1,
            )
        if name in (
            "SendMessage",
            "EditMessageText",
            "SendDocument",
            "SendInvoice",
            "EditMessageReplyMarkup",
        ):
            return Message(
                message_id=next(_ids),
                date=dt.datetime.now(),
                chat=Chat(id=getattr(method, "chat_id", None) or 42, type="private"),
                text=getattr(method, "text", None),
            )
        return True

    async def stream_content(self, *args: Any, **kwargs: Any):  # pragma: no cover
        raise NotImplementedError

    async def close(self) -> None:
        pass

    def sent(self, *names: str) -> list[TelegramMethod[Any]]:
        return [m for m in self.requests if type(m).__name__ in names]


def make_bot() -> tuple[Bot, RecordingSession]:
    session = RecordingSession()
    bot = Bot("42:TEST", session=session, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    return bot, session


def user(user_id: int = 42) -> User:
    return User(id=user_id, is_bot=False, first_name="Іван", last_name="Петренко", username="ivan_p")


def text_update(text: str, user_id: int = 42) -> Update:
    return Update(
        update_id=next(_ids),
        message=Message(
            message_id=next(_ids),
            date=dt.datetime.now(),
            chat=Chat(id=user_id, type="private"),
            from_user=user(user_id),
            text=text,
        ),
    )


def callback_update(data: str, user_id: int = 42) -> Update:
    return Update(
        update_id=next(_ids),
        callback_query=CallbackQuery(
            id=str(next(_ids)),
            from_user=user(user_id),
            chat_instance="ci",
            data=data,
            message=Message(
                message_id=next(_ids),
                date=dt.datetime.now(),
                chat=Chat(id=user_id, type="private"),
                from_user=BOT_USER,
                text="…",
            ),
        ),
    )


def pre_checkout_update(payload: str, amount: int, user_id: int = 42) -> Update:
    return Update(
        update_id=next(_ids),
        pre_checkout_query=PreCheckoutQuery(
            id=str(next(_ids)),
            from_user=user(user_id),
            currency="XTR",
            total_amount=amount,
            invoice_payload=payload,
        ),
    )


def successful_payment_update(payload: str, amount: int, user_id: int = 42) -> Update:
    return Update(
        update_id=next(_ids),
        message=Message(
            message_id=next(_ids),
            date=dt.datetime.now(),
            chat=Chat(id=user_id, type="private"),
            from_user=user(user_id),
            successful_payment=SuccessfulPayment(
                currency="XTR",
                total_amount=amount,
                invoice_payload=payload,
                telegram_payment_charge_id="tg_charge_1",
                provider_payment_charge_id="",
            ),
        ),
    )

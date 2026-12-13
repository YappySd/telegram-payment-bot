from dataclasses import replace

from bot.db import DAY
from bot.services.access import DEMO_CHANNEL_ID, process_subscriptions
from bot.services.checkout import complete_order


async def test_channel_access_granted_once(bot, db, config):
    order = await db.create_order(42, "club30", 29900, "UAH", "liqpay")

    assert await complete_order(bot, db, config, order.id) is True
    assert await complete_order(bot, db, config, order.id) is False  # дубль уведомления

    links = bot.called("create_chat_invite_link")
    assert len(links) == 1
    assert links[0]["member_limit"] == 1 and links[0]["chat_id"] == -100123

    to_user = [m for m in bot.called("send_message") if m["chat_id"] == 42]
    assert len(to_user) == 1
    assert to_user[0]["reply_markup"].inline_keyboard[0][0].url == "https://t.me/+test-invite"

    to_admin = [m for m in bot.called("send_message") if m["chat_id"] == 1000]
    assert len(to_admin) == 1 and "299.00 грн" in to_admin[0]["text"]

    sub = await db.get_subscription(42, -100123)
    assert sub.active


async def test_file_product_sends_document(bot, db, config):
    order = await db.create_order(42, "guide", 14900, "UAH", "demo")
    await complete_order(bot, db, config, order.id)
    docs = bot.called("send_document")
    assert len(docs) == 1 and docs[0]["chat_id"] == 42


async def test_demo_without_channel_still_records_subscription(bot, db, config):
    config = replace(config, channel_id=None)
    order = await db.create_order(42, "club90", 74900, "UAH", "demo")
    await complete_order(bot, db, config, order.id)
    assert bot.called("create_chat_invite_link") == []
    assert (await db.get_subscription(42, DEMO_CHANNEL_ID)).active


async def test_expired_user_is_removed_from_channel(bot, db):
    expires_at = await db.extend_subscription(42, -100123, days=30)

    reminded, removed = await process_subscriptions(bot, db, now=expires_at - 3600)
    assert (reminded, removed) == (1, 0)

    reminded, removed = await process_subscriptions(bot, db, now=expires_at + 1)
    assert (reminded, removed) == (0, 1)
    assert bot.called("ban_chat_member") == [{"chat_id": -100123, "user_id": 42}]
    assert not (await db.get_subscription(42, -100123)).active

    # повторный проход никого не трогает
    assert await process_subscriptions(bot, db, now=expires_at + DAY) == (0, 0)

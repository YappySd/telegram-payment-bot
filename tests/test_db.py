from bot.db import DAY, OrderStatus


async def test_mark_paid_only_once(db):
    order = await db.create_order(1, "club30", 29900, "UAH", "demo")
    assert order.status == OrderStatus.PENDING

    assert await db.mark_paid(order.id) is True
    assert await db.mark_paid(order.id) is False  # повторное уведомление ничего не меняет
    assert (await db.get_order(order.id)).status == OrderStatus.PAID


async def test_cancelled_order_cannot_be_paid(db):
    order = await db.create_order(1, "club30", 29900, "UAH", "demo")
    await db.set_status(order.id, OrderStatus.CANCELLED)
    assert await db.mark_paid(order.id) is False


async def test_subscription_extends_from_current_end(db):
    first = await db.extend_subscription(1, -100, days=30)
    second = await db.extend_subscription(1, -100, days=30)
    assert second - first == 30 * DAY  # продление добавляется к оставшемуся сроку


async def test_expired_and_reminders(db):
    expires_at = await db.extend_subscription(1, -100, days=1)
    assert await db.expired_subscriptions(now=expires_at - 10) == []
    assert len(await db.subscriptions_to_remind(now=expires_at - 3600)) == 1
    assert len(await db.expired_subscriptions(now=expires_at + 1)) == 1


async def test_stats(db):
    a = await db.create_order(1, "club30", 29900, "UAH", "demo")
    await db.create_order(2, "guide", 14900, "UAH", "demo")
    await db.mark_paid(a.id)
    stats = await db.stats()
    assert stats["paid"] == 1 and stats["revenue"] == 29900 and stats["pending"] == 1

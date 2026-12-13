"""Хранилище заказов и подписок на SQLite (aiosqlite)."""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    id           TEXT PRIMARY KEY,
    user_id      INTEGER NOT NULL,
    product_id   TEXT    NOT NULL,
    amount       INTEGER NOT NULL,
    currency     TEXT    NOT NULL,
    provider     TEXT    NOT NULL,
    provider_ref TEXT,
    status       TEXT    NOT NULL,
    created_at   INTEGER NOT NULL,
    paid_at      INTEGER
);
CREATE INDEX IF NOT EXISTS idx_orders_provider_ref ON orders(provider_ref);

CREATE TABLE IF NOT EXISTS subscriptions (
    user_id    INTEGER NOT NULL,
    channel_id INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    active     INTEGER NOT NULL DEFAULT 1,
    reminded   INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, channel_id)
);
"""

DAY = 86_400


class OrderStatus(StrEnum):
    PENDING = "pending"
    PAID = "paid"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class Order:
    id: str
    user_id: int
    product_id: str
    amount: int
    currency: str
    provider: str
    provider_ref: str | None
    status: OrderStatus
    created_at: int
    paid_at: int | None


@dataclass(frozen=True)
class Subscription:
    user_id: int
    channel_id: int
    expires_at: int
    active: bool
    reminded: bool


def _now() -> int:
    return int(time.time())


class Database:
    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        self._conn: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(self.path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.executescript(SCHEMA)
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn:
            await self._conn.close()

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database.connect() не вызван")
        return self._conn

    # ---------- заказы ----------

    async def create_order(
        self, user_id: int, product_id: str, amount: int, currency: str, provider: str
    ) -> Order:
        order_id = secrets.token_hex(6)
        await self.conn.execute(
            "INSERT INTO orders (id, user_id, product_id, amount, currency, provider, status, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (order_id, user_id, product_id, amount, currency, provider, OrderStatus.PENDING, _now()),
        )
        await self.conn.commit()
        order = await self.get_order(order_id)
        assert order is not None
        return order

    async def set_provider_ref(self, order_id: str, provider_ref: str) -> None:
        await self.conn.execute("UPDATE orders SET provider_ref = ? WHERE id = ?", (provider_ref, order_id))
        await self.conn.commit()

    async def get_order(self, order_id: str) -> Order | None:
        async with self.conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)) as cur:
            row = await cur.fetchone()
        return _order(row) if row else None

    async def get_order_by_ref(self, provider_ref: str) -> Order | None:
        async with self.conn.execute("SELECT * FROM orders WHERE provider_ref = ?", (provider_ref,)) as cur:
            row = await cur.fetchone()
        return _order(row) if row else None

    async def mark_paid(self, order_id: str) -> bool:
        """Переводит заказ в «оплачен». True — только для первого вызова.

        Платёжки часто присылают уведомление несколько раз, а пользователь
        ещё и жмёт «Проверить оплату». Условие status = 'pending' в одном
        UPDATE гарантирует, что доступ будет выдан ровно один раз.
        """
        cur = await self.conn.execute(
            "UPDATE orders SET status = ?, paid_at = ? WHERE id = ? AND status = ?",
            (OrderStatus.PAID, _now(), order_id, OrderStatus.PENDING),
        )
        await self.conn.commit()
        return cur.rowcount == 1

    async def set_status(self, order_id: str, status: OrderStatus) -> bool:
        cur = await self.conn.execute(
            "UPDATE orders SET status = ? WHERE id = ? AND status = ?",
            (status, order_id, OrderStatus.PENDING),
        )
        await self.conn.commit()
        return cur.rowcount == 1

    async def stats(self) -> dict[str, int]:
        async with self.conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(amount), 0), COUNT(DISTINCT user_id)"
            " FROM orders WHERE status = ? AND currency = 'UAH'",
            (OrderStatus.PAID,),
        ) as cur:
            paid, revenue, buyers = await cur.fetchone()
        async with self.conn.execute(
            "SELECT COUNT(*) FROM orders WHERE status = ?", (OrderStatus.PENDING,)
        ) as cur:
            (pending,) = await cur.fetchone()
        async with self.conn.execute("SELECT COUNT(*) FROM subscriptions WHERE active = 1") as cur:
            (active_subs,) = await cur.fetchone()
        return {
            "paid": paid,
            "revenue": revenue,
            "buyers": buyers,
            "pending": pending,
            "active_subs": active_subs,
        }

    # ---------- подписки ----------

    async def extend_subscription(self, user_id: int, channel_id: int, days: int) -> int:
        """Продлевает подписку: от текущей даты окончания, если она ещё действует."""
        sub = await self.get_subscription(user_id, channel_id)
        start = max(_now(), sub.expires_at) if sub and sub.active else _now()
        expires_at = start + days * DAY
        await self.conn.execute(
            "INSERT INTO subscriptions (user_id, channel_id, expires_at, active, reminded)"
            " VALUES (?, ?, ?, 1, 0)"
            " ON CONFLICT(user_id, channel_id) DO UPDATE SET"
            " expires_at = excluded.expires_at, active = 1, reminded = 0",
            (user_id, channel_id, expires_at),
        )
        await self.conn.commit()
        return expires_at

    async def get_subscription(self, user_id: int, channel_id: int) -> Subscription | None:
        async with self.conn.execute(
            "SELECT * FROM subscriptions WHERE user_id = ? AND channel_id = ?",
            (user_id, channel_id),
        ) as cur:
            row = await cur.fetchone()
        return _sub(row) if row else None

    async def user_subscriptions(self, user_id: int) -> list[Subscription]:
        async with self.conn.execute(
            "SELECT * FROM subscriptions WHERE user_id = ? AND active = 1", (user_id,)
        ) as cur:
            rows = await cur.fetchall()
        return [_sub(r) for r in rows]

    async def expired_subscriptions(self, now: int | None = None) -> list[Subscription]:
        async with self.conn.execute(
            "SELECT * FROM subscriptions WHERE active = 1 AND expires_at <= ?",
            (now or _now(),),
        ) as cur:
            rows = await cur.fetchall()
        return [_sub(r) for r in rows]

    async def subscriptions_to_remind(self, within: int = DAY, now: int | None = None) -> list[Subscription]:
        now = now or _now()
        async with self.conn.execute(
            "SELECT * FROM subscriptions WHERE active = 1 AND reminded = 0"
            " AND expires_at > ? AND expires_at <= ?",
            (now, now + within),
        ) as cur:
            rows = await cur.fetchall()
        return [_sub(r) for r in rows]

    async def mark_reminded(self, user_id: int, channel_id: int) -> None:
        await self.conn.execute(
            "UPDATE subscriptions SET reminded = 1 WHERE user_id = ? AND channel_id = ?",
            (user_id, channel_id),
        )
        await self.conn.commit()

    async def deactivate(self, user_id: int, channel_id: int) -> None:
        await self.conn.execute(
            "UPDATE subscriptions SET active = 0 WHERE user_id = ? AND channel_id = ?",
            (user_id, channel_id),
        )
        await self.conn.commit()


def _order(row: aiosqlite.Row) -> Order:
    return Order(
        id=row["id"],
        user_id=row["user_id"],
        product_id=row["product_id"],
        amount=row["amount"],
        currency=row["currency"],
        provider=row["provider"],
        provider_ref=row["provider_ref"],
        status=OrderStatus(row["status"]),
        created_at=row["created_at"],
        paid_at=row["paid_at"],
    )


def _sub(row: aiosqlite.Row) -> Subscription:
    return Subscription(
        user_id=row["user_id"],
        channel_id=row["channel_id"],
        expires_at=row["expires_at"],
        active=bool(row["active"]),
        reminded=bool(row["reminded"]),
    )

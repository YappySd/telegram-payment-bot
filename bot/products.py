"""Каталог товаров. В реальном проекте его можно вынести в БД или админку."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

ASSETS = Path(__file__).resolve().parent.parent / "assets"


@dataclass(frozen=True)
class Product:
    id: str
    title: str
    description: str
    price: int  # в копейках, чтобы не было ошибок округления float
    stars_price: int  # цена в Telegram Stars
    kind: Literal["channel", "file"]
    duration_days: int | None = None  # для подписки на канал
    file_path: Path | None = None  # для цифрового файла

    @property
    def price_uah(self) -> str:
        hryvnias, kopecks = divmod(self.price, 100)
        return f"{hryvnias}.{kopecks:02d}" if kopecks else str(hryvnias)


PRODUCTS: dict[str, Product] = {
    p.id: p
    for p in (
        Product(
            id="club30",
            title="Закритий клуб · 30 днів",
            description="Доступ до закритого каналу з матеріалами та розборами. "
            "Посилання одноразове, після закінчення терміну доступ закривається автоматично.",
            price=29900,
            stars_price=150,
            kind="channel",
            duration_days=30,
        ),
        Product(
            id="club90",
            title="Закритий клуб · 90 днів",
            description="Те саме, що й на місяць, але на три місяці та вигідніше.",
            price=74900,
            stars_price=375,
            kind="channel",
            duration_days=90,
        ),
        Product(
            id="guide",
            title="PDF-гайд «Старт у Python»",
            description="Файл надсилається в чат одразу після оплати.",
            price=14900,
            stars_price=75,
            kind="file",
            file_path=ASSETS / "guide.pdf",
        ),
    )
}


def get_product(product_id: str) -> Product | None:
    return PRODUCTS.get(product_id)

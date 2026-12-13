from aiogram import Router

from bot.handlers import admin, menu, payment


def build_router() -> Router:
    router = Router()
    router.include_routers(menu.build(), payment.build(), admin.build())
    return router

"""Telegram bot entrypoint."""

import asyncio
import logging

from aiogram import Bot, Dispatcher

from app.config import settings
from app.core.logging import setup_logging
from app.telegram.handlers.commands import router as commands_router

logging.basicConfig(level=logging.INFO)


async def main():
    setup_logging()

    if not settings.telegram_bot_token:
        raise SystemExit("TELEGRAM_BOT_TOKEN не задан в .env")

    bot = Bot(token=settings.telegram_bot_token)
    dp = Dispatcher()
    dp.include_router(commands_router)

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

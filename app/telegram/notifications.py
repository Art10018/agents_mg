"""Telegram notifications."""

from uuid import UUID

import structlog
from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import User

logger = structlog.get_logger(__name__)


async def notify_user(
    user_id: UUID,
    text: str,
    session: AsyncSession,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> bool:
    if not settings.telegram_bot_token:
        return False

    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user or not user.telegram_id:
        return False

    try:
        async with Bot(token=settings.telegram_bot_token) as bot:
            await bot.send_message(
                chat_id=user.telegram_id,
                text=text[:4096],
                reply_markup=reply_markup,
            )
        return True
    except Exception as e:
        logger.error("telegram_notify_failed", user_id=str(user_id), error=str(e))
        return False


async def broadcast_to_all(text: str, session: AsyncSession) -> int:
    result = await session.execute(select(User).where(User.is_active == True, User.telegram_id.isnot(None)))  # noqa: E712
    users = result.scalars().all()
    sent = 0
    for user in users:
        if await notify_user(user.id, text, session):
            sent += 1
    return sent

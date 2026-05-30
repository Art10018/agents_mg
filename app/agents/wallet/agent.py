"""Wallet Agent — только факты: что есть и сколько стоит. Без решений."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.wallet_service import WalletService


class WalletAgent:
    """
    Отвечает на: «что у меня есть и сколько это стоит» + «что можно купить за TON».
    Не принимает инвестиционных решений.
    """

    def __init__(self, session: AsyncSession):
        self.service = WalletService(session)

    async def snapshot(self, user_id: UUID | None = None, ton_address: str | None = None) -> dict:
        return await self.service.get_wallet_snapshot(user_id=user_id, ton_address=ton_address)

"""User service."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User

CASH_SYMBOL = "USD"


class UserService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_or_create_by_telegram(
        self, telegram_id: int, username: str | None = None
    ) -> User:
        result = await self.session.execute(
            select(User).where(User.telegram_id == telegram_id)
        )
        user = result.scalar_one_or_none()
        if user:
            return user

        user = User(
            telegram_id=telegram_id,
            username=username,
            risk_profile={"max_position_pct": 10, "max_risk_score": 55},
        )
        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)
        return user

    async def get_by_id(self, user_id: UUID) -> User | None:
        result = await self.session.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def list_active_users(self) -> list[User]:
        result = await self.session.execute(select(User).where(User.is_active == True))  # noqa: E712
        return list(result.scalars().all())

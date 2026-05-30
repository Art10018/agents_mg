"""Seed default watchlist assets (Telegram Wallet universe)."""

from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.market_universe import SEED_ASSETS
from app.models import Asset

DEFAULT_ASSETS = SEED_ASSETS


async def seed_default_assets(session: AsyncSession) -> int:
    created = 0
    for spec in DEFAULT_ASSETS:
        result = await session.execute(
            select(Asset).where(Asset.symbol == spec["symbol"], Asset.asset_type == spec["asset_type"])
        )
        if result.scalar_one_or_none():
            continue
        session.add(Asset(id=uuid4(), **spec))
        created += 1
    if created:
        await session.commit()
    return created

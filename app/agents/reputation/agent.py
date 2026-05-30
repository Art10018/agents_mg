"""Reputation agent — source accuracy scoring."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Source, SourceScore


class ReputationAgent:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_rankings(self, window_days: int = 30) -> list[dict]:
        result = await self.session.execute(
            select(SourceScore, Source)
            .join(Source, Source.id == SourceScore.source_id)
            .where(SourceScore.window_days == window_days)
            .order_by(SourceScore.reliability_score.desc())
            .limit(20)
        )
        return [
            {
                "source_id": str(src.id),
                "name": src.name,
                "source_type": src.source_type,
                "accuracy": float(score.accuracy_score),
                "reliability": float(score.reliability_score),
                "sample_size": score.sample_size,
            }
            for score, src in result.all()
        ]

    async def update_scores(self) -> int:
        """Placeholder — пересчёт при наличии predictions."""
        return 0

"""Learning — outcome resolution after closed positions."""

from datetime import datetime
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import RecommendationStatus
from app.memory.store import MemoryStore
from app.models import Lesson, Recommendation
from app.providers.deepseek.client import DeepSeekClient


class OutcomeResolver:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.deepseek = DeepSeekClient()
        self.memory = MemoryStore(session)

    async def resolve_pending(self) -> int:
        """Post-analysis for recently closed recommendations without lessons."""
        result = await self.session.execute(
            select(Recommendation).where(
                Recommendation.status.in_([
                    RecommendationStatus.CLOSED_WIN.value,
                    RecommendationStatus.CLOSED_LOSS.value,
                    RecommendationStatus.CLOSED_NEUTRAL.value,
                ]),
                Recommendation.outcome_resolved_at.isnot(None),
            )
        )
        count = 0
        for rec in result.scalars().all():
            existing = await self.session.execute(
                select(Lesson).where(Lesson.recommendation_id == rec.id)
            )
            if existing.scalar_one_or_none():
                continue
            await self._create_lesson(rec)
            count += 1
        return count

    async def _create_lesson(self, rec: Recommendation) -> None:
        prompt = (
            f"Predicted: {rec.investment_thesis}\n"
            f"Outcome: PnL {rec.realized_pnl} ({rec.realized_pnl_pct}%)\n"
            "Answer JSON: what_was_predicted, what_happened, signals_that_worked[], "
            "signals_that_failed[], suggested_changes[]"
        )
        try:
            text = await self.deepseek.chat(
                "You are a post-trade analyst. JSON only.",
                prompt,
                json_mode=True,
            )
            import json
            data = json.loads(text)
        except Exception:
            data = {
                "what_was_predicted": rec.investment_thesis or "",
                "what_happened": f"PnL: {rec.realized_pnl}",
                "signals_that_worked": [],
                "signals_that_failed": [],
                "suggested_changes": [],
            }

        outcome = "success" if (rec.realized_pnl or 0) > 0 else "failure" if (rec.realized_pnl or 0) < 0 else "mixed"
        lesson = Lesson(
            id=uuid4(),
            recommendation_id=rec.id,
            asset_id=rec.asset_id,
            what_was_predicted=data.get("what_was_predicted", ""),
            what_happened=data.get("what_happened", ""),
            signals_that_worked=data.get("signals_that_worked", []),
            signals_that_failed=data.get("signals_that_failed", []),
            suggested_changes=data.get("suggested_changes", []),
            outcome_classification=outcome,
            profit_loss=rec.realized_pnl,
            profit_loss_pct=rec.realized_pnl_pct,
            full_analysis=str(data),
        )
        self.session.add(lesson)
        await self.session.commit()

        await self.memory.store(
            content=f"{data.get('what_happened', '')} {data.get('suggested_changes', '')}",
            entry_type="lesson",
            title=f"Lesson {rec.id}",
            asset_id=rec.asset_id,
            recommendation_id=rec.id,
        )

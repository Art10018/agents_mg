"""Recommendation service."""

from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import RecommendationAction, RecommendationStatus, RiskDecision
from app.models import Asset, Recommendation
from app.services.portfolio_service import PortfolioService


class RecommendationService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.portfolio = PortfolioService(session)

    async def list_pending(self, user_id: UUID) -> list[Recommendation]:
        result = await self.session.execute(
            select(Recommendation)
            .where(
                Recommendation.user_id == user_id,
                Recommendation.status == RecommendationStatus.PENDING_APPROVAL.value,
            )
            .order_by(Recommendation.created_at.desc())
        )
        return list(result.scalars().all())

    async def get_by_id(self, rec_id: UUID) -> Recommendation | None:
        return await self.session.get(Recommendation, rec_id)

    async def approve(self, rec_id: UUID, user_id: UUID) -> dict:
        rec = await self.get_by_id(rec_id)
        if not rec:
            raise ValueError("Рекомендация не найдена")
        if rec.user_id and rec.user_id != user_id:
            raise ValueError("Нет доступа")
        if rec.status != RecommendationStatus.PENDING_APPROVAL.value:
            raise ValueError(f"Статус: {rec.status}")
        if rec.expires_at and rec.expires_at < datetime.utcnow():
            rec.status = RecommendationStatus.EXPIRED.value
            await self.session.commit()
            raise ValueError("Рекомендация истекла")

        rec.status = RecommendationStatus.APPROVED.value
        await self.session.commit()

        action = (rec.action or "").lower()
        if action in ("sell", "reduce"):
            result = await self.portfolio.execute_sell_from_recommendation(user_id, rec)
            return {
                "recommendation_id": str(rec.id),
                "symbol": result["symbol"],
                "quantity": result["quantity"],
                "entry_price": result["exit_price"],
                "stop_loss": None,
                "pnl": result["pnl"],
                "action": action,
            }

        position = await self.portfolio.execute_buy_from_recommendation(user_id, rec)
        asset = await self.session.get(Asset, position.asset_id)

        return {
            "recommendation_id": str(rec.id),
            "position_id": str(position.id),
            "symbol": asset.symbol if asset else "?",
            "quantity": float(position.quantity),
            "entry_price": float(position.avg_entry_price),
            "stop_loss": float(position.stop_loss) if position.stop_loss else None,
        }

    async def reject(self, rec_id: UUID, user_id: UUID, reason: str | None = None) -> None:
        rec = await self.get_by_id(rec_id)
        if not rec:
            raise ValueError("Рекомендация не найдена")
        rec.status = RecommendationStatus.REJECTED.value
        rec.outcome_notes = reason or "Отклонено пользователем"
        await self.session.commit()

    async def save_from_cycle(
        self,
        user_id: UUID | None,
        run_id: UUID,
        draft: dict,
        risk: dict,
        asset_id: UUID | None = None,
    ) -> Recommendation:
        gate = risk.get("gate_result", {})
        passed = gate.get("passed", False)

        if not passed:
            status = RecommendationStatus.NO_ACTION.value
            action = RecommendationAction.NO_ACTION.value
        elif risk.get("decision") == RiskDecision.VETOED.value:
            status = RecommendationStatus.VETOED.value
            action = draft.get("action", RecommendationAction.NO_ACTION.value)
        else:
            status = RecommendationStatus.PENDING_APPROVAL.value
            action = draft.get("action", RecommendationAction.WATCH.value)

        rec = Recommendation(
            id=uuid4(),
            user_id=user_id,
            asset_id=asset_id,
            run_id=run_id,
            daily_verdict=gate.get("verdict"),
            action=action,
            no_action_reason=gate.get("no_action_reason") or draft.get("no_action_reason"),
            bull_case=draft.get("bull_case", {}),
            base_case=draft.get("base_case", {}),
            bear_case=draft.get("bear_case", {}),
            investment_thesis=draft.get("investment_thesis"),
            confidence_score=draft.get("confidence_score"),
            risk_score=draft.get("risk_score"),
            evidence_quality_score=draft.get("evidence_quality_score"),
            risk_reward_ratio=Decimal(str(draft.get("risk_reward_ratio", 0))),
            suggested_size_pct=Decimal(str(draft.get("suggested_size_pct", 5))),
            evidence=draft.get("evidence", {}),
            reasoning_summary=draft.get("reasoning_summary"),
            risk_decision=risk.get("decision"),
            risk_modifications=risk.get("modifications"),
            risk_veto_reason=risk.get("veto_reason"),
            status=status,
            expires_at=datetime.utcnow() + timedelta(days=7),
        )
        self.session.add(rec)
        await self.session.commit()
        await self.session.refresh(rec)
        return rec

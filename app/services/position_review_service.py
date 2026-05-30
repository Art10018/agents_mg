"""Ежедневная проверка открытых позиций — держать / продать / сократить."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.portfolio_service import PortfolioService


class PositionReviewService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.portfolio = PortfolioService(session)

    async def review(self, user_id: UUID, quant: dict | None = None) -> dict:
        summary = await self.portfolio.get_summary(user_id)
        positions = summary.get("positions", [])
        by_symbol = (quant or {}).get("by_symbol", {})

        reviews: list[dict] = []
        for p in positions:
            sym = p["symbol"]
            signal = by_symbol.get(sym) or by_symbol.get(sym.upper()) or {}
            trend = signal.get("trend", "neutral")
            pnl_pct = p["unrealized_pnl_pct"]
            action, reason = self._decide(trend, pnl_pct, p)

            reviews.append({
                "symbol": sym,
                "quantity": p["quantity"],
                "entry_price": p["avg_entry_price"],
                "current_price": p["current_price"],
                "unrealized_pnl_pct": pnl_pct,
                "unrealized_pnl": p["unrealized_pnl"],
                "trend": trend,
                "action": action,
                "reason": reason,
            })

        needs_attention = [r for r in reviews if r["action"] in ("sell", "reduce")]

        return {
            "total_value": summary["total_value"],
            "cash_balance": summary["cash_balance"],
            "unrealized_pnl": summary["unrealized_pnl"],
            "positions": reviews,
            "needs_attention": needs_attention,
        }

    def _decide(self, trend: str, pnl_pct: float, position: dict) -> tuple[str, str]:
        stop = position.get("stop_loss")
        current = position.get("current_price")

        if stop and current and current <= stop * 1.02:
            return "sell", "Цена у stop-loss — лучше зафиксировать"

        if trend == "bearish" and pnl_pct >= 8:
            return "sell", f"Тренд медвежий, профит +{pnl_pct:.1f}% — рассмотреть выход"
        if trend == "bearish" and pnl_pct <= -7:
            return "sell", f"Тренд медвежий, убыток {pnl_pct:.1f}% — ограничить потери"
        if trend == "bearish" and pnl_pct > 0:
            return "reduce", f"Тренд слабеет, небольшой профит +{pnl_pct:.1f}% — можно частично зафиксировать"
        if trend == "bullish" and pnl_pct >= 15:
            return "reduce", f"Сильный рост +{pnl_pct:.1f}% — частичная фиксация прибыли"
        if trend == "bullish":
            return "hold", "Тренд позитивный — держать"
        if trend == "neutral":
            return "hold", "Без явного сигнала — держать"
        return "hold", "Держать, следить за новостями"

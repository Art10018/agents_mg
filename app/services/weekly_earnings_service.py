"""Weekly earnings report — full aggregation."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import RecommendationStatus
from app.models import AgentRunLog, Recommendation, WeeklyEarningsReport
from app.services.portfolio_service import PortfolioService


class WeeklyEarningsService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.portfolio = PortfolioService(session)

    async def get_latest_report(self, user_id: UUID) -> dict | None:
        result = await self.session.execute(
            select(WeeklyEarningsReport)
            .where(WeeklyEarningsReport.user_id == user_id)
            .order_by(WeeklyEarningsReport.week_end.desc())
            .limit(1)
        )
        report = result.scalar_one_or_none()
        return self._to_dict(report) if report else None

    async def get_report_history(self, user_id: UUID, limit: int = 12) -> list[dict]:
        result = await self.session.execute(
            select(WeeklyEarningsReport)
            .where(WeeklyEarningsReport.user_id == user_id)
            .order_by(WeeklyEarningsReport.week_end.desc())
            .limit(limit)
        )
        return [self._to_dict(r) for r in result.scalars()]

    async def generate_weekly_report(
        self,
        user_id: UUID,
        week_start: date | None = None,
        week_end: date | None = None,
    ) -> WeeklyEarningsReport:
        if week_end is None:
            week_end = date.today()
        if week_start is None:
            week_start = week_end - timedelta(days=6)

        await self.portfolio.update_prices_for_user(user_id)
        summary_end = await self.portfolio.get_summary(user_id)
        portfolio_end = Decimal(str(summary_end["total_value"]))

        prev_report = await self.get_latest_report(user_id)
        portfolio_start = Decimal(str(prev_report["portfolio_end"])) if prev_report else portfolio_end

        week_start_dt = datetime.combine(week_start, datetime.min.time())
        week_end_dt = datetime.combine(week_end, datetime.max.time())

        closed_q = await self.session.execute(
            select(Recommendation).where(
                Recommendation.user_id == user_id,
                Recommendation.outcome_resolved_at >= week_start_dt,
                Recommendation.outcome_resolved_at <= week_end_dt,
                Recommendation.realized_pnl.isnot(None),
            )
        )
        closed_recs = list(closed_q.scalars().all())
        realized_pnl = sum((r.realized_pnl or Decimal("0") for r in closed_recs), start=Decimal("0"))
        trades_won = sum(1 for r in closed_recs if r.status == RecommendationStatus.CLOSED_WIN.value)
        trades_lost = sum(1 for r in closed_recs if r.status == RecommendationStatus.CLOSED_LOSS.value)
        trades_closed = len(closed_recs)

        unrealized_now = Decimal(str(summary_end["unrealized_pnl"]))
        prev_unrealized = Decimal("0")
        if prev_report:
            prev_unrealized = Decimal(str(prev_report.get("unrealized_pnl_change", 0)))
        unrealized_change = unrealized_now - prev_unrealized

        total_pnl = realized_pnl + unrealized_change
        total_pnl_pct = (total_pnl / portfolio_start * 100) if portfolio_start else Decimal("0")

        prev_pnl = Decimal(str(prev_report["total_pnl"])) if prev_report else None
        prev_pct = Decimal(str(prev_report["total_pnl_pct"])) if prev_report else None

        runs_q = await self.session.execute(
            select(func.count()).select_from(AgentRunLog).where(
                AgentRunLog.started_at >= week_start_dt,
                AgentRunLog.started_at <= week_end_dt,
            )
        )
        analysis_cycles = runs_q.scalar() or 0

        recs_q = await self.session.execute(
            select(Recommendation).where(
                Recommendation.user_id == user_id,
                Recommendation.created_at >= week_start_dt,
                Recommendation.created_at <= week_end_dt,
            )
        )
        week_recs = list(recs_q.scalars().all())
        recommendations_created = sum(
            1 for r in week_recs if r.status != RecommendationStatus.NO_ACTION.value
        )
        no_action_count = sum(1 for r in week_recs if r.status == RecommendationStatus.NO_ACTION.value)
        approved_count = sum(1 for r in week_recs if r.status == RecommendationStatus.EXECUTED.value)
        rejected_count = sum(1 for r in week_recs if r.status == RecommendationStatus.REJECTED.value)
        veto_count = sum(1 for r in week_recs if r.status == RecommendationStatus.VETOED.value)

        trades_detail = [
            {
                "symbol": str(r.asset_id)[:8],
                "pnl": float(r.realized_pnl or 0),
                "pnl_pct": float(r.realized_pnl_pct or 0),
            }
            for r in closed_recs
        ]

        win_rate = Decimal(str(trades_won / trades_closed)) if trades_closed else None

        report_text = self._format_report_text(
            week_start=week_start,
            week_end=week_end,
            portfolio_start=portfolio_start,
            portfolio_end=portfolio_end,
            realized_pnl=realized_pnl,
            unrealized_change=unrealized_change,
            total_pnl=total_pnl,
            total_pnl_pct=total_pnl_pct,
            prev_pnl=prev_pnl,
            prev_pct=prev_pct,
            trades_closed=trades_closed,
            trades_won=trades_won,
            trades_lost=trades_lost,
            analysis_cycles=analysis_cycles,
            recommendations_created=recommendations_created,
            no_action_count=no_action_count,
            approved_count=approved_count,
            lessons="",
        )

        report = WeeklyEarningsReport(
            id=uuid4(),
            user_id=user_id,
            week_start=week_start,
            week_end=week_end,
            portfolio_start=portfolio_start,
            portfolio_end=portfolio_end,
            realized_pnl=realized_pnl,
            unrealized_pnl_change=unrealized_change,
            total_pnl=total_pnl,
            total_pnl_pct=total_pnl_pct,
            prev_week_pnl=prev_pnl,
            prev_week_pnl_pct=prev_pct,
            trades_closed=trades_closed,
            trades_won=trades_won,
            trades_lost=trades_lost,
            win_rate=win_rate,
            analysis_cycles=analysis_cycles,
            recommendations_created=recommendations_created,
            no_action_count=no_action_count,
            approved_count=approved_count,
            rejected_count=rejected_count,
            veto_count=veto_count,
            trades_detail=trades_detail,
            report_text=report_text,
        )
        self.session.add(report)
        await self.session.commit()
        await self.session.refresh(report)
        return report

    def _format_report_text(
        self,
        week_start: date,
        week_end: date,
        portfolio_start: Decimal,
        portfolio_end: Decimal,
        realized_pnl: Decimal,
        unrealized_change: Decimal,
        total_pnl: Decimal,
        total_pnl_pct: Decimal,
        prev_pnl: Decimal | None,
        prev_pct: Decimal | None,
        trades_closed: int,
        trades_won: int,
        trades_lost: int,
        analysis_cycles: int,
        recommendations_created: int,
        no_action_count: int,
        approved_count: int,
        lessons: str,
    ) -> str:
        sign = "+" if total_pnl >= 0 else ""
        r_sign = "+" if realized_pnl >= 0 else ""
        u_sign = "+" if unrealized_change >= 0 else ""

        lines = [
            "💰 ЕЖЕНЕДЕЛЬНЫЙ ОТЧЁТ О ЗАРАБОТКЕ",
            f"Неделя: {week_start.strftime('%d.%m')} – {week_end.strftime('%d.%m.%Y')}",
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
            "",
            "ИТОГО ЗА НЕДЕЛЮ",
            "────────────────",
            f"Заработано (реализовано):  {r_sign}${realized_pnl:,.2f}",
            f"Изменение (нереализовано): {u_sign}${unrealized_change:,.2f}",
            f"Итого P&L за неделю:       {sign}${total_pnl:,.2f} ({sign}{total_pnl_pct:.2f}%)",
            "",
            f"Начало недели:  ${portfolio_start:,.2f}",
            f"Конец недели:   ${portfolio_end:,.2f}",
        ]

        if prev_pnl is not None:
            trend = "▲ улучшение" if total_pnl > prev_pnl else "▼ снижение" if total_pnl < prev_pnl else "→ без изменений"
            lines.extend([
                "",
                "СРАВНЕНИЕ С ПРОШЛОЙ НЕДЕЛЕЙ",
                "────────────────────────────",
                f"Прошлая неделя: ${prev_pnl:,.2f}" + (f" ({prev_pct:.2f}%)" if prev_pct else ""),
                f"Эта неделя:     {sign}${total_pnl:,.2f} ({sign}{total_pnl_pct:.2f}%)",
                f"Тренд:          {trend}",
            ])

        win_rate = (trades_won / trades_closed * 100) if trades_closed > 0 else 0
        lines.extend([
            "",
            "СДЕЛКИ ЗА НЕДЕЛЮ",
            "────────────────",
            f"Закрыто: {trades_closed} | Выигрыш: {trades_won} | Проигрыш: {trades_lost}",
            f"Win rate: {win_rate:.0f}%",
            "",
            "РЕШЕНИЯ СИСТЕМЫ",
            "────────────────",
            f"Циклов анализа:          {analysis_cycles}",
            f"Рекомендаций создано:    {recommendations_created}",
            f"Воздержаний (NO_ACTION): {no_action_count}",
            f"Одобрено вами:           {approved_count}",
        ])

        if lessons:
            lines.extend(["", "УРОКИ НЕДЕЛИ", "────────────────", lessons])

        lines.extend(["", "⚠️ Прошлые результаты не гарантируют будущую доходность."])
        return "\n".join(lines)

    def _to_dict(self, report: WeeklyEarningsReport) -> dict:
        return {
            "id": str(report.id),
            "week_start": report.week_start.isoformat(),
            "week_end": report.week_end.isoformat(),
            "portfolio_start": float(report.portfolio_start),
            "portfolio_end": float(report.portfolio_end),
            "realized_pnl": float(report.realized_pnl),
            "unrealized_pnl_change": float(report.unrealized_pnl_change),
            "total_pnl": float(report.total_pnl),
            "total_pnl_pct": float(report.total_pnl_pct),
            "prev_week_pnl": float(report.prev_week_pnl) if report.prev_week_pnl else None,
            "trades_closed": report.trades_closed,
            "report_text": report.report_text,
        }

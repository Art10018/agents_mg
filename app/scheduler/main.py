"""APScheduler — фоновые задачи."""

import asyncio
import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.config import settings
from app.core.logging import setup_logging
from app.db.session import async_session_factory
from app.learning.outcome_resolver import OutcomeResolver
from app.orchestration.research_cycle import run_research_cycle
from app.services.portfolio_service import PortfolioService
from app.services.user_service import UserService
from app.services.weekly_earnings_service import WeeklyEarningsService
from app.telegram.notifications import notify_user

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def daily_job():
    """
    Один раз в день:
    - stop-loss / take-profit
    - новости + рынок + проверка позиций
    - предложение сделки только если есть сигнал (иначе молчит по новым сделкам)
    """
    logger.info("daily_job started")
    async with async_session_factory() as session:
        users = await UserService(session).list_active_users()
        if not users:
            await run_research_cycle(session, user_id=None, send_telegram=False)
            return

        for user in users:
            try:
                ps = PortfolioService(session)
                closed = await ps.check_stop_loss_take_profit(user.id)
                for c in closed:
                    msg = f"⚠️ Позиция {c['symbol']} закрыта ({c['reason']}): P&L ${c['pnl']:+,.2f}"
                    await notify_user(user.id, msg, session)

                result = await run_research_cycle(session, user_id=user.id, send_telegram=True)
                logger.info("daily_job done", user=str(user.id), verdict=result["verdict"])
            except Exception as e:
                logger.exception("daily_job failed", user=str(user.id), error=str(e))


async def weekly_earnings_job():
    logger.info("weekly_earnings_job started")
    async with async_session_factory() as session:
        users = await UserService(session).list_active_users()
        for user in users:
            try:
                report = await WeeklyEarningsService(session).generate_weekly_report(user.id)
                await notify_user(user.id, report.report_text, session)
            except Exception as e:
                logger.exception("weekly_earnings failed", user=str(user.id), error=str(e))


async def portfolio_snapshot_job():
    async with async_session_factory() as session:
        users = await UserService(session).list_active_users()
        for user in users:
            try:
                await PortfolioService(session).create_snapshot(user.id)
            except Exception as e:
                logger.exception("snapshot failed", error=str(e))


async def learning_job():
    async with async_session_factory() as session:
        count = await OutcomeResolver(session).resolve_pending()
        if count:
            logger.info("learning_job resolved", count=count)


async def main():
    setup_logging()

    from app.bootstrap import seed_default_assets

    async with async_session_factory() as session:
        await seed_default_assets(session)

    hour = settings.daily_analysis_hour
    minute = settings.daily_analysis_minute

    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        daily_job,
        CronTrigger(hour=hour, minute=minute),
        id="daily_analysis",
        replace_existing=True,
    )
    scheduler.add_job(
        weekly_earnings_job,
        CronTrigger(day_of_week="sun", hour=10, minute=0),
        id="weekly_earnings",
        replace_existing=True,
    )
    scheduler.add_job(
        portfolio_snapshot_job,
        CronTrigger(hour=0, minute=5),
        id="portfolio_snapshot",
        replace_existing=True,
    )
    scheduler.add_job(
        learning_job,
        CronTrigger(hour=6, minute=0),
        id="learning",
        replace_existing=True,
    )
    scheduler.start()
    logger.info("Scheduler started (daily at %02d:%02d UTC)", hour, minute)

    try:
        while True:
            await asyncio.sleep(3600)
    except (KeyboardInterrupt, SystemExit):
        scheduler.shutdown()


if __name__ == "__main__":
    asyncio.run(main())

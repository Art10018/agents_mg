"""Reports API — daily analysis and weekly earnings."""

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.services.weekly_earnings_service import WeeklyEarningsService

router = APIRouter()


@router.get("/weekly")
async def get_weekly_report(user_id: UUID, session: AsyncSession = Depends(get_session)):
    service = WeeklyEarningsService(session)
    report = await service.get_latest_report(user_id)
    return {"success": True, "data": report}


@router.get("/weekly/history")
async def get_weekly_history(user_id: UUID, limit: int = 12, session: AsyncSession = Depends(get_session)):
    service = WeeklyEarningsService(session)
    reports = await service.get_report_history(user_id, limit)
    return {"success": True, "data": reports}

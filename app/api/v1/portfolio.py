"""Portfolio API endpoints."""

from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.services.portfolio_service import PortfolioService

router = APIRouter()


class DepositBody(BaseModel):
    user_id: UUID
    amount: float
    notes: str | None = None


@router.get("")
async def get_portfolio(user_id: UUID, session: AsyncSession = Depends(get_session)):
    service = PortfolioService(session)
    await service.check_stop_loss_take_profit(user_id)
    return {"success": True, "data": await service.get_summary(user_id)}


@router.get("/profit")
async def get_profit(user_id: UUID, period: str = "all", session: AsyncSession = Depends(get_session)):
    service = PortfolioService(session)
    return {"success": True, "data": await service.get_profit_breakdown(user_id, period)}


@router.post("/deposit")
async def deposit(body: DepositBody, session: AsyncSession = Depends(get_session)):
    try:
        tx = await PortfolioService(session).deposit(body.user_id, Decimal(str(body.amount)), body.notes)
        return {"success": True, "data": {"transaction_id": str(tx.id), "amount": float(body.amount)}}
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

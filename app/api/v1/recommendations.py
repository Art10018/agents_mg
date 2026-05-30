"""Recommendations API."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.orchestration.research_cycle import run_research_cycle
from app.services.recommendation_service import RecommendationService

router = APIRouter()


class ApproveBody(BaseModel):
    user_id: UUID


class RejectBody(BaseModel):
    user_id: UUID
    reason: str | None = None


class TriggerBody(BaseModel):
    user_id: UUID | None = None
    watchlist: list[str] | None = None


@router.get("")
async def list_recommendations(user_id: UUID, session: AsyncSession = Depends(get_session)):
    recs = await RecommendationService(session).list_pending(user_id)
    return {
        "success": True,
        "data": [
            {
                "id": str(r.id),
                "action": r.action,
                "status": r.status,
                "confidence_score": r.confidence_score,
                "risk_score": r.risk_score,
                "no_action_reason": r.no_action_reason,
                "investment_thesis": r.investment_thesis,
            }
            for r in recs
        ],
    }


@router.post("/{rec_id}/approve")
async def approve(rec_id: UUID, body: ApproveBody, session: AsyncSession = Depends(get_session)):
    try:
        result = await RecommendationService(session).approve(rec_id, body.user_id)
        return {"success": True, "data": result}
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/{rec_id}/reject")
async def reject(rec_id: UUID, body: RejectBody, session: AsyncSession = Depends(get_session)):
    try:
        await RecommendationService(session).reject(rec_id, body.user_id, body.reason)
        return {"success": True}
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/trigger")
async def trigger_cycle(body: TriggerBody, session: AsyncSession = Depends(get_session)):
    result = await run_research_cycle(session, user_id=body.user_id, watchlist=body.watchlist)
    return {"success": True, "data": result}

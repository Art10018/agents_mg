from fastapi import APIRouter

from app.api.v1 import health, portfolio, recommendations, reports

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(portfolio.router, prefix="/portfolio", tags=["portfolio"])
api_router.include_router(reports.router, prefix="/reports", tags=["reports"])
api_router.include_router(recommendations.router, prefix="/recommendations", tags=["recommendations"])

"""LangGraph shared state."""

from typing import Any, TypedDict
from uuid import UUID


class GraphState(TypedDict, total=False):
    run_id: UUID
    user_id: UUID | None
    watchlist: list[str]

    research_bundle: dict[str, Any]
    sentiment_report: dict[str, Any]
    quant_signals: dict[str, Any]
    source_rankings: dict[str, Any]
    memory_context: list[dict[str, Any]]

    strategy_draft: dict[str, Any]
    risk_decision: dict[str, Any]
    daily_verdict: str
    no_action_reason: str

    recommendation_id: UUID | None
    daily_analysis_id: UUID | None
    errors: list[str]

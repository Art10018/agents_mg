"""Research cycle orchestration pipeline."""

import time
from datetime import date, datetime
from uuid import UUID, uuid4

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.quant.agent import QuantAgent
from app.agents.reputation.agent import ReputationAgent
from app.agents.research.agent import ResearchAgent
from app.agents.risk_manager.agent import PortfolioState, RiskManagerAgent
from app.agents.risk_manager.rules import EvidenceBundle, evaluate_recommendation_gate
from app.agents.sentiment.agent import SentimentAgent
from app.agents.strategy.agent import StrategyAgent
from app.core.enums import DailyVerdict, RecommendationAction
from app.memory.store import MemoryStore
from app.models import AgentRunLog, Asset, DailyAnalysis
from app.providers.anthropic.client import AnthropicClient
from app.services.portfolio_service import PortfolioService
from app.services.recommendation_service import RecommendationService
from app.telegram.handlers.reports import format_daily_analysis

logger = structlog.get_logger(__name__)

from app.core.market_universe import DEFAULT_WATCHLIST


async def _log_agent(session: AsyncSession, run_id: UUID, name: str, status: str, ms: int, out: dict | None = None):
    log = AgentRunLog(
        id=uuid4(),
        run_id=run_id,
        agent_name=name,
        status=status,
        output_summary=out,
        duration_ms=ms,
        completed_at=datetime.utcnow(),
    )
    session.add(log)


async def run_research_cycle(
    session: AsyncSession,
    user_id: UUID | None = None,
    watchlist: list[str] | None = None,
    send_telegram: bool = False,
) -> dict:
    run_id = uuid4()
    watchlist = watchlist or DEFAULT_WATCHLIST
    t0 = time.monotonic()

    research = ResearchAgent()
    sentiment_agent = SentimentAgent()
    quant_agent = QuantAgent(session)
    reputation = ReputationAgent(session)
    strategy = StrategyAgent(anthropic_client=AnthropicClient())
    risk_mgr = RiskManagerAgent()
    memory = MemoryStore(session)
    portfolio_svc = PortfolioService(session)
    rec_svc = RecommendationService(session)

    t = time.monotonic()
    research_bundle = await research.gather(watchlist, run_id=run_id)
    await _log_agent(session, run_id, "research", "completed", int((time.monotonic() - t) * 1000), research_bundle)

    t = time.monotonic()
    sentiment = await sentiment_agent.analyze(research_bundle, run_id=run_id)
    await _log_agent(session, run_id, "sentiment", "completed", int((time.monotonic() - t) * 1000), sentiment)

    t = time.monotonic()
    quant = await quant_agent.analyze(watchlist, run_id=run_id)
    await _log_agent(session, run_id, "quant", "completed", int((time.monotonic() - t) * 1000), quant)

    t = time.monotonic()
    rankings = await reputation.get_rankings()
    await _log_agent(session, run_id, "reputation", "completed", int((time.monotonic() - t) * 1000), {"count": len(rankings)})

    memory_ctx = await memory.retrieve(
        f"{' '.join(watchlist)} market analysis", entry_type="lesson", limit=5,
    )

    quant_agg = quant.get("aggregate_trend", "neutral")
    sent_dir = sentiment.get("overall_direction", "neutral")
    quant_sentiment_agreement = (
        (quant_agg == "bullish" and sent_dir in ("bullish", "neutral"))
        or (quant_agg == "bearish" and sent_dir in ("bearish", "neutral"))
        or (quant_agg == "neutral")
    )

    portfolio_summary = None
    if user_id:
        portfolio_summary = await portfolio_svc.get_summary(user_id)

    evidence_context = {
        "research": research_bundle,
        "sentiment": sentiment,
        "quant": quant,
        "source_rankings": rankings,
        "portfolio_positions": portfolio_summary.get("positions", []) if portfolio_summary else [],
        "portfolio_cash": portfolio_summary.get("cash_balance") if portfolio_summary else None,
        "portfolio_total_value": portfolio_summary.get("total_value") if portfolio_summary else None,
        "evidence_quality_score": research_bundle.get("evidence_quality_score", 0),
        "confirming_sources_count": research_bundle.get("confirming_sources_count", 0),
        "quant_sentiment_agreement": quant_sentiment_agreement,
        "has_critical_event": False,
    }

    t = time.monotonic()
    strategy_out = await strategy.analyze(evidence_context, memory_ctx)
    draft_model = strategy_out.draft
    parsed = strategy_out.parsed or {}

    draft_model.evidence = EvidenceBundle(
        evidence_quality_score=int(evidence_context.get("evidence_quality_score", 0)),
        confirming_sources_count=int(evidence_context.get("confirming_sources_count", 0)),
        quant_sentiment_agreement=bool(evidence_context.get("quant_sentiment_agreement", False)),
        has_critical_event=bool(evidence_context.get("has_critical_event", False)),
        risk_reward_ratio=float(parsed.get("risk_reward_ratio", 0)),
    )
    if parsed.get("confidence_score") is not None:
        draft_model.confidence_score = int(parsed["confidence_score"])
    if parsed.get("risk_score") is not None:
        draft_model.risk_score = int(parsed["risk_score"])
    if parsed.get("has_stop_loss") is not None:
        draft_model.has_stop_loss = bool(parsed["has_stop_loss"])

    await _log_agent(
        session,
        run_id,
        "strategy",
        "completed",
        int((time.monotonic() - t) * 1000),
        {"verdict": draft_model.verdict.value},
    )

    portfolio_state = PortfolioState(positions={})
    if portfolio_summary:
        for p in portfolio_summary.get("positions", []):
            if portfolio_summary["total_value"]:
                portfolio_state.positions[p["symbol"]] = (
                    p["quantity"] * p["current_price"] / portfolio_summary["total_value"] * 100
                )
        portfolio_state.total_value = portfolio_summary["total_value"]

    t = time.monotonic()
    gate = evaluate_recommendation_gate(draft_model)
    if not gate.passed:
        draft_model.verdict = DailyVerdict.NO_ACTION
        draft_model.action = RecommendationAction.NO_ACTION

    risk_eval = risk_mgr.evaluate(
        draft_model,
        portfolio_state,
        suggested_size_pct=float(parsed.get("suggested_size_pct", 5)),
    )
    await _log_agent(
        session,
        run_id,
        "risk_manager",
        "completed",
        int((time.monotonic() - t) * 1000),
        {"decision": risk_eval.decision.value, "passed": gate.passed},
    )

    draft_dict = {
        "verdict": gate.verdict.value,
        "action": draft_model.action.value,
        "no_action_reason": gate.no_action_reason or draft_model.no_action_reason,
        "confidence_score": draft_model.confidence_score,
        "risk_score": draft_model.risk_score,
        "evidence_quality_score": draft_model.evidence.evidence_quality_score,
        "risk_reward_ratio": draft_model.evidence.risk_reward_ratio,
        "suggested_size_pct": parsed.get("suggested_size_pct", 5),
        "bull_case": parsed.get("bull_case", {}),
        "base_case": parsed.get("base_case", {}),
        "bear_case": parsed.get("bear_case", {}),
        "investment_thesis": draft_model.investment_thesis or parsed.get("investment_thesis"),
        "reasoning_summary": parsed.get("reasoning_summary"),
        "evidence": evidence_context,
    }

    asset_id = None
    symbol = parsed.get("asset_symbol", watchlist[0] if watchlist else None)
    if symbol:
        from sqlalchemy import select
        ar = await session.execute(select(Asset).where(Asset.symbol == symbol.upper()))
        asset = ar.scalar_one_or_none()
        if asset:
            asset_id = asset.id

    risk_dict = {
        "decision": risk_eval.decision.value,
        "veto_reason": risk_eval.veto_reason,
        "modifications": risk_eval.modifications,
        "gate_result": {
            "passed": gate.passed,
            "verdict": gate.verdict.value,
            "no_action_reason": gate.no_action_reason,
        },
    }

    recommendation = await rec_svc.save_from_cycle(user_id, run_id, draft_dict, risk_dict, asset_id)

    await memory.store(
        content=draft_dict.get("reasoning_summary") or gate.no_action_reason or research_bundle.get("summary", ""),
        entry_type="recommendation" if gate.passed else "market_observation",
        title=f"Cycle {run_id}",
        asset_id=asset_id,
        recommendation_id=recommendation.id,
    )

    # Daily analysis record
    verdict = gate.verdict
    portfolio_value = portfolio_summary.get("total_value") if portfolio_summary else None
    portfolio_change = None

    daily = DailyAnalysis(
        id=uuid4(),
        user_id=user_id,
        analysis_date=date.today(),
        verdict=verdict.value,
        market_summary=research_bundle.get("summary", "Нет данных"),
        no_action_reason=gate.no_action_reason if not gate.passed else None,
        fear_greed=int(sentiment.get("greed", 0.5) * 100),
        market_mood=sentiment.get("overall_direction"),
        portfolio_value=portfolio_value,
        portfolio_daily_change_pct=portfolio_change,
        recommendation_id=recommendation.id if gate.passed else None,
        evidence=evidence_context,
    )
    session.add(daily)
    await session.commit()

    report_text = format_daily_analysis(
        analysis_date=date.today().strftime("%d.%m.%Y"),
        verdict=verdict,
        market_summary=research_bundle.get("summary", ""),
        no_action_reason=gate.no_action_reason,
        fear_greed=int(sentiment.get("greed", 0.5) * 100),
        market_mood=sentiment.get("overall_direction"),
        portfolio_value=portfolio_value,
    )

    total_ms = int((time.monotonic() - t0) * 1000)
    logger.info("research_cycle_done", run_id=str(run_id), ms=total_ms, verdict=verdict.value)

    result = {
        "run_id": str(run_id),
        "verdict": verdict.value,
        "recommendation_id": str(recommendation.id),
        "report_text": report_text,
        "duration_ms": total_ms,
    }

    if send_telegram and user_id:
        from app.services.position_review_service import PositionReviewService
        from app.telegram.handlers.reports import format_daily_digest
        from app.telegram.notifications import notify_user

        position_review = await PositionReviewService(session).review(user_id, quant)
        digest_text, keyboard = format_daily_digest(
            analysis_date=date.today().strftime("%d.%m.%Y"),
            verdict=verdict,
            portfolio_review=position_review,
            recommendation=recommendation,
            portfolio_value=portfolio_value,
            gate_passed=gate.passed,
            asset_symbol=symbol,
        )
        await notify_user(user_id, digest_text, session, reply_markup=keyboard)

    return result

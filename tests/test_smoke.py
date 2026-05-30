"""Smoke tests — run in Docker: python -m pytest tests/ -v"""

import importlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


MODULES = [
    "app.main",
    "app.config",
    "app.bootstrap",
    "app.core.market_universe",
    "app.agents.research.agent",
    "app.agents.sentiment.agent",
    "app.agents.quant.agent",
    "app.agents.strategy.agent",
    "app.agents.risk_manager.agent",
    "app.agents.risk_manager.rules",
    "app.orchestration.research_cycle",
    "app.orchestration.research_cycle_graph",
    "app.services.portfolio_service",
    "app.services.recommendation_service",
    "app.services.weekly_earnings_service",
    "app.providers.tavily.client",
    "app.providers.deepseek.client",
    "app.providers.anthropic.client",
    "app.providers.markets.crypto",
    "app.memory.client",
    "app.memory.store",
    "app.learning.outcome_resolver",
]


@pytest.mark.parametrize("module", MODULES)
def test_import_modules(module: str):
    importlib.import_module(module)


def test_recommendation_gate_blocks_weak_signal():
    from app.agents.risk_manager.rules import EvidenceBundle, StrategyDraft, evaluate_recommendation_gate
    from app.core.enums import DailyVerdict, RecommendationAction

    draft = StrategyDraft(
        verdict=DailyVerdict.OPPORTUNITY,
        action=RecommendationAction.BUY,
        confidence_score=50,
        risk_score=80,
        evidence=EvidenceBundle(evidence_quality_score=30, confirming_sources_count=1),
    )
    result = evaluate_recommendation_gate(draft)
    assert not result.passed
    assert result.verdict == DailyVerdict.NO_ACTION


def test_recommendation_gate_passes_strong_signal():
    from app.agents.risk_manager.rules import EvidenceBundle, StrategyDraft, evaluate_recommendation_gate
    from app.core.enums import DailyVerdict, RecommendationAction

    draft = StrategyDraft(
        verdict=DailyVerdict.OPPORTUNITY,
        action=RecommendationAction.BUY,
        confidence_score=75,
        risk_score=40,
        has_stop_loss=True,
        evidence=EvidenceBundle(
            evidence_quality_score=80,
            confirming_sources_count=4,
            quant_sentiment_agreement=True,
            risk_reward_ratio=2.0,
        ),
    )
    result = evaluate_recommendation_gate(draft)
    assert result.passed


def test_format_daily_analysis_no_action():
    from app.core.enums import DailyVerdict
    from app.telegram.handlers.reports import format_daily_analysis

    text = format_daily_analysis(
        analysis_date="30.05.2026",
        verdict=DailyVerdict.NO_ACTION,
        market_summary="Рынок смешанный",
        no_action_reason="Confidence ниже порога",
    )
    assert "НЕТ ПОДХОДЯЩИХ ВОЗМОЖНОСТЕЙ" in text
    assert "Confidence" in text


def test_market_universe_covers_tg_wallet_breadth():
    from app.core.market_universe import DEFAULT_WATCHLIST, build_research_queries

    assert "BTC" in DEFAULT_WATCHLIST
    assert "TON" in DEFAULT_WATCHLIST
    assert "NOT" in DEFAULT_WATCHLIST
    assert "NVDA" in DEFAULT_WATCHLIST
    assert "PEPE" in DEFAULT_WATCHLIST
    assert len(DEFAULT_WATCHLIST) >= 50
    queries = build_research_queries()
    assert len(queries) >= 10
    assert any("altcoin" in q.lower() or "memecoin" in q.lower() for q in queries)

"""Risk Manager Agent — обязательный, имеет право veto."""

from dataclasses import dataclass

from app.agents.risk_manager.rules import GateResult, StrategyDraft, evaluate_recommendation_gate
from app.config import settings
from app.core.enums import DailyVerdict, RecommendationAction, RiskDecision


@dataclass
class PortfolioState:
    total_value: float = 0.0
    cash_pct: float = 100.0
    positions: dict[str, float] = None  # symbol -> pct of portfolio

    def __post_init__(self):
        if self.positions is None:
            self.positions = {}


@dataclass
class RiskEvaluation:
    decision: RiskDecision
    gate_result: GateResult
    veto_reason: str | None = None
    modifications: dict | None = None
    adjusted_size_pct: float | None = None


class RiskManagerAgent:
    """Предотвращает опасные рекомендации. Может veto."""

    def evaluate(
        self,
        draft: StrategyDraft,
        portfolio: PortfolioState,
        suggested_size_pct: float = 5.0,
    ) -> RiskEvaluation:
        gate = evaluate_recommendation_gate(draft)

        if not gate.passed:
            return RiskEvaluation(
                decision=RiskDecision.VETOED,
                gate_result=gate,
                veto_reason=gate.no_action_reason,
            )

        if suggested_size_pct > settings.max_position_pct:
            return RiskEvaluation(
                decision=RiskDecision.MODIFIED,
                gate_result=gate,
                modifications={"original_size_pct": suggested_size_pct},
                adjusted_size_pct=settings.max_position_pct,
            )

        asset_symbol = draft.investment_thesis[:10] if draft.investment_thesis else "unknown"
        for symbol, pct in portfolio.positions.items():
            new_concentration = pct + suggested_size_pct
            if new_concentration > settings.max_concentration_pct:
                return RiskEvaluation(
                    decision=RiskDecision.VETOED,
                    gate_result=gate,
                    veto_reason=(
                        f"Концентрация по {symbol} достигнет {new_concentration:.1f}% "
                        f"(лимит {settings.max_concentration_pct}%)"
                    ),
                )

        open_count = len([p for p in portfolio.positions.values() if p > 0])
        if open_count < 3 and suggested_size_pct > 0:
            pass  # предупреждение, но не veto при первых позициях

        return RiskEvaluation(
            decision=RiskDecision.APPROVED,
            gate_result=gate,
            adjusted_size_pct=suggested_size_pct,
        )

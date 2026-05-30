"""
Recommendation Gate — консервативный фильтр.

Рекомендация создаётся ТОЛЬКО если все пороги пройдены.
По умолчанию — NO_ACTION (воздержание).
"""

from dataclasses import dataclass, field

from app.config import settings
from app.core.enums import DailyVerdict, RecommendationAction


@dataclass
class EvidenceBundle:
    """Структурированные доказательства от агентов (после DeepSeek)."""

    evidence_quality_score: int = 0
    confirming_sources_count: int = 0
    quant_sentiment_agreement: bool = False
    has_critical_event: bool = False
    risk_reward_ratio: float = 0.0
    summary: str = ""


@dataclass
class StrategyDraft:
    """Черновик от Strategy Agent."""

    verdict: DailyVerdict = DailyVerdict.NO_ACTION
    action: RecommendationAction = RecommendationAction.NO_ACTION
    confidence_score: int = 0
    risk_score: int = 100
    no_action_reason: str = ""
    investment_thesis: str = ""
    has_stop_loss: bool = False
    evidence: EvidenceBundle = field(default_factory=EvidenceBundle)


@dataclass
class GateResult:
    passed: bool
    verdict: DailyVerdict
    action: RecommendationAction
    reasons: list[str] = field(default_factory=list)
    no_action_reason: str = ""


def evaluate_recommendation_gate(draft: StrategyDraft) -> GateResult:
    """
    Проверяет, можно ли создать реальную рекомендацию.
    Если нет — возвращает NO_ACTION с объяснением.
    """
    reasons: list[str] = []

    if draft.verdict == DailyVerdict.NO_ACTION:
        return GateResult(
            passed=False,
            verdict=DailyVerdict.NO_ACTION,
            action=RecommendationAction.NO_ACTION,
            no_action_reason=draft.no_action_reason or "Strategy Agent: нет подходящих возможностей",
        )

    ev = draft.evidence

    if draft.confidence_score < settings.min_confidence_threshold:
        reasons.append(
            f"Confidence {draft.confidence_score} < порога {settings.min_confidence_threshold}"
        )

    if draft.risk_score > settings.max_risk_score:
        reasons.append(f"Risk score {draft.risk_score} > порога {settings.max_risk_score}")

    if ev.evidence_quality_score < settings.min_evidence_quality:
        reasons.append(
            f"Качество доказательств {ev.evidence_quality_score} < {settings.min_evidence_quality}"
        )

    if ev.risk_reward_ratio < settings.min_risk_reward_ratio:
        reasons.append(
            f"Risk/Reward {ev.risk_reward_ratio:.2f} < {settings.min_risk_reward_ratio}"
        )

    if ev.confirming_sources_count < settings.min_confirming_sources:
        reasons.append(
            f"Источников {ev.confirming_sources_count} < {settings.min_confirming_sources}"
        )

    if settings.require_quant_sentiment_agreement and not ev.quant_sentiment_agreement:
        reasons.append("Quant и Sentiment противоречат друг другу")

    if ev.has_critical_event:
        reasons.append("Критическое рыночное событие в ближайшие 48ч")

    if not draft.has_stop_loss and draft.action in (RecommendationAction.BUY, RecommendationAction.SELL):
        reasons.append("Stop-loss не определён")

    if reasons:
        no_action_reason = (
            "Сегодня нет подходящих возможностей для безопасного входа:\n"
            + "\n".join(f"• {r}" for r in reasons)
        )
        return GateResult(
            passed=False,
            verdict=DailyVerdict.NO_ACTION,
            action=RecommendationAction.NO_ACTION,
            reasons=reasons,
            no_action_reason=no_action_reason,
        )

    return GateResult(
        passed=True,
        verdict=DailyVerdict.OPPORTUNITY,
        action=draft.action,
    )

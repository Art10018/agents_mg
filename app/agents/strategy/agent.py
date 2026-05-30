"""Strategy Agent — единственный агент с доступом к Claude."""

import json
from dataclasses import dataclass
from pathlib import Path

from app.agents.risk_manager.rules import EvidenceBundle, StrategyDraft
from app.core.enums import DailyVerdict, RecommendationAction

PROMPTS_DIR = Path(__file__).parent / "prompts"


@dataclass
class StrategyOutput:
    draft: StrategyDraft
    parsed: dict | None = None
    raw_response: str = ""


class StrategyAgent:
    """
    Главный слой рассуждений. Использует Claude.
    По умолчанию возвращает NO_ACTION если доказательства недостаточны.
    """

    def __init__(self, anthropic_client=None):
        self._client = anthropic_client
        self.system_prompt = (PROMPTS_DIR / "system.md").read_text(encoding="utf-8")

    async def analyze(self, evidence_context: dict, memory_context: list[dict]) -> StrategyOutput:
        """
        Анализирует доказательства и формирует гипотезу или воздержание.
        Без API-ключа возвращает NO_ACTION (безопасное поведение по умолчанию).
        """
        if self._client is None:
            return StrategyOutput(
                draft=StrategyDraft(
                    verdict=DailyVerdict.NO_ACTION,
                    action=RecommendationAction.NO_ACTION,
                    no_action_reason=(
                        "Claude API не настроен. Система не может выдавать рекомендации "
                        "без полноценного анализа — воздержание."
                    ),
                )
            )

        response = await self._client.generate_thesis(
            system=self.system_prompt,
            evidence=evidence_context,
            memory=memory_context,
        )
        output = self._parse_response(response)
        # Дополняем evidence из контекста агентов (DeepSeek), если Claude не вернул
        if evidence_context.get("evidence_quality_score"):
            output.draft.evidence.evidence_quality_score = int(
                evidence_context["evidence_quality_score"]
            )
        if evidence_context.get("confirming_sources_count"):
            output.draft.evidence.confirming_sources_count = int(
                evidence_context["confirming_sources_count"]
            )
        if "quant_sentiment_agreement" in evidence_context:
            output.draft.evidence.quant_sentiment_agreement = bool(
                evidence_context["quant_sentiment_agreement"]
            )
        return output

    def _parse_response(self, response: dict) -> StrategyOutput:
        verdict_str = response.get("verdict", "NO_ACTION")
        verdict = DailyVerdict.OPPORTUNITY if verdict_str == "OPPORTUNITY" else DailyVerdict.NO_ACTION

        evidence = EvidenceBundle(
            evidence_quality_score=response.get("evidence_quality_score", 0),
            confirming_sources_count=response.get("confirming_sources_count", 0),
            quant_sentiment_agreement=response.get("quant_sentiment_agreement", False),
            has_critical_event=response.get("has_critical_event", False),
            risk_reward_ratio=response.get("risk_reward_ratio", 0.0),
        )

        action_str = response.get("action", "no_action")
        try:
            action = RecommendationAction(action_str)
        except ValueError:
            action = RecommendationAction.NO_ACTION

        draft = StrategyDraft(
            verdict=verdict,
            action=action,
            confidence_score=response.get("confidence_score", 0),
            risk_score=response.get("risk_score", 100),
            no_action_reason=response.get("no_action_reason", ""),
            investment_thesis=response.get("investment_thesis", ""),
            has_stop_loss=response.get("has_stop_loss", False),
            evidence=evidence,
        )
        return StrategyOutput(draft=draft, parsed=response, raw_response=json.dumps(response, ensure_ascii=False))

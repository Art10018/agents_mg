"""Anthropic Claude client — ONLY for Strategy Agent."""

import json
from uuid import UUID

from app.config import settings
from app.providers.base import BaseProvider


class AnthropicClient(BaseProvider):
    provider_name = "anthropic"

    def __init__(self):
        super().__init__(api_key=settings.anthropic_api_key)

    async def generate_thesis(
        self,
        system: str,
        evidence: dict,
        memory: list[dict],
        run_id: UUID | None = None,
    ) -> dict:
        if not self.api_key:
            return {
                "verdict": "NO_ACTION",
                "action": "no_action",
                "no_action_reason": "Claude API не настроен — воздержание.",
                "confidence_score": 0,
                "risk_score": 100,
            }

        user_content = json.dumps(
            {"evidence": evidence, "memory_context": memory[:10]},
            ensure_ascii=False,
            indent=2,
        )

        response = await self._request(
            "POST",
            "https://api.anthropic.com/v1/messages",
            run_id=run_id,
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": "claude-sonnet-4-20250514",
                "max_tokens": 4096,
                "system": system + "\n\nОтвет строго в JSON.",
                "messages": [{"role": "user", "content": user_content}],
            },
        )
        data = response.json()
        text = data["content"][0]["text"]

        try:
            if "```json" in text:
                text = text.split("```json")[1].split("```")[0]
            elif "```" in text:
                text = text.split("```")[1].split("```")[0]
            return json.loads(text.strip())
        except json.JSONDecodeError:
            return {
                "verdict": "NO_ACTION",
                "action": "no_action",
                "no_action_reason": "Не удалось разобрать ответ Claude — воздержание.",
                "confidence_score": 0,
                "risk_score": 100,
                "raw_text": text[:1000],
            }

"""Sentiment agent — DeepSeek classification."""

from uuid import UUID

from app.providers.deepseek.client import DeepSeekClient


class SentimentAgent:
    def __init__(self):
        self.deepseek = DeepSeekClient()

    async def analyze(self, research_bundle: dict, run_id: UUID | None = None) -> dict:
        articles = research_bundle.get("articles", [])
        texts = [a.get("title", "") + " " + a.get("content", "")[:200] for a in articles]
        if not texts:
            texts = [research_bundle.get("summary", "")]
        sentiment = await self.deepseek.classify_sentiment(texts, run_id=run_id)
        sentiment["overall_direction"] = sentiment.get("overall", "neutral")
        return sentiment

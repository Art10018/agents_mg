"""Tavily web search client."""

from uuid import UUID

from app.config import settings
from app.providers.base import BaseProvider


class TavilyClient(BaseProvider):
    provider_name = "tavily"

    def __init__(self):
        super().__init__(api_key=settings.tavily_api_key)

    async def search(
        self,
        query: str,
        max_results: int = 10,
        topic: str = "finance",
        run_id: UUID | None = None,
    ) -> list[dict]:
        if not self.api_key:
            return []

        response = await self._request(
            "POST",
            "https://api.tavily.com/search",
            run_id=run_id,
            json={
                "api_key": self.api_key,
                "query": query,
                "max_results": max_results,
                "topic": topic,
                "include_answer": False,
            },
        )
        data = response.json()
        return data.get("results", [])

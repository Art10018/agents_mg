"""Research Agent — Tavily + DeepSeek, broad TG Wallet universe."""

from uuid import UUID

from app.core.market_universe import DEFAULT_WATCHLIST, build_research_queries
from app.providers.deepseek.client import DeepSeekClient
from app.providers.tavily.client import TavilyClient


class ResearchAgent:
    def __init__(self):
        self.tavily = TavilyClient()
        self.deepseek = DeepSeekClient()

    async def gather(
        self,
        watchlist: list[str] | None = None,
        run_id: UUID | None = None,
    ) -> dict:
        symbols = watchlist or DEFAULT_WATCHLIST
        queries = build_research_queries(symbols)

        all_results: list[dict] = []
        for q in queries:
            all_results.extend(await self.tavily.search(q, max_results=5, run_id=run_id))

        filtered = await self.deepseek.filter_research(
            all_results,
            watchlist=symbols,
            run_id=run_id,
        )
        filtered["raw_count"] = len(all_results)
        filtered["watchlist_size"] = len(symbols)
        filtered["queries_used"] = len(queries)
        return filtered

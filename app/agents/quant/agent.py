"""Quant agent — price action for crypto; stocks marked news-driven."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.market_universe import coingecko_map
from app.models import Asset
from app.providers.markets.crypto import CryptoMarketClient


class QuantAgent:
    def __init__(self, session: AsyncSession | None = None):
        self.market = CryptoMarketClient()
        self.session = session

    async def analyze(self, watchlist: list[str], run_id: UUID | None = None) -> dict:
        signals: dict[str, dict] = {}
        assets_map = await self._resolve_assets(watchlist)
        crypto_ids = [assets_map[s] for s in watchlist if s.upper() in assets_map and assets_map[s]]
        snapshot = await self.market.get_markets_snapshot(crypto_ids)

        id_to_symbol = {v: k for k, v in assets_map.items() if v}

        for symbol in watchlist:
            su = symbol.upper()
            cg_id = assets_map.get(su)
            if not cg_id:
                signals[symbol] = {
                    "trend": "neutral",
                    "momentum": 0.5,
                    "volatility": "unknown",
                    "source": "news_driven",
                }
                continue
            chart = snapshot.get(cg_id)
            if chart:
                chart["source"] = "coingecko"
                signals[symbol] = chart
            else:
                chart = await self.market.get_ohlcv_summary(cg_id)
                chart["source"] = "coingecko"
                signals[symbol] = chart

        # Highlight small-cap / lower rank movers in universe
        movers = []
        for cid, data in snapshot.items():
            sym = id_to_symbol.get(cid)
            if not sym:
                continue
            rank = data.get("market_cap_rank")
            ch7 = data.get("change_pct_7d") or 0
            if rank and rank > 50 and abs(ch7) >= 10:
                movers.append({"symbol": sym, "change_7d_pct": ch7, "rank": rank})
        movers.sort(key=lambda x: abs(x["change_7d_pct"]), reverse=True)

        overall_trends = [s.get("trend") for s in signals.values() if s.get("source") == "coingecko"]
        bullish = sum(1 for t in overall_trends if t == "bullish")
        bearish = sum(1 for t in overall_trends if t == "bearish")
        if bullish > bearish:
            aggregate = "bullish"
        elif bearish > bullish:
            aggregate = "bearish"
        else:
            aggregate = "neutral"

        return {
            "by_symbol": signals,
            "aggregate_trend": aggregate,
            "small_cap_movers": movers[:10],
            "crypto_scanned": len([s for s in signals.values() if s.get("source") == "coingecko"]),
        }

    async def _resolve_assets(self, watchlist: list[str]) -> dict[str, str]:
        default = coingecko_map()
        if not self.session:
            return {s.upper(): default.get(s.upper()) for s in watchlist if default.get(s.upper())}

        result = await self.session.execute(
            select(Asset).where(Asset.symbol.in_([s.upper() for s in watchlist]))
        )
        assets = result.scalars().all()
        mapping: dict[str, str] = {}
        for a in assets:
            cg = (a.external_ids or {}).get("coingecko") or default.get(a.symbol)
            if cg:
                mapping[a.symbol] = cg
        for s in watchlist:
            su = s.upper()
            if su not in mapping and default.get(su):
                mapping[su] = default[su]
        return mapping

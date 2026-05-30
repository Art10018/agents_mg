"""CoinGecko market data provider."""

from decimal import Decimal

import httpx
import structlog

logger = structlog.get_logger(__name__)

COINGECKO_BASE = "https://api.coingecko.com/api/v3"


class CryptoMarketClient:
    async def get_price(self, coingecko_id: str, vs_currency: str = "usd") -> Decimal | None:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.get(
                    f"{COINGECKO_BASE}/simple/price",
                    params={"ids": coingecko_id, "vs_currencies": vs_currency},
                )
                r.raise_for_status()
                data = r.json()
                price = data.get(coingecko_id, {}).get(vs_currency)
                return Decimal(str(price)) if price is not None else None
        except Exception as e:
            logger.warning("coingecko_price_failed", id=coingecko_id, error=str(e))
            return None

    async def get_prices_batch(self, coingecko_ids: list[str], vs_currency: str = "usd") -> dict[str, Decimal]:
        if not coingecko_ids:
            return {}
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                r = await client.get(
                    f"{COINGECKO_BASE}/simple/price",
                    params={"ids": ",".join(coingecko_ids), "vs_currencies": vs_currency},
                )
                r.raise_for_status()
                data = r.json()
                return {
                    cid: Decimal(str(data[cid][vs_currency]))
                    for cid in coingecko_ids
                    if cid in data and vs_currency in data[cid]
                }
        except Exception as e:
            logger.warning("coingecko_batch_failed", error=str(e))
            return {}

    async def get_markets_snapshot(self, coingecko_ids: list[str]) -> dict[str, dict]:
        """Batch 7d/30d change for many coins — one request per chunk."""
        if not coingecko_ids:
            return {}
        out: dict[str, dict] = {}
        chunk_size = 50
        for i in range(0, len(coingecko_ids), chunk_size):
            chunk = coingecko_ids[i : i + chunk_size]
            try:
                async with httpx.AsyncClient(timeout=25.0) as client:
                    r = await client.get(
                        f"{COINGECKO_BASE}/coins/markets",
                        params={
                            "vs_currency": "usd",
                            "ids": ",".join(chunk),
                            "price_change_percentage": "7d,30d",
                            "sparkline": "false",
                        },
                    )
                    r.raise_for_status()
                    for row in r.json():
                        cid = row.get("id")
                        if not cid:
                            continue
                        ch7 = row.get("price_change_percentage_7d_in_currency") or 0
                        ch30 = row.get("price_change_percentage_30d_in_currency") or 0
                        change = (ch7 / 100) if ch7 else 0
                        out[cid] = {
                            "current_price": row.get("current_price"),
                            "trend": "bullish" if change > 0.02 else "bearish" if change < -0.02 else "neutral",
                            "momentum": min(1.0, max(0.0, 0.5 + change)),
                            "volatility": "high" if abs(ch7 or 0) > 15 else "medium" if abs(ch7 or 0) > 7 else "low",
                            "change_pct_7d": ch7,
                            "change_pct_30d": ch30,
                            "market_cap_rank": row.get("market_cap_rank"),
                        }
            except Exception as e:
                logger.warning("coingecko_markets_batch_failed", error=str(e))
        return out

    async def get_ohlcv_summary(self, coingecko_id: str, days: int = 30) -> dict:
        """Market chart for quant analysis."""
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                r = await client.get(
                    f"{COINGECKO_BASE}/coins/{coingecko_id}/market_chart",
                    params={"vs_currency": "usd", "days": days},
                )
                r.raise_for_status()
                data = r.json()
                prices = [p[1] for p in data.get("prices", [])]
                if len(prices) < 2:
                    return {"trend": "neutral", "momentum": 0.0, "volatility": "low", "prices": prices}
                change = (prices[-1] - prices[0]) / prices[0] if prices[0] else 0
                returns = [(prices[i] - prices[i - 1]) / prices[i - 1] for i in range(1, len(prices)) if prices[i - 1]]
                vol = (sum(r * r for r in returns) / len(returns)) ** 0.5 if returns else 0
                return {
                    "current_price": prices[-1],
                    "trend": "bullish" if change > 0.02 else "bearish" if change < -0.02 else "neutral",
                    "momentum": min(1.0, max(0.0, 0.5 + change)),
                    "volatility": "high" if vol > 0.03 else "medium" if vol > 0.015 else "low",
                    "change_pct": change * 100,
                    "prices": prices[-30:],
                }
        except Exception as e:
            logger.warning("coingecko_chart_failed", id=coingecko_id, error=str(e))
            return {"trend": "neutral", "momentum": 0.5, "volatility": "unknown", "prices": []}

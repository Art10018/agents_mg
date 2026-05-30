"""Ston.fi — котировки и список активов на TON (исполнение + цены, не CEX)."""

from decimal import Decimal

import httpx
import structlog

logger = structlog.get_logger(__name__)

STONFI_API = "https://api.ston.fi/v1"


class StonFiClient:
    async def list_assets(self, limit: int = 50) -> list[dict]:
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                r = await client.get(f"{STONFI_API}/assets")
                r.raise_for_status()
                data = r.json()
                assets = data.get("asset_list", data) if isinstance(data, dict) else data
                if isinstance(assets, list):
                    return assets[:limit]
                return []
        except Exception as e:
            logger.warning("stonfi_assets_failed", error=str(e))
            return []

    async def get_ton_usd_price(self) -> Decimal | None:
        """Курс TON через simulate swap 1 TON → USDT jetton."""
        try:
            assets = await self.list_assets(200)
            ton_addr = None
            usdt_addr = None
            for a in assets:
                sym = (a.get("symbol") or "").upper()
                if sym == "TON" and not ton_addr:
                    ton_addr = a.get("contract_address") or a.get("address")
                if sym in ("USDT", "USD₮", "JUSDT") and not usdt_addr:
                    usdt_addr = a.get("contract_address") or a.get("address")
            if not ton_addr or not usdt_addr:
                return None
            quote = await self.simulate_swap(ton_addr, usdt_addr, amount_nanoton=1_000_000_000)
            if quote and quote.get("amount_out"):
                decimals = quote.get("out_decimals", 6)
                out = Decimal(str(quote["amount_out"])) / Decimal(10**decimals)
                return out
        except Exception as e:
            logger.warning("stonfi_ton_price_failed", error=str(e))
        return None

    async def simulate_swap(
        self,
        offer_address: str,
        ask_address: str,
        amount_nanoton: int | None = None,
        offer_units: str | None = None,
    ) -> dict | None:
        try:
            params: dict = {"offer_address": offer_address, "ask_address": ask_address}
            if offer_units:
                params["offer_units"] = offer_units
            elif amount_nanoton:
                params["offer_units"] = str(amount_nanoton)
            async with httpx.AsyncClient(timeout=20.0) as client:
                r = await client.get(f"{STONFI_API}/swap/simulate", params=params)
                r.raise_for_status()
                return r.json()
        except Exception as e:
            logger.warning("stonfi_simulate_failed", error=str(e))
            return None

    async def top_tradable_symbols(self, limit: int = 15) -> list[dict]:
        """Токены, которые можно купить за TON на Ston.fi."""
        assets = await self.list_assets(300)
        result = []
        for a in assets:
            sym = (a.get("symbol") or "").strip()
            if not sym or sym.upper() == "TON":
                continue
            result.append({
                "symbol": sym,
                "name": a.get("display_name") or a.get("name") or sym,
                "contract": a.get("contract_address") or a.get("address"),
                "decimals": a.get("decimals", 9),
            })
            if len(result) >= limit:
                break
        return result

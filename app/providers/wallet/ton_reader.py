"""Чтение баланса TON-кошелька через публичный TON API (без бирж)."""

from decimal import Decimal

import httpx
import structlog

from app.config import settings

logger = structlog.get_logger(__name__)


class TonWalletReader:
    """Баланс и jettons по адресу — «что есть»."""

    def __init__(self, api_url: str | None = None, api_key: str | None = None):
        self.api_url = (api_url or settings.ton_api_url).rstrip("/")
        self.api_key = api_key or settings.ton_api_key

    def _headers(self) -> dict:
        h = {"Accept": "application/json"}
        if self.api_key:
            h["X-API-Key"] = self.api_key
        return h

    async def get_ton_balance(self, address: str) -> Decimal:
        """Баланс TON (не nanoton)."""
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.get(
                    f"{self.api_url}/getAddressInformation",
                    params={"address": address},
                    headers=self._headers(),
                )
                r.raise_for_status()
                data = r.json()
                if data.get("ok") and "result" in data:
                    nano = int(data["result"].get("balance", 0))
                    return Decimal(nano) / Decimal(1_000_000_000)
        except Exception as e:
            logger.warning("ton_balance_failed", address=address, error=str(e))
        return Decimal("0")

    async def get_jettons(self, address: str) -> list[dict]:
        """Jettons на кошельке через tonapi-style или toncenter."""
        try:
            base = self.api_url.replace("toncenter.com/api/v2", "tonapi.io/v2")
            if "tonapi.io" not in base:
                base = "https://tonapi.io/v2"
            async with httpx.AsyncClient(timeout=20.0) as client:
                r = await client.get(
                    f"{base}/accounts/{address}/jettons",
                    headers=self._headers(),
                )
                if r.status_code == 404:
                    return []
                r.raise_for_status()
                data = r.json()
                balances = data.get("balances", data.get("jettons", []))
                items = []
                for b in balances:
                    jetton = b.get("jetton", {})
                    meta = jetton.get("metadata", {}) or jetton
                    raw = int(b.get("balance", 0))
                    dec = int(meta.get("decimals", jetton.get("decimals", 9)))
                    amount = Decimal(raw) / Decimal(10**dec) if dec else Decimal(raw)
                    items.append({
                        "symbol": (meta.get("symbol") or jetton.get("symbol") or "?").upper(),
                        "name": meta.get("name") or jetton.get("name") or "",
                        "amount": float(amount),
                        "contract": jetton.get("address") or b.get("jetton_address"),
                        "decimals": dec,
                    })
                return items
        except Exception as e:
            logger.warning("ton_jettons_failed", address=address, error=str(e))
            return []

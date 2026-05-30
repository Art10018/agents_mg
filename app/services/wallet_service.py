"""
Wallet Service — «что у меня есть и сколько это стоит».

Источники:
- TON API: балансы (что есть)
- Ston.fi + CoinGecko: цены (сколько стоит)
- Ston.fi: что можно купить за имеющиеся TON
"""

from decimal import Decimal
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from app.providers.markets.crypto import CryptoMarketClient
from app.providers.markets.stonfi import StonFiClient
from app.providers.wallet.ton_reader import TonWalletReader

logger = structlog.get_logger(__name__)

from app.core.market_universe import TG_STOCKS

# Публичные акции из TG Wallet xStocks — для контекста новостей
MACRO_STOCKS = [a.symbol for a in TG_STOCKS]


class WalletService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.ton = TonWalletReader()
        self.stonfi = StonFiClient()
        self.coingecko = CryptoMarketClient()

    async def get_user_ton_address(self, user_id: UUID) -> str | None:
        user = await self.session.get(User, user_id)
        if not user:
            return None
        prefs = user.preferences or {}
        return prefs.get("ton_address") or prefs.get("wallet_address")

    async def set_user_ton_address(self, user_id: UUID, address: str) -> None:
        user = await self.session.get(User, user_id)
        if not user:
            raise ValueError("Пользователь не найден")
        prefs = dict(user.preferences or {})
        prefs["ton_address"] = address.strip()
        user.preferences = prefs
        await self.session.commit()

    async def get_wallet_snapshot(self, user_id: UUID | None = None, ton_address: str | None = None) -> dict:
        """
        Полный снимок кошелька:
        - holdings с ценой и стоимостью в USD
        - spendable TON
        - что можно купить на Ston.fi
        - символы для Tavily (крипто + часть акций для макро-контекста)
        """
        address = ton_address
        if not address and user_id:
            address = await self.get_user_ton_address(user_id)

        ton_price_usd = await self.stonfi.get_ton_usd_price()
        if not ton_price_usd:
            ton_price_usd = await self.coingecko.get_price("the-open-network") or Decimal("0")

        holdings: list[dict] = []
        spendable_ton = Decimal("0")
        total_usd = Decimal("0")

        if address:
            spendable_ton = await self.ton.get_ton_balance(address)
            ton_value = spendable_ton * ton_price_usd
            total_usd += ton_value
            holdings.append({
                "symbol": "TON",
                "name": "Toncoin",
                "amount": float(spendable_ton),
                "price_usd": float(ton_price_usd),
                "value_usd": float(ton_value),
                "source": "wallet+stonfi",
            })

            jettons = await self.ton.get_jettons(address)
            for j in jettons:
                j_price = await self._jetton_price_usd(j.get("symbol"), j.get("contract"))
                j_value = Decimal(str(j["amount"])) * j_price
                total_usd += j_value
                holdings.append({
                    "symbol": j["symbol"],
                    "name": j.get("name", j["symbol"]),
                    "amount": j["amount"],
                    "price_usd": float(j_price),
                    "value_usd": float(j_value),
                    "source": "wallet+stonfi",
                    "contract": j.get("contract"),
                })
        else:
            logger.info("wallet_snapshot_no_address", user_id=str(user_id) if user_id else None)

        buyable = await self.stonfi.top_tradable_symbols(15)
        spendable_usd = float(spendable_ton * ton_price_usd)

        # Символы для Tavily: то что в кошельке + что можно купить + макро-акции
        held_symbols = {h["symbol"] for h in holdings}
        buyable_symbols = {b["symbol"] for b in buyable}
        tavily_symbols = list(held_symbols | buyable_symbols | {"TON", "BTC", "ETH"} | set(MACRO_STOCKS))

        return {
            "ton_address": address,
            "total_value_usd": float(total_usd),
            "spendable_ton": float(spendable_ton),
            "spendable_usd": spendable_usd,
            "ton_price_usd": float(ton_price_usd),
            "holdings": holdings,
            "buyable_on_stonfi": buyable,
            "tavily_query_symbols": tavily_symbols[:20],
            "macro_stocks_context": MACRO_STOCKS,
        }

    async def _jetton_price_usd(self, symbol: str | None, contract: str | None) -> Decimal:
        if not symbol:
            return Decimal("0")
        sym = symbol.upper()
        cg_map = {"USDT": "tether", "USDC": "usd-coin", "NOT": "notcoin", "BTC": "bitcoin"}
        cg_id = cg_map.get(sym)
        if cg_id:
            p = await self.coingecko.get_price(cg_id)
            if p:
                return p
        return Decimal("0")

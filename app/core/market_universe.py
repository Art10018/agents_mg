"""
Universe of assets available in Telegram @wallet (crypto, trading assets, xStocks).

Used for broad market scanning — NOT tied to a user's personal wallet balance.
Source: https://help.wallet.tg/article/716-supported-tokens-in-wallet
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class MarketAsset:
    symbol: str
    name: str
    asset_type: str  # crypto | stock | etf
    coingecko_id: str | None = None


# --- Core supported crypto (deposit/withdraw + P2P) ---
TG_CRYPTO_CORE: tuple[MarketAsset, ...] = (
    MarketAsset("BTC", "Bitcoin", "crypto", "bitcoin"),
    MarketAsset("ETH", "Ethereum", "crypto", "ethereum"),
    MarketAsset("TON", "Toncoin", "crypto", "the-open-network"),
    MarketAsset("USDT", "Tether", "crypto", "tether"),
    MarketAsset("SOL", "Solana", "crypto", "solana"),
    MarketAsset("NOT", "Notcoin", "crypto", "notcoin"),
    MarketAsset("XLM", "Stellar", "crypto", "stellar"),
    MarketAsset("TRX", "Tron", "crypto", "tron"),
)

# --- TON ecosystem & popular in TG ---
TG_CRYPTO_TON: tuple[MarketAsset, ...] = (
    MarketAsset("DOGS", "Dogs", "crypto", "dogs-2"),
    MarketAsset("HMSTR", "Hamster Kombat", "crypto", "hamster-kombat"),
    MarketAsset("CATI", "Catizen", "crypto", "catizen"),
    MarketAsset("MAJOR", "Major", "crypto", "major"),
    MarketAsset("XAUT", "Tether Gold", "crypto", "tether-gold"),
)

# --- Major trading assets in TG Wallet Trade section ---
TG_CRYPTO_TRADE: tuple[MarketAsset, ...] = (
    MarketAsset("DOGE", "Dogecoin", "crypto", "dogecoin"),
    MarketAsset("XRP", "XRP", "crypto", "ripple"),
    MarketAsset("ADA", "Cardano", "crypto", "cardano"),
    MarketAsset("AVAX", "Avalanche", "crypto", "avalanche-2"),
    MarketAsset("DOT", "Polkadot", "crypto", "polkadot"),
    MarketAsset("LINK", "Chainlink", "crypto", "chainlink"),
    MarketAsset("PEPE", "Pepe", "crypto", "pepe"),
    MarketAsset("SHIB", "Shiba Inu", "crypto", "shiba-inu"),
    MarketAsset("BONK", "Bonk", "crypto", "bonk"),
    MarketAsset("WIF", "dogwifhat", "crypto", "dogwifcoin"),
    MarketAsset("NEAR", "NEAR Protocol", "crypto", "near"),
    MarketAsset("SUI", "Sui", "crypto", "sui"),
    MarketAsset("INJ", "Injective", "crypto", "injective-protocol"),
    MarketAsset("TIA", "Celestia", "crypto", "celestia"),
    MarketAsset("APT", "Aptos", "crypto", "aptos"),
    MarketAsset("ARB", "Arbitrum", "crypto", "arbitrum"),
    MarketAsset("OP", "Optimism", "crypto", "optimism"),
    MarketAsset("POL", "Polygon", "crypto", "polygon-ecosystem-token"),
    MarketAsset("LTC", "Litecoin", "crypto", "litecoin"),
    MarketAsset("BCH", "Bitcoin Cash", "crypto", "bitcoin-cash"),
    MarketAsset("ATOM", "Cosmos", "crypto", "cosmos"),
    MarketAsset("FIL", "Filecoin", "crypto", "filecoin"),
    MarketAsset("UNI", "Uniswap", "crypto", "uniswap"),
    MarketAsset("AAVE", "Aave", "crypto", "aave"),
    MarketAsset("RENDER", "Render", "crypto", "render-token"),
    MarketAsset("FLOKI", "FLOKI", "crypto", "floki"),
    MarketAsset("HBAR", "Hedera", "crypto", "hedera-hashgraph"),
    MarketAsset("ICP", "Internet Computer", "crypto", "internet-computer"),
    MarketAsset("TAO", "Bittensor", "crypto", "bittensor"),
    MarketAsset("SEI", "Sei", "crypto", "sei-network"),
    MarketAsset("STX", "Stacks", "crypto", "blockstack"),
    MarketAsset("GALA", "Gala", "crypto", "gala"),
    MarketAsset("FET", "Artificial Superintelligence Alliance", "crypto", "fetch-ai"),
    MarketAsset("ONDO", "Ondo", "crypto", "ondo-finance"),
    MarketAsset("WLD", "Worldcoin", "crypto", "worldcoin-wld"),
    MarketAsset("ENA", "Ethena", "crypto", "ethena"),
)

# --- Tokenized US stocks (xStocks) in TG Wallet ---
TG_STOCKS: tuple[MarketAsset, ...] = (
    MarketAsset("AAPL", "Apple", "stock"),
    MarketAsset("MSFT", "Microsoft", "stock"),
    MarketAsset("NVDA", "NVIDIA", "stock"),
    MarketAsset("TSLA", "Tesla", "stock"),
    MarketAsset("AMZN", "Amazon", "stock"),
    MarketAsset("GOOGL", "Alphabet", "stock"),
    MarketAsset("META", "Meta Platforms", "stock"),
    MarketAsset("AMD", "Advanced Micro Devices", "stock"),
    MarketAsset("NFLX", "Netflix", "stock"),
    MarketAsset("COIN", "Coinbase", "stock"),
    MarketAsset("MSTR", "MicroStrategy", "stock"),
    MarketAsset("HOOD", "Robinhood", "stock"),
    MarketAsset("PLTR", "Palantir", "stock"),
    MarketAsset("CRM", "Salesforce", "stock"),
    MarketAsset("ORCL", "Oracle", "stock"),
    MarketAsset("JPM", "JPMorgan Chase", "stock"),
    MarketAsset("BAC", "Bank of America", "stock"),
    MarketAsset("GME", "GameStop", "stock"),
    MarketAsset("CRWD", "CrowdStrike", "stock"),
    MarketAsset("LLY", "Eli Lilly", "stock"),
)

TG_ETFS: tuple[MarketAsset, ...] = (
    MarketAsset("SPY", "S&P 500 ETF", "etf"),
    MarketAsset("QQQ", "Invesco QQQ", "etf"),
    MarketAsset("IWM", "Russell 2000 ETF", "etf"),
)

_ALL_ASSETS: tuple[MarketAsset, ...] = (
    TG_CRYPTO_CORE + TG_CRYPTO_TON + TG_CRYPTO_TRADE + TG_STOCKS + TG_ETFS
)

# Dedupe by symbol (first wins)
_by_symbol: dict[str, MarketAsset] = {}
for _asset in _ALL_ASSETS:
    _by_symbol.setdefault(_asset.symbol, _asset)
UNIVERSE: tuple[MarketAsset, ...] = tuple(_by_symbol.values())

DEFAULT_WATCHLIST: list[str] = [a.symbol for a in UNIVERSE]

# Paper portfolio + DB seed — most liquid subset
SEED_ASSETS: list[dict] = [
    {
        "symbol": a.symbol,
        "name": a.name,
        "asset_type": a.asset_type,
        "external_ids": {"coingecko": a.coingecko_id} if a.coingecko_id else {},
    }
    for a in UNIVERSE
] + [{"symbol": "USD", "name": "US Dollar Cash", "asset_type": "other", "external_ids": {}}]


def crypto_assets() -> list[MarketAsset]:
    return [a for a in UNIVERSE if a.asset_type == "crypto"]


def stock_assets() -> list[MarketAsset]:
    return [a for a in UNIVERSE if a.asset_type in ("stock", "etf")]


def coingecko_map() -> dict[str, str]:
    return {a.symbol: a.coingecko_id for a in crypto_assets() if a.coingecko_id}


def _chunk(items: list[str], size: int) -> list[list[str]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def build_research_queries(symbols: list[str] | None = None, max_queries: int = 14) -> list[str]:
    """
    Batch Tavily queries to cover the full TG Wallet universe without 100+ API calls.
    """
    sym_set = {s.upper() for s in (symbols or DEFAULT_WATCHLIST)}
    crypto = [a.symbol for a in crypto_assets() if a.symbol in sym_set]
    stocks = [a.symbol for a in stock_assets() if a.symbol in sym_set]

    queries: list[str] = []

    for batch in _chunk(crypto[:24], 6):
        queries.append(f"{' '.join(batch)} cryptocurrency price news analysis today")

    for batch in _chunk(crypto[24:], 8):
        queries.append(f"{' '.join(batch)} altcoin memecoin breakout news today")

    for batch in _chunk(stocks, 5):
        queries.append(f"{' '.join(batch)} US stock earnings news market today")

    queries.extend([
        "Telegram Wallet crypto trending tokens trading assets today",
        "small cap altcoin low cap crypto pump news today",
        "crypto fear greed index market sentiment today",
        "tokenized stocks xStocks Telegram crypto correlation today",
        "Federal Reserve macro economy impact crypto stocks today",
        "TON blockchain ecosystem jetton Stonfi news today",
    ])

    return queries[:max_queries]

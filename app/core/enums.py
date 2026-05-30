import enum


class AssetType(str, enum.Enum):
    CRYPTO = "crypto"
    STOCK = "stock"
    PREDICTION_MARKET = "prediction_market"
    ETF = "etf"
    COMMODITY = "commodity"
    OTHER = "other"


class RecommendationStatus(str, enum.Enum):
    DRAFT = "draft"
    NO_ACTION = "no_action"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXECUTED = "executed"
    EXPIRED = "expired"
    CLOSED_WIN = "closed_win"
    CLOSED_LOSS = "closed_loss"
    CLOSED_NEUTRAL = "closed_neutral"
    VETOED = "vetoed"


class RecommendationAction(str, enum.Enum):
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"
    REDUCE = "reduce"
    WATCH = "watch"
    NO_ACTION = "no_action"


class DailyVerdict(str, enum.Enum):
    """Ежедневный вердикт — есть возможность или воздержание."""

    OPPORTUNITY = "opportunity"
    NO_ACTION = "no_action"


class RiskDecision(str, enum.Enum):
    APPROVED = "approved"
    MODIFIED = "modified"
    VETOED = "vetoed"


class TransactionType(str, enum.Enum):
    BUY = "buy"
    SELL = "sell"
    DEPOSIT = "deposit"
    WITHDRAWAL = "withdrawal"
    FEE = "fee"
    DIVIDEND = "dividend"


class PositionStatus(str, enum.Enum):
    OPEN = "open"
    CLOSED = "closed"
    PARTIAL = "partial"


class SourceType(str, enum.Enum):
    ANALYST = "analyst"
    INFLUENCER = "influencer"
    MEDIA = "media"
    AI_MODEL = "ai_model"
    INSTITUTION = "institution"
    SOCIAL = "social"


class PredictionOutcome(str, enum.Enum):
    PENDING = "pending"
    CORRECT = "correct"
    PARTIALLY_CORRECT = "partially_correct"
    INCORRECT = "incorrect"
    EXPIRED = "expired"


class MemoryEntryType(str, enum.Enum):
    MARKET_OBSERVATION = "market_observation"
    PREDICTION = "prediction"
    RECOMMENDATION = "recommendation"
    LESSON = "lesson"
    SOURCE_RANKING = "source_ranking"
    STRATEGY_NOTE = "strategy_note"


class AgentName(str, enum.Enum):
    RESEARCH = "research"
    REPUTATION = "reputation"
    SENTIMENT = "sentiment"
    QUANT = "quant"
    STRATEGY = "strategy"
    RISK_MANAGER = "risk_manager"
    PORTFOLIO = "portfolio"

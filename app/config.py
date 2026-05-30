from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Database
    database_url: str = "postgresql+asyncpg://fip:fip_secret@localhost:5432/fip"
    redis_url: str = "redis://localhost:6379/0"
    qdrant_url: str = "http://localhost:6333"

    # AI Providers
    tavily_api_key: str = ""
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    anthropic_api_key: str = ""

    # Telegram
    telegram_bot_token: str = ""
    telegram_allowed_user_ids: str = ""

    # Risk — conservative defaults
    max_position_pct: float = 10.0
    max_concentration_pct: float = 25.0
    min_confidence_threshold: int = 65
    max_risk_score: int = 55
    min_evidence_quality: int = 70
    min_risk_reward_ratio: float = 1.5
    min_confirming_sources: int = 3
    require_quant_sentiment_agreement: bool = True

    # Memory
    qdrant_collection: str = "fip_memory"
    memory_max_vectors: int = 500_000

    # App
    app_env: str = "development"
    log_level: str = "INFO"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    daily_analysis_hour: int = 8
    daily_analysis_minute: int = 0

    disclaimer: str = (
        "Рекомендации — гипотезы для принятия решений. "
        "Система не гарантирует прибыль. "
        "Отсутствие рекомендации — осознанное решение."
    )

    @property
    def allowed_telegram_ids(self) -> set[int]:
        if not self.telegram_allowed_user_ids.strip():
            return set()
        return {int(x.strip()) for x in self.telegram_allowed_user_ids.split(",") if x.strip()}


settings = Settings()

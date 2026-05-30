from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import BigInteger, Boolean, Date, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import (
    AssetType,
    MemoryEntryType,
    PositionStatus,
    PredictionOutcome,
    RecommendationAction,
    RecommendationStatus,
    RiskDecision,
    SourceType,
    TransactionType,
)
from app.models.base import Base, TimestampMixin, new_uuid


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=new_uuid)
    telegram_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    username: Mapped[str | None] = mapped_column(String(255))
    email: Mapped[str | None] = mapped_column(String(255), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    risk_profile: Mapped[dict] = mapped_column(JSONB, default=dict)
    preferences: Mapped[dict] = mapped_column(JSONB, default=dict)


class Asset(Base, TimestampMixin):
    __tablename__ = "assets"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=new_uuid)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    asset_type: Mapped[str] = mapped_column(String(32), nullable=False)
    exchange: Mapped[str | None] = mapped_column(String(64))
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    external_ids: Mapped[dict] = mapped_column(JSONB, default=dict)
    asset_metadata: Mapped[dict] = mapped_column("metadata", JSONB, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Source(Base, TimestampMixin):
    __tablename__ = "sources"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    external_id: Mapped[str | None] = mapped_column(String(255))
    url: Mapped[str | None] = mapped_column(Text)
    source_metadata: Mapped[dict] = mapped_column("metadata", JSONB, default=dict)
    is_tracked: Mapped[bool] = mapped_column(Boolean, default=True)


class SourceScore(Base):
    __tablename__ = "source_scores"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=new_uuid)
    source_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("sources.id"))
    window_days: Mapped[int] = mapped_column(Integer, nullable=False)
    accuracy_score: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    confidence_score: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    reliability_score: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    sample_size: Mapped[int] = mapped_column(Integer, default=0)
    correct_count: Mapped[int] = mapped_column(Integer, default=0)
    incorrect_count: Mapped[int] = mapped_column(Integer, default=0)
    calibration_error: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    rank_position: Mapped[int | None] = mapped_column(Integer)
    computed_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)


class Recommendation(Base, TimestampMixin):
    __tablename__ = "recommendations"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=new_uuid)
    user_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), ForeignKey("users.id"))
    asset_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), ForeignKey("assets.id"))
    run_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)

    daily_verdict: Mapped[str | None] = mapped_column(String(32))
    action: Mapped[str] = mapped_column(String(16), nullable=False, default=RecommendationAction.NO_ACTION)
    no_action_reason: Mapped[str | None] = mapped_column(Text)

    bull_case: Mapped[dict] = mapped_column(JSONB, default=dict)
    base_case: Mapped[dict] = mapped_column(JSONB, default=dict)
    bear_case: Mapped[dict] = mapped_column(JSONB, default=dict)
    investment_thesis: Mapped[str | None] = mapped_column(Text)
    confidence_score: Mapped[int | None] = mapped_column(Integer)
    risk_score: Mapped[int | None] = mapped_column(Integer)
    evidence_quality_score: Mapped[int | None] = mapped_column(Integer)
    risk_reward_ratio: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    suggested_size_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))

    evidence: Mapped[dict] = mapped_column(JSONB, default=dict)
    reasoning_summary: Mapped[str | None] = mapped_column(Text)

    risk_decision: Mapped[str | None] = mapped_column(String(16))
    risk_modifications: Mapped[dict | None] = mapped_column(JSONB)
    risk_veto_reason: Mapped[str | None] = mapped_column(Text)

    status: Mapped[str] = mapped_column(String(32), default=RecommendationStatus.DRAFT)
    expires_at: Mapped[datetime | None] = mapped_column()

    entry_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))
    exit_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))
    realized_pnl: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))
    realized_pnl_pct: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))
    outcome_resolved_at: Mapped[datetime | None] = mapped_column()
    outcome_notes: Mapped[str | None] = mapped_column(Text)


class Position(Base, TimestampMixin):
    __tablename__ = "positions"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=new_uuid)
    user_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("users.id"))
    asset_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("assets.id"))
    recommendation_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), ForeignKey("recommendations.id"))

    status: Mapped[str] = mapped_column(String(16), default=PositionStatus.OPEN)
    quantity: Mapped[Decimal] = mapped_column(Numeric(20, 8), nullable=False)
    avg_entry_price: Mapped[Decimal] = mapped_column(Numeric(20, 8), nullable=False)
    current_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))
    unrealized_pnl: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))
    unrealized_pnl_pct: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))
    stop_loss: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))
    take_profit: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))
    opened_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    closed_at: Mapped[datetime | None] = mapped_column()


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=new_uuid)
    user_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("users.id"))
    asset_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("assets.id"))
    position_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), ForeignKey("positions.id"))
    recommendation_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), ForeignKey("recommendations.id"))
    transaction_type: Mapped[str] = mapped_column(String(16), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(20, 8), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(20, 8), nullable=False)
    total_value: Mapped[Decimal] = mapped_column(Numeric(20, 8), nullable=False)
    fees: Mapped[Decimal] = mapped_column(Numeric(20, 8), default=0)
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    notes: Mapped[str | None] = mapped_column(Text)
    executed_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)


class DailyAnalysis(Base):
    """Ежедневный анализ — всегда создаётся, даже без рекомендации."""

    __tablename__ = "daily_analyses"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=new_uuid)
    user_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), ForeignKey("users.id"))
    analysis_date: Mapped[date] = mapped_column(Date, nullable=False)
    verdict: Mapped[str] = mapped_column(String(32), nullable=False)
    market_summary: Mapped[str] = mapped_column(Text, nullable=False)
    no_action_reason: Mapped[str | None] = mapped_column(Text)
    fear_greed_score: Mapped[int | None] = mapped_column(Integer)
    market_mood: Mapped[str | None] = mapped_column(String(64))
    portfolio_value: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))
    portfolio_daily_change_pct: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))
    recommendation_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), ForeignKey("recommendations.id"))
    evidence: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)


class WeeklyEarningsReport(Base):
    """Еженедельный отчёт о заработке."""

    __tablename__ = "weekly_earnings_reports"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=new_uuid)
    user_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("users.id"))
    week_start: Mapped[date] = mapped_column(Date, nullable=False)
    week_end: Mapped[date] = mapped_column(Date, nullable=False)

    portfolio_start: Mapped[Decimal] = mapped_column(Numeric(20, 8), nullable=False)
    portfolio_end: Mapped[Decimal] = mapped_column(Numeric(20, 8), nullable=False)
    realized_pnl: Mapped[Decimal] = mapped_column(Numeric(20, 8), default=0)
    unrealized_pnl_change: Mapped[Decimal] = mapped_column(Numeric(20, 8), default=0)
    total_pnl: Mapped[Decimal] = mapped_column(Numeric(20, 8), nullable=False)
    total_pnl_pct: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)

    prev_week_pnl: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))
    prev_week_pnl_pct: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))

    trades_closed: Mapped[int] = mapped_column(Integer, default=0)
    trades_won: Mapped[int] = mapped_column(Integer, default=0)
    trades_lost: Mapped[int] = mapped_column(Integer, default=0)
    win_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))

    analysis_cycles: Mapped[int] = mapped_column(Integer, default=0)
    recommendations_created: Mapped[int] = mapped_column(Integer, default=0)
    no_action_count: Mapped[int] = mapped_column(Integer, default=0)
    approved_count: Mapped[int] = mapped_column(Integer, default=0)
    rejected_count: Mapped[int] = mapped_column(Integer, default=0)
    veto_count: Mapped[int] = mapped_column(Integer, default=0)

    lessons_summary: Mapped[str | None] = mapped_column(Text)
    trades_detail: Mapped[dict] = mapped_column(JSONB, default=dict)
    report_text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)


class Lesson(Base):
    __tablename__ = "lessons"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=new_uuid)
    recommendation_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), ForeignKey("recommendations.id"))
    asset_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), ForeignKey("assets.id"))
    what_was_predicted: Mapped[str] = mapped_column(Text, nullable=False)
    what_happened: Mapped[str] = mapped_column(Text, nullable=False)
    signals_that_worked: Mapped[dict] = mapped_column(JSONB, default=list)
    signals_that_failed: Mapped[dict] = mapped_column(JSONB, default=list)
    suggested_changes: Mapped[dict] = mapped_column(JSONB, default=list)
    outcome_classification: Mapped[str] = mapped_column(String(32), nullable=False)
    profit_loss: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))
    profit_loss_pct: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))
    full_analysis: Mapped[str | None] = mapped_column(Text)
    tags: Mapped[dict] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)


class PortfolioSnapshot(Base):
    __tablename__ = "portfolio_snapshots"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=new_uuid)
    user_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("users.id"))
    total_value: Mapped[Decimal] = mapped_column(Numeric(20, 8), nullable=False)
    cash_balance: Mapped[Decimal] = mapped_column(Numeric(20, 8), default=0)
    unrealized_pnl: Mapped[Decimal] = mapped_column(Numeric(20, 8), default=0)
    realized_pnl: Mapped[Decimal] = mapped_column(Numeric(20, 8), default=0)
    total_realized_all_time: Mapped[Decimal] = mapped_column(Numeric(20, 8), default=0)
    win_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    max_drawdown_pct: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))
    open_positions: Mapped[int] = mapped_column(Integer, default=0)
    snapshot_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)


class ApiUsageLog(Base):
    __tablename__ = "api_usage_logs"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=new_uuid)
    run_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    operation: Mapped[str] = mapped_column(String(64), nullable=False)
    agent_name: Mapped[str | None] = mapped_column(String(64))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    estimated_cost: Mapped[Decimal | None] = mapped_column(Numeric(10, 6))
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="success")
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)


class AgentRunLog(Base):
    __tablename__ = "agent_run_logs"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=new_uuid)
    run_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    agent_name: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    input_summary: Mapped[dict | None] = mapped_column(JSONB)
    output_summary: Mapped[dict | None] = mapped_column(JSONB)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    completed_at: Mapped[datetime | None] = mapped_column()


class MemoryIndex(Base):
    __tablename__ = "memory_index"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=new_uuid)
    qdrant_point_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), unique=True, nullable=False)
    entry_type: Mapped[str] = mapped_column(String(32), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    title: Mapped[str | None] = mapped_column(String(512))
    summary: Mapped[str | None] = mapped_column(Text)
    asset_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), ForeignKey("assets.id"))
    recommendation_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), ForeignKey("recommendations.id"))
    source_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), ForeignKey("sources.id"))
    tags: Mapped[dict] = mapped_column(JSONB, default=list)
    memory_metadata: Mapped[dict] = mapped_column("metadata", JSONB, default=dict)
    importance_score: Mapped[Decimal] = mapped_column(Numeric(5, 4), default=0.5)
    access_count: Mapped[int] = mapped_column(Integer, default=0)
    last_accessed_at: Mapped[datetime | None] = mapped_column()
    is_compressed: Mapped[bool] = mapped_column(Boolean, default=False)
    parent_memory_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), ForeignKey("memory_index.id"))
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    expires_at: Mapped[datetime | None] = mapped_column()

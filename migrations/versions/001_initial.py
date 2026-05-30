"""Initial schema with conservative decision support."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("telegram_id", sa.BigInteger(), unique=True),
        sa.Column("username", sa.String(255)),
        sa.Column("email", sa.String(255), unique=True),
        sa.Column("is_active", sa.Boolean(), server_default="true"),
        sa.Column("risk_profile", postgresql.JSONB(), server_default="{}"),
        sa.Column("preferences", postgresql.JSONB(), server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "assets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("symbol", sa.String(32), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("asset_type", sa.String(32), nullable=False),
        sa.Column("exchange", sa.String(64)),
        sa.Column("currency", sa.String(8), server_default="USD"),
        sa.Column("external_ids", postgresql.JSONB(), server_default="{}"),
        sa.Column("metadata", postgresql.JSONB(), server_default="{}"),
        sa.Column("is_active", sa.Boolean(), server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("source_type", sa.String(32), nullable=False),
        sa.Column("external_id", sa.String(255)),
        sa.Column("url", sa.Text()),
        sa.Column("metadata", postgresql.JSONB(), server_default="{}"),
        sa.Column("is_tracked", sa.Boolean(), server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "recommendations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id")),
        sa.Column("asset_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assets.id")),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("daily_verdict", sa.String(32)),
        sa.Column("action", sa.String(16), nullable=False, server_default="no_action"),
        sa.Column("no_action_reason", sa.Text()),
        sa.Column("bull_case", postgresql.JSONB(), server_default="{}"),
        sa.Column("base_case", postgresql.JSONB(), server_default="{}"),
        sa.Column("bear_case", postgresql.JSONB(), server_default="{}"),
        sa.Column("investment_thesis", sa.Text()),
        sa.Column("confidence_score", sa.Integer()),
        sa.Column("risk_score", sa.Integer()),
        sa.Column("evidence_quality_score", sa.Integer()),
        sa.Column("risk_reward_ratio", sa.Numeric(6, 2)),
        sa.Column("suggested_size_pct", sa.Numeric(5, 2)),
        sa.Column("evidence", postgresql.JSONB(), server_default="{}"),
        sa.Column("reasoning_summary", sa.Text()),
        sa.Column("risk_decision", sa.String(16)),
        sa.Column("risk_modifications", postgresql.JSONB()),
        sa.Column("risk_veto_reason", sa.Text()),
        sa.Column("status", sa.String(32), server_default="draft"),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.Column("entry_price", sa.Numeric(20, 8)),
        sa.Column("exit_price", sa.Numeric(20, 8)),
        sa.Column("realized_pnl", sa.Numeric(20, 8)),
        sa.Column("realized_pnl_pct", sa.Numeric(8, 4)),
        sa.Column("outcome_resolved_at", sa.DateTime(timezone=True)),
        sa.Column("outcome_notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "daily_analyses",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id")),
        sa.Column("analysis_date", sa.Date(), nullable=False),
        sa.Column("verdict", sa.String(32), nullable=False),
        sa.Column("market_summary", sa.Text(), nullable=False),
        sa.Column("no_action_reason", sa.Text()),
        sa.Column("fear_greed_score", sa.Integer()),
        sa.Column("market_mood", sa.String(64)),
        sa.Column("portfolio_value", sa.Numeric(20, 8)),
        sa.Column("portfolio_daily_change_pct", sa.Numeric(8, 4)),
        sa.Column("recommendation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("recommendations.id")),
        sa.Column("evidence", postgresql.JSONB(), server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "weekly_earnings_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("week_end", sa.Date(), nullable=False),
        sa.Column("portfolio_start", sa.Numeric(20, 8), nullable=False),
        sa.Column("portfolio_end", sa.Numeric(20, 8), nullable=False),
        sa.Column("realized_pnl", sa.Numeric(20, 8), server_default="0"),
        sa.Column("unrealized_pnl_change", sa.Numeric(20, 8), server_default="0"),
        sa.Column("total_pnl", sa.Numeric(20, 8), nullable=False),
        sa.Column("total_pnl_pct", sa.Numeric(8, 4), nullable=False),
        sa.Column("prev_week_pnl", sa.Numeric(20, 8)),
        sa.Column("prev_week_pnl_pct", sa.Numeric(8, 4)),
        sa.Column("trades_closed", sa.Integer(), server_default="0"),
        sa.Column("trades_won", sa.Integer(), server_default="0"),
        sa.Column("trades_lost", sa.Integer(), server_default="0"),
        sa.Column("win_rate", sa.Numeric(5, 4)),
        sa.Column("analysis_cycles", sa.Integer(), server_default="0"),
        sa.Column("recommendations_created", sa.Integer(), server_default="0"),
        sa.Column("no_action_count", sa.Integer(), server_default="0"),
        sa.Column("approved_count", sa.Integer(), server_default="0"),
        sa.Column("rejected_count", sa.Integer(), server_default="0"),
        sa.Column("veto_count", sa.Integer(), server_default="0"),
        sa.Column("lessons_summary", sa.Text()),
        sa.Column("trades_detail", postgresql.JSONB(), server_default="{}"),
        sa.Column("report_text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "positions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("asset_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assets.id"), nullable=False),
        sa.Column("recommendation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("recommendations.id")),
        sa.Column("status", sa.String(16), server_default="open"),
        sa.Column("quantity", sa.Numeric(20, 8), nullable=False),
        sa.Column("avg_entry_price", sa.Numeric(20, 8), nullable=False),
        sa.Column("current_price", sa.Numeric(20, 8)),
        sa.Column("unrealized_pnl", sa.Numeric(20, 8)),
        sa.Column("unrealized_pnl_pct", sa.Numeric(8, 4)),
        sa.Column("stop_loss", sa.Numeric(20, 8)),
        sa.Column("take_profit", sa.Numeric(20, 8)),
        sa.Column("opened_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "lessons",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("recommendation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("recommendations.id")),
        sa.Column("asset_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assets.id")),
        sa.Column("what_was_predicted", sa.Text(), nullable=False),
        sa.Column("what_happened", sa.Text(), nullable=False),
        sa.Column("signals_that_worked", postgresql.JSONB(), server_default="[]"),
        sa.Column("signals_that_failed", postgresql.JSONB(), server_default="[]"),
        sa.Column("suggested_changes", postgresql.JSONB(), server_default="[]"),
        sa.Column("outcome_classification", sa.String(32), nullable=False),
        sa.Column("profit_loss", sa.Numeric(20, 8)),
        sa.Column("profit_loss_pct", sa.Numeric(8, 4)),
        sa.Column("full_analysis", sa.Text()),
        sa.Column("tags", postgresql.JSONB(), server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("lessons")
    op.drop_table("positions")
    op.drop_table("weekly_earnings_reports")
    op.drop_table("daily_analyses")
    op.drop_table("recommendations")
    op.drop_table("sources")
    op.drop_table("assets")
    op.drop_table("users")

-- Financial Intelligence Platform — PostgreSQL Schema (v1.0)
-- Requires: PostgreSQL 16+, pgvector optional (v2), uuid-ossp or pgcrypto

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ============================================================================
-- ENUMS
-- ============================================================================

CREATE TYPE asset_type AS ENUM (
    'crypto',
    'stock',
    'prediction_market',
    'etf',
    'commodity',
    'other'
);

CREATE TYPE recommendation_status AS ENUM (
    'draft',
    'pending_approval',
    'approved',
    'rejected',
    'executed',
    'expired',
    'closed_win',
    'closed_loss',
    'closed_neutral',
    'vetoed'
);

CREATE TYPE transaction_type AS ENUM (
    'buy',
    'sell',
    'deposit',
    'withdrawal',
    'fee',
    'dividend'
);

CREATE TYPE position_status AS ENUM (
    'open',
    'closed',
    'partial'
);

CREATE TYPE source_type AS ENUM (
    'analyst',
    'influencer',
    'media',
    'ai_model',
    'institution',
    'social'
);

CREATE TYPE prediction_outcome AS ENUM (
    'pending',
    'correct',
    'partially_correct',
    'incorrect',
    'expired'
);

CREATE TYPE memory_entry_type AS ENUM (
    'market_observation',
    'prediction',
    'recommendation',
    'lesson',
    'source_ranking',
    'strategy_note'
);

CREATE TYPE risk_decision AS ENUM (
    'approved',
    'modified',
    'vetoed'
);

-- ============================================================================
-- USERS
-- ============================================================================

CREATE TABLE users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    telegram_id     BIGINT UNIQUE,
    username        VARCHAR(255),
    email           VARCHAR(255) UNIQUE,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    risk_profile    JSONB NOT NULL DEFAULT '{"max_position_pct": 10, "max_risk_score": 70}',
    preferences     JSONB NOT NULL DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_users_telegram_id ON users (telegram_id);

-- ============================================================================
-- ASSETS
-- ============================================================================

CREATE TABLE assets (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    symbol          VARCHAR(32) NOT NULL,
    name            VARCHAR(255) NOT NULL,
    asset_type      asset_type NOT NULL,
    exchange        VARCHAR(64),
    currency        VARCHAR(8) NOT NULL DEFAULT 'USD',
    external_ids    JSONB NOT NULL DEFAULT '{}',  -- {"coingecko": "bitcoin", "polygon": "X:BTCUSD"}
    metadata        JSONB NOT NULL DEFAULT '{}',
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_assets_symbol_type UNIQUE (symbol, asset_type)
);

CREATE INDEX idx_assets_symbol ON assets (symbol);
CREATE INDEX idx_assets_type ON assets (asset_type);

-- ============================================================================
-- SOURCES (analysts, media, influencers, AI models)
-- ============================================================================

CREATE TABLE sources (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name            VARCHAR(255) NOT NULL,
    source_type     source_type NOT NULL,
    external_id     VARCHAR(255),
    url             TEXT,
    metadata        JSONB NOT NULL DEFAULT '{}',
    is_tracked      BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_sources_name_type UNIQUE (name, source_type)
);

CREATE INDEX idx_sources_type ON sources (source_type);

-- ============================================================================
-- SOURCE SCORES (reputation tracking)
-- ============================================================================

CREATE TABLE source_scores (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_id           UUID NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    window_days         INTEGER NOT NULL,  -- 7, 30, 90, 0 (= all-time)
    accuracy_score      NUMERIC(5, 4) NOT NULL CHECK (accuracy_score BETWEEN 0 AND 1),
    confidence_score    NUMERIC(5, 4) NOT NULL CHECK (confidence_score BETWEEN 0 AND 1),
    reliability_score   NUMERIC(5, 4) NOT NULL CHECK (reliability_score BETWEEN 0 AND 1),
    sample_size         INTEGER NOT NULL DEFAULT 0,
    correct_count       INTEGER NOT NULL DEFAULT 0,
    incorrect_count     INTEGER NOT NULL DEFAULT 0,
    calibration_error   NUMERIC(5, 4),  -- Brier score or similar
    rank_position       INTEGER,
    computed_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_source_scores_window UNIQUE (source_id, window_days)
);

CREATE INDEX idx_source_scores_rank ON source_scores (window_days, rank_position);
CREATE INDEX idx_source_scores_reliability ON source_scores (reliability_score DESC);

-- ============================================================================
-- PREDICTIONS (individual forecasts for reputation scoring)
-- ============================================================================

CREATE TABLE predictions (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_id           UUID NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    asset_id            UUID REFERENCES assets(id) ON DELETE SET NULL,
    predicted_direction VARCHAR(16),  -- bullish, bearish, neutral
    predicted_target    NUMERIC(20, 8),
    predicted_timeframe VARCHAR(32),  -- 1d, 1w, 1m, 3m
    confidence          NUMERIC(5, 4) CHECK (confidence BETWEEN 0 AND 1),
    raw_text            TEXT,
    evidence_urls       JSONB NOT NULL DEFAULT '[]',
    outcome             prediction_outcome NOT NULL DEFAULT 'pending',
    actual_result       JSONB,
    resolved_at         TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_predictions_source ON predictions (source_id);
CREATE INDEX idx_predictions_outcome ON predictions (outcome);
CREATE INDEX idx_predictions_created ON predictions (created_at DESC);

-- ============================================================================
-- MARKET EVENTS
-- ============================================================================

CREATE TABLE market_events (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    asset_id        UUID REFERENCES assets(id) ON DELETE SET NULL,
    event_type      VARCHAR(64) NOT NULL,  -- earnings, halving, regulation, etc.
    title           VARCHAR(512) NOT NULL,
    description     TEXT,
    severity        SMALLINT NOT NULL CHECK (severity BETWEEN 1 AND 5),
    source_urls     JSONB NOT NULL DEFAULT '[]',
    event_at        TIMESTAMPTZ,
    detected_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    metadata        JSONB NOT NULL DEFAULT '{}'
);

CREATE INDEX idx_market_events_asset ON market_events (asset_id);
CREATE INDEX idx_market_events_detected ON market_events (detected_at DESC);
CREATE INDEX idx_market_events_type ON market_events (event_type);

-- ============================================================================
-- RECOMMENDATIONS (core output of Strategy + Risk Manager)
-- ============================================================================

CREATE TABLE recommendations (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             UUID REFERENCES users(id) ON DELETE SET NULL,
    asset_id            UUID NOT NULL REFERENCES assets(id) ON DELETE RESTRICT,
    run_id              UUID NOT NULL,  -- correlates agent orchestration run

    -- Strategy Agent output
    action              VARCHAR(16) NOT NULL,  -- buy, sell, hold, reduce, watch
    bull_case           JSONB NOT NULL,        -- {probability, thesis, targets}
    base_case           JSONB NOT NULL,
    bear_case           JSONB NOT NULL,
    investment_thesis   TEXT NOT NULL,
    confidence_score    SMALLINT NOT NULL CHECK (confidence_score BETWEEN 0 AND 100),
    risk_score          SMALLINT NOT NULL CHECK (risk_score BETWEEN 0 AND 100),
    suggested_size_pct  NUMERIC(5, 2),

    -- Evidence bundle references
    evidence            JSONB NOT NULL DEFAULT '{}',  -- agent output IDs, memory refs
    reasoning_summary   TEXT,

    -- Risk Manager output
    risk_decision       risk_decision,
    risk_modifications  JSONB,  -- adjusted size, added stop-loss, etc.
    risk_veto_reason    TEXT,

    status              recommendation_status NOT NULL DEFAULT 'draft',
    expires_at          TIMESTAMPTZ,

    -- Outcome tracking (Learning System)
    entry_price         NUMERIC(20, 8),
    exit_price          NUMERIC(20, 8),
    realized_pnl        NUMERIC(20, 8),
    realized_pnl_pct    NUMERIC(8, 4),
    outcome_resolved_at TIMESTAMPTZ,
    outcome_notes       TEXT,

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_recommendations_status ON recommendations (status);
CREATE INDEX idx_recommendations_user ON recommendations (user_id);
CREATE INDEX idx_recommendations_asset ON recommendations (asset_id);
CREATE INDEX idx_recommendations_run ON recommendations (run_id);
CREATE INDEX idx_recommendations_created ON recommendations (created_at DESC);

-- ============================================================================
-- POSITIONS
-- ============================================================================

CREATE TABLE positions (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    asset_id            UUID NOT NULL REFERENCES assets(id) ON DELETE RESTRICT,
    recommendation_id   UUID REFERENCES recommendations(id) ON DELETE SET NULL,

    status              position_status NOT NULL DEFAULT 'open',
    quantity            NUMERIC(20, 8) NOT NULL,
    avg_entry_price     NUMERIC(20, 8) NOT NULL,
    current_price       NUMERIC(20, 8),
    unrealized_pnl      NUMERIC(20, 8),
    unrealized_pnl_pct  NUMERIC(8, 4),
    stop_loss           NUMERIC(20, 8),
    take_profit         NUMERIC(20, 8),

    opened_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    closed_at           TIMESTAMPTZ,
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_positions_user ON positions (user_id);
CREATE INDEX idx_positions_status ON positions (status);
CREATE INDEX idx_positions_asset ON positions (asset_id);

-- ============================================================================
-- TRANSACTIONS
-- ============================================================================

CREATE TABLE transactions (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    asset_id            UUID NOT NULL REFERENCES assets(id) ON DELETE RESTRICT,
    position_id         UUID REFERENCES positions(id) ON DELETE SET NULL,
    recommendation_id   UUID REFERENCES recommendations(id) ON DELETE SET NULL,

    transaction_type    transaction_type NOT NULL,
    quantity            NUMERIC(20, 8) NOT NULL,
    price               NUMERIC(20, 8) NOT NULL,
    total_value         NUMERIC(20, 8) NOT NULL,
    fees                NUMERIC(20, 8) NOT NULL DEFAULT 0,
    currency            VARCHAR(8) NOT NULL DEFAULT 'USD',
    notes               TEXT,
    executed_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_transactions_user ON transactions (user_id);
CREATE INDEX idx_transactions_asset ON transactions (asset_id);
CREATE INDEX idx_transactions_executed ON transactions (executed_at DESC);

-- ============================================================================
-- LESSONS (memory-based learning output)
-- ============================================================================

CREATE TABLE lessons (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    recommendation_id       UUID REFERENCES recommendations(id) ON DELETE SET NULL,
    asset_id                UUID REFERENCES assets(id) ON DELETE SET NULL,

    -- Post-analysis Q&A
    what_was_predicted      TEXT NOT NULL,
    what_happened           TEXT NOT NULL,
    signals_that_worked     JSONB NOT NULL DEFAULT '[]',
    signals_that_failed     JSONB NOT NULL DEFAULT '[]',
    suggested_changes       JSONB NOT NULL DEFAULT '[]',

    outcome_classification  VARCHAR(32) NOT NULL,  -- success, failure, mixed
    profit_loss             NUMERIC(20, 8),
    profit_loss_pct         NUMERIC(8, 4),

    full_analysis           TEXT,
    tags                    JSONB NOT NULL DEFAULT '[]',

    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_lessons_recommendation ON lessons (recommendation_id);
CREATE INDEX idx_lessons_outcome ON lessons (outcome_classification);
CREATE INDEX idx_lessons_created ON lessons (created_at DESC);

-- ============================================================================
-- MEMORY INDEX (PostgreSQL metadata for Qdrant vectors)
-- ============================================================================

CREATE TABLE memory_index (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    qdrant_point_id     UUID NOT NULL UNIQUE,
    entry_type          memory_entry_type NOT NULL,
    content_hash        VARCHAR(64) NOT NULL,  -- SHA-256 for deduplication
    title               VARCHAR(512),
    summary             TEXT,
    asset_id            UUID REFERENCES assets(id) ON DELETE SET NULL,
    recommendation_id   UUID REFERENCES recommendations(id) ON DELETE SET NULL,
    source_id           UUID REFERENCES sources(id) ON DELETE SET NULL,
    tags                JSONB NOT NULL DEFAULT '[]',
    metadata            JSONB NOT NULL DEFAULT '{}',
    importance_score    NUMERIC(5, 4) NOT NULL DEFAULT 0.5,
    access_count        INTEGER NOT NULL DEFAULT 0,
    last_accessed_at    TIMESTAMPTZ,
    is_compressed       BOOLEAN NOT NULL DEFAULT FALSE,
    parent_memory_id    UUID REFERENCES memory_index(id) ON DELETE SET NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at          TIMESTAMPTZ,

    CONSTRAINT uq_memory_content_hash UNIQUE (content_hash)
);

CREATE INDEX idx_memory_index_type ON memory_index (entry_type);
CREATE INDEX idx_memory_index_hash ON memory_index (content_hash);
CREATE INDEX idx_memory_index_asset ON memory_index (asset_id);
CREATE INDEX idx_memory_index_importance ON memory_index (importance_score DESC);
CREATE INDEX idx_memory_index_created ON memory_index (created_at DESC);

-- ============================================================================
-- API USAGE LOGS (cost & observability)
-- ============================================================================

CREATE TABLE api_usage_logs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id          UUID,
    provider        VARCHAR(32) NOT NULL,  -- tavily, deepseek, anthropic
    operation       VARCHAR(64) NOT NULL,
    agent_name      VARCHAR(64),
    input_tokens    INTEGER,
    output_tokens   INTEGER,
    estimated_cost  NUMERIC(10, 6),
    latency_ms      INTEGER,
    status          VARCHAR(16) NOT NULL DEFAULT 'success',
    error_message   TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_api_usage_provider ON api_usage_logs (provider, created_at DESC);
CREATE INDEX idx_api_usage_run ON api_usage_logs (run_id);

-- ============================================================================
-- AGENT RUN LOGS (activity tracking)
-- ============================================================================

CREATE TABLE agent_run_logs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id          UUID NOT NULL,
    agent_name      VARCHAR(64) NOT NULL,
    status          VARCHAR(16) NOT NULL,  -- started, completed, failed, skipped
    input_summary   JSONB,
    output_summary  JSONB,
    duration_ms     INTEGER,
    error_message   TEXT,
    started_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at    TIMESTAMPTZ
);

CREATE INDEX idx_agent_runs_run_id ON agent_run_logs (run_id);
CREATE INDEX idx_agent_runs_agent ON agent_run_logs (agent_name, started_at DESC);

-- ============================================================================
-- PORTFOLIO SNAPSHOTS (historical performance)
-- ============================================================================

CREATE TABLE portfolio_snapshots (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    total_value         NUMERIC(20, 8) NOT NULL,
    cash_balance        NUMERIC(20, 8) NOT NULL DEFAULT 0,
    unrealized_pnl      NUMERIC(20, 8) NOT NULL DEFAULT 0,
    realized_pnl        NUMERIC(20, 8) NOT NULL DEFAULT 0,
    win_rate            NUMERIC(5, 4),
    max_drawdown_pct    NUMERIC(8, 4),
    open_positions      INTEGER NOT NULL DEFAULT 0,
    snapshot_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_portfolio_snapshots_user ON portfolio_snapshots (user_id, snapshot_at DESC);

-- ============================================================================
-- TRIGGERS: updated_at
-- ============================================================================

CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_users_updated_at
    BEFORE UPDATE ON users FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER trg_assets_updated_at
    BEFORE UPDATE ON assets FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER trg_sources_updated_at
    BEFORE UPDATE ON sources FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER trg_recommendations_updated_at
    BEFORE UPDATE ON recommendations FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER trg_positions_updated_at
    BEFORE UPDATE ON positions FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- ============================================================================
-- VIEWS
-- ============================================================================

CREATE VIEW v_active_recommendations AS
SELECT
    r.*,
    a.symbol,
    a.name AS asset_name,
    a.asset_type
FROM recommendations r
JOIN assets a ON a.id = r.asset_id
WHERE r.status IN ('pending_approval', 'approved', 'executed');

CREATE VIEW v_portfolio_summary AS
SELECT
    p.user_id,
    COUNT(*) FILTER (WHERE p.status = 'open') AS open_positions,
    COALESCE(SUM(p.unrealized_pnl) FILTER (WHERE p.status = 'open'), 0) AS total_unrealized_pnl,
    COALESCE(SUM(p.quantity * p.avg_entry_price) FILTER (WHERE p.status = 'open'), 0) AS total_invested
FROM positions p
GROUP BY p.user_id;

CREATE VIEW v_source_rankings AS
SELECT
    s.id,
    s.name,
    s.source_type,
    ss.window_days,
    ss.accuracy_score,
    ss.reliability_score,
    ss.sample_size,
    ss.rank_position
FROM sources s
JOIN source_scores ss ON ss.source_id = s.id
WHERE ss.window_days = 30
ORDER BY ss.rank_position NULLS LAST;

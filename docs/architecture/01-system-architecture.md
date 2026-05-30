# Financial Intelligence Platform — System Architecture

> **Status:** Architecture proposal (v1.0) — pending approval before implementation  
> **Disclaimer:** This platform improves decision quality and risk management. It does **not** guarantee profits.

---

## 1. Executive Summary

The Financial Intelligence Platform (FIP) is a persistent, multi-agent system that ingests market data, news, sentiment, and analyst signals; synthesizes evidence through a tiered model pipeline; generates risk-adjusted investment hypotheses; tracks outcomes; and learns via memory-based feedback loops.

### Design Principles

| Principle | Implementation |
|-----------|----------------|
| **No profit guarantees** | All outputs labeled as hypotheses with confidence/risk scores |
| **Risk-first** | Risk Manager Agent has veto authority on every recommendation |
| **Evidence pipeline** | Raw search never reaches Claude — Tavily → DeepSeek → Claude |
| **Memory-based learning** | No model training; lessons stored in Qdrant + PostgreSQL |
| **Modularity** | Domain-separated packages, injectable agents, swappable providers |
| **Observability** | Structured logs, Prometheus metrics, cost/usage tracking |
| **Secrets isolation** | All credentials in `.env`; never committed |

---

## 2. High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           EXTERNAL DATA SOURCES                              │
│  Crypto APIs │ Stock APIs │ Prediction Markets │ News │ Social │ Analysts   │
└──────────────────────────────────┬──────────────────────────────────────────┘
                                   │
┌──────────────────────────────────▼──────────────────────────────────────────┐
│                         INGESTION & SCHEDULER LAYER                          │
│                    APScheduler │ FastAPI Background Tasks                      │
└──────────────────────────────────┬──────────────────────────────────────────┘
                                   │
┌──────────────────────────────────▼──────────────────────────────────────────┐
│                         LANGGRAPH ORCHESTRATION                              │
│                                                                              │
│  ┌─────────────┐  ┌──────────────┐  ┌─────────────┐  ┌─────────────┐        │
│  │  Research   │  │ Reputation   │  │  Sentiment  │  │    Quant    │        │
│  │   Agent     │  │   Agent      │  │   Agent     │  │   Agent     │        │
│  └──────┬──────┘  └──────┬───────┘  └──────┬──────┘  └──────┬──────┘        │
│         │                │                 │                │               │
│         └────────────────┴────────┬────────┴────────────────┘               │
│                                   ▼                                          │
│                          ┌─────────────────┐                                 │
│                          │ Strategy Agent  │  ← Claude (reasoning only)       │
│                          │  (DeepSeek pre) │                                 │
│                          └────────┬────────┘                                 │
│                                   ▼                                          │
│                          ┌─────────────────┐                                 │
│                          │ Risk Manager    │  ← Veto / position limits        │
│                          │     Agent       │                                 │
│                          └────────┬────────┘                                 │
│                                   ▼                                          │
│                          ┌─────────────────┐                                 │
│                          │ Portfolio Agent │  ← PostgreSQL persistence      │
│                          └────────┬────────┘                                 │
│                                   ▼                                          │
│                          ┌─────────────────┐                                 │
│                          │ Learning System │  ← Post-outcome analysis         │
│                          └─────────────────┘                                 │
└──────────────────────────────────┬──────────────────────────────────────────┘
                                   │
┌──────────────────────────────────▼──────────────────────────────────────────┐
│                              PERSISTENCE LAYER                               │
│         PostgreSQL (relational) │ Redis (cache/queue) │ Qdrant (vectors)     │
└──────────────────────────────────┬──────────────────────────────────────────┘
                                   │
┌──────────────────────────────────▼──────────────────────────────────────────┐
│                           DELIVERY & OBSERVABILITY                           │
│              Telegram Bot (aiogram) │ REST API │ Metrics │ Logging           │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Component Layers

### 3.1 API Layer (`app/api/`)

- **FastAPI** application with versioned routes (`/api/v1/`)
- JWT or API-key auth for admin endpoints
- Health checks, metrics export, webhook receivers
- Async request handling with dependency injection

### 3.2 Orchestration Layer (`app/orchestration/`)

- **LangGraph** state machine defining agent execution order
- Shared `AgentContext` dataclass passed between nodes
- Conditional edges: e.g., Risk Manager veto → skip Portfolio update
- Retry policies and circuit breakers per external provider

### 3.3 Agent Layer (`app/agents/`)

Each agent is a self-contained module with:
- `protocol.py` — interface definition
- `agent.py` — LangGraph node implementation
- `schemas.py` — Pydantic I/O models
- `prompts/` — versioned prompt templates (Strategy Agent only uses Claude)

### 3.4 Provider Layer (`app/providers/`)

| Provider | Role | Used By |
|----------|------|---------|
| **Tavily** | Web search, news retrieval | Research Agent |
| **DeepSeek** | Summarize, classify, filter, sentiment prep | Research → Strategy pipeline |
| **Claude** | Strategic reasoning, thesis, scenarios | Strategy Agent only |
| **Market APIs** | Price/volume data | Quant Agent, Portfolio Agent |

### 3.5 Data Layer

| Store | Purpose | TTL / Retention |
|-------|---------|-----------------|
| **PostgreSQL** | Users, positions, recommendations, scores, lessons | Permanent |
| **Redis** | Session cache, rate limits, job locks, hot quotes | Minutes–hours |
| **Qdrant** | Semantic memory (~2GB logical target) | Tiered compression |

### 3.6 Delivery Layer

- **Telegram Bot** — primary user interface for reports and approvals
- **Scheduled jobs** — daily market summary, weekly performance review

---

## 4. Model Routing Pipeline

```
┌──────────┐     ┌───────────┐     ┌─────────┐     ┌──────────────┐
│  Tavily  │ ──► │ DeepSeek  │ ──► │ Claude  │ ──► │ Risk Manager │
│  (raw)   │     │ (filter)  │     │ (reason)│     │   (veto)     │
└──────────┘     └───────────┘     └─────────┘     └──────────────┘
```

**Hard rule:** Claude receives only DeepSeek-processed, structured evidence bundles — never raw Tavily payloads.

### DeepSeek preprocessing responsibilities

1. Deduplicate and cluster similar articles
2. Extract entities (tickers, assets, events)
3. Classify relevance and urgency
4. Summarize to token budget (~2–4K per bundle)
5. Flag contradictions across sources
6. Produce structured JSON for Strategy Agent input

### Claude responsibilities (Strategy Agent only)

1. Synthesize bull/base/bear scenarios
2. Assign probability estimates (must sum to 100%)
3. Generate investment thesis with explicit assumptions
4. Output confidence score (0–100) and risk score (0–100)
5. Never assert guaranteed returns

---

## 5. Agent Specifications

### 5.1 Research Agent

- **Input:** Asset watchlist, time window, event triggers
- **Output:** `ResearchBundle` — structured raw findings (not decisions)
- **Tools:** Tavily search, market data connectors
- **Schedule:** Continuous (crypto/stocks), hourly (news), on-demand (events)

### 5.2 Reputation Agent

- **Input:** Predictions from `predictions` table, resolved outcomes
- **Output:** Updated `source_scores`, trust rankings
- **Logic:** Rolling accuracy windows (7d, 30d, 90d, all-time)
- **Metrics:** accuracy_score, confidence_calibration, sample_size

### 5.3 Sentiment Agent

- **Input:** Social feeds, news summaries (from DeepSeek), market indicators
- **Output:** `SentimentReport` — bullish/bearish/fear/greed/excitement scores
- **Model:** DeepSeek for classification; no Claude

### 5.4 Quant Agent

- **Input:** OHLCV data, order book snapshots (where available)
- **Output:** `QuantSignals` — trend, momentum, volatility, volume anomalies
- **Logic:** Pure computation + optional DeepSeek for narrative summary

### 5.5 Strategy Agent

- **Input:** All agent outputs + memory retrieval (top-K similar past cases)
- **Output:** `RecommendationDraft` with bull/base/bear cases
- **Model:** Claude only
- **Constraint:** Must cite evidence IDs from upstream agents

### 5.6 Risk Manager Agent (Mandatory)

- **Input:** `RecommendationDraft`, current portfolio state, risk config
- **Output:** `RiskDecision` — APPROVED | MODIFIED | VETOED
- **Rules:**
  - Max single position: configurable % of portfolio (default 10%)
  - Max sector/asset-class concentration: 25%
  - Min diversification: ≥3 uncorrelated positions for new adds
  - Max portfolio risk score threshold: 70
  - Veto if confidence < 40 AND risk > 60

### 5.7 Portfolio Agent

- **Input:** Approved recommendations, market prices, user transactions
- **Output:** Updated positions, P&L snapshots, performance metrics
- **Storage:** PostgreSQL only (source of truth)

### 5.8 Learning System

- **Trigger:** Outcome resolution (price target hit, stop-loss, time expiry)
- **Process:** Post-mortem analysis via DeepSeek → store lesson in Qdrant + `lessons` table
- **No training:** Retrieval-augmented improvement only

---

## 6. Execution Flows

### 6.1 Scheduled Research Cycle (every 15 min)

```
Scheduler → Research Agent → [parallel: Sentiment, Quant, Reputation]
         → Merge context → Strategy Agent → Risk Manager → Store recommendation
         → Notify Telegram (if actionable)
```

### 6.2 User Approval Flow

```
Telegram /approve {id} → Validate pending recommendation → Portfolio Agent
                       → Create position/transaction → Confirm via Telegram
Telegram /reject {id}  → Mark rejected → Log for learning
```

### 6.3 Outcome Resolution (daily)

```
Portfolio Agent → Detect closed/expired recommendations
               → Learning System post-analysis
               → Reputation Agent score update
               → Memory compression if needed
```

---

## 7. Infrastructure (Docker Compose)

```yaml
services:
  api:          # FastAPI + LangGraph workers
  telegram:     # aiogram bot (separate process)
  scheduler:    # APScheduler worker
  postgres:     # PostgreSQL 16
  redis:        # Redis 7
  qdrant:       # Qdrant latest
  prometheus:   # Metrics (optional v1)
  grafana:      # Dashboards (optional v1)
```

### Network topology

- Internal Docker network for service-to-service communication
- Only `api` and `telegram` expose ports (configurable)
- PostgreSQL/Redis/Qdrant not exposed externally in production

---

## 8. Security Architecture

| Concern | Mitigation |
|---------|------------|
| API keys | `.env` + Docker secrets; validated at startup |
| Telegram auth | Whitelist `TELEGRAM_ALLOWED_USER_IDS` |
| SQL injection | SQLAlchemy ORM + parameterized queries |
| Rate limiting | Redis-backed per-user/per-IP limits |
| Audit trail | All recommendations and vetoes logged immutably |
| Data encryption | TLS in transit; Postgres encryption at rest (ops concern) |

---

## 9. Observability

### Logging

- Structured JSON logs (structlog)
- Correlation ID per agent run (`run_id`)
- Log levels: DEBUG (dev), INFO (prod), ERROR (always)

### Metrics (Prometheus)

- `fip_agent_runs_total{agent, status}`
- `fip_recommendations_total{status}`
- `fip_api_cost_usd_total{provider}`
- `fip_memory_vectors_count`
- `fip_risk_vetoes_total{reason}`

### Cost Tracking

- Token counts per provider call stored in `api_usage_logs` table
- Daily cost aggregation job

---

## 10. Configuration Management

Environment variables (`.env.example`):

```
# Database
DATABASE_URL=
REDIS_URL=
QDRANT_URL=

# Models
TAVILY_API_KEY=
DEEPSEEK_API_KEY=
ANTHROPIC_API_KEY=

# Telegram
TELEGRAM_BOT_TOKEN=
TELEGRAM_ALLOWED_USER_IDS=

# Risk
MAX_POSITION_PCT=10
MAX_CONCENTRATION_PCT=25
MIN_CONFIDENCE_THRESHOLD=40
MAX_RISK_SCORE=70

# Memory
QDRANT_COLLECTION=fip_memory
MEMORY_MAX_VECTORS=500000
MEMORY_COMPRESSION_THRESHOLD=0.85
```

---

## 11. Non-Functional Requirements

| NFR | Target |
|-----|--------|
| Availability | 99.5% (single-node Docker); HA in v2 |
| Research cycle latency | < 3 min p95 |
| API response (read) | < 200ms p95 |
| Memory retrieval | < 100ms p95 |
| Data retention | Recommendations: 7 years; logs: 90 days |

---

## 12. Phased Implementation Plan (Post-Approval)

| Phase | Scope | Duration |
|-------|-------|----------|
| **Phase 1** | Scaffold, DB, Docker, API skeleton, logging | Week 1 |
| **Phase 2** | Research + Quant + Sentiment agents, Tavily/DeepSeek | Week 2 |
| **Phase 3** | Strategy + Risk Manager + LangGraph orchestration | Week 3 |
| **Phase 4** | Portfolio + Learning + Qdrant memory | Week 4 |
| **Phase 5** | Telegram bot + scheduled reports | Week 5 |
| **Phase 6** | Reputation Agent + observability hardening | Week 6 |

---

## 13. Open Questions for Approval

1. **Market data providers:** Which stock/crypto/prediction market APIs? (e.g., Alpha Vantage, CoinGecko, Polymarket)
2. **Multi-user:** Single operator (Telegram whitelist) or multi-tenant from day one?
3. **Paper vs live trading:** Track paper positions only initially?
4. **Claude model:** `claude-sonnet-4-20250514` or specific version preference?
5. **Deployment target:** Local Docker only, or cloud (AWS/GCP) in v1?

---

*Awaiting architecture approval before code implementation begins.*

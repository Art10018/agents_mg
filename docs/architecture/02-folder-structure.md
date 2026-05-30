# Financial Intelligence Platform — Folder Structure

```
financial-intelligence-platform/
│
├── .env.example                    # Template for all secrets (never commit .env)
├── .gitignore
├── README.md
├── pyproject.toml                  # Python 3.12+, dependencies, tool config
├── docker-compose.yml
├── docker-compose.override.yml     # Local dev overrides (gitignored)
├── Dockerfile
├── alembic.ini
│
├── docs/
│   └── architecture/               # This documentation set
│
├── migrations/                     # Alembic migrations
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
│
├── scripts/
│   ├── init_db.sh
│   ├── seed_sources.py             # Seed default analyst/media sources
│   └── run_agent_cycle.py          # Manual trigger for testing
│
├── tests/
│   ├── conftest.py
│   ├── unit/
│   │   ├── agents/
│   │   ├── providers/
│   │   └── services/
│   ├── integration/
│   │   ├── test_api.py
│   │   ├── test_orchestration.py
│   │   └── test_memory.py
│   └── fixtures/
│
└── app/
    ├── __init__.py
    ├── main.py                     # FastAPI entrypoint
    ├── config.py                   # Pydantic Settings from .env
    ├── dependencies.py             # FastAPI DI providers
    │
    ├── api/                        # REST API layer
    │   ├── __init__.py
    │   ├── router.py               # Aggregates v1 routes
    │   └── v1/
    │       ├── __init__.py
    │       ├── health.py
    │       ├── assets.py
    │       ├── recommendations.py
    │       ├── portfolio.py
    │       ├── sources.py
    │       ├── memory.py
    │       ├── agents.py           # Trigger/monitor agent runs
    │       └── metrics.py
    │
    ├── agents/                     # LangGraph agent nodes
    │   ├── __init__.py
    │   ├── base.py                 # BaseAgent protocol, shared utilities
    │   ├── research/
    │   │   ├── __init__.py
    │   │   ├── agent.py
    │   │   ├── schemas.py
    │   │   └── tools.py            # Tavily wrappers
    │   ├── reputation/
    │   │   ├── __init__.py
    │   │   ├── agent.py
    │   │   ├── schemas.py
    │   │   └── scoring.py          # Accuracy/calibration math
    │   ├── sentiment/
    │   │   ├── __init__.py
    │   │   ├── agent.py
    │   │   └── schemas.py
    │   ├── quant/
    │   │   ├── __init__.py
    │   │   ├── agent.py
    │   │   ├── schemas.py
    │   │   └── indicators.py       # TA calculations
    │   ├── strategy/
    │   │   ├── __init__.py
    │   │   ├── agent.py
    │   │   ├── schemas.py
    │   │   └── prompts/
    │   │       ├── system.md
    │   │       └── thesis_template.md
    │   ├── risk_manager/
    │   │   ├── __init__.py
    │   │   ├── agent.py
    │   │   ├── schemas.py
    │   │   └── rules.py            # Position limits, veto logic
    │   └── portfolio/
    │       ├── __init__.py
    │       ├── agent.py
    │       └── schemas.py
    │
    ├── orchestration/              # LangGraph workflows
    │   ├── __init__.py
    │   ├── state.py                # AgentContext, GraphState TypedDict
    │   ├── research_cycle.py       # Main scheduled graph
    │   ├── approval_flow.py        # Post-approval graph
    │   ├── learning_cycle.py       # Outcome resolution graph
    │   └── nodes.py                # Node registration helpers
    │
    ├── learning/                   # Memory-based learning (no training)
    │   ├── __init__.py
    │   ├── outcome_resolver.py
    │   ├── post_analysis.py        # DeepSeek post-mortem
    │   └── schemas.py
    │
    ├── memory/                     # Qdrant semantic memory
    │   ├── __init__.py
    │   ├── client.py               # Qdrant connection wrapper
    │   ├── store.py                # Write operations
    │   ├── retrieve.py             # Semantic search
    │   ├── compression.py          # Dedup + summarization
    │   ├── deduplication.py
    │   └── schemas.py              # MemoryEntry, MemoryType enum
    │
    ├── providers/                  # External API clients
    │   ├── __init__.py
    │   ├── base.py                 # Provider protocol, retry, cost tracking
    │   ├── tavily/
    │   │   ├── __init__.py
    │   │   └── client.py
    │   ├── deepseek/
    │   │   ├── __init__.py
    │   │   ├── client.py
    │   │   └── prompts/            # Summarize, classify, filter templates
    │   ├── anthropic/
    │   │   ├── __init__.py
    │   │   └── client.py
    │   └── markets/
    │       ├── __init__.py
    │       ├── crypto.py           # CoinGecko / exchange API
    │       ├── stocks.py           # Alpha Vantage / Polygon
    │       └── prediction_markets.py
    │
    ├── models/                     # SQLAlchemy ORM models
    │   ├── __init__.py
    │   ├── base.py                 # DeclarativeBase, mixins
    │   ├── user.py
    │   ├── asset.py
    │   ├── position.py
    │   ├── transaction.py
    │   ├── recommendation.py
    │   ├── prediction.py
    │   ├── source.py
    │   ├── source_score.py
    │   ├── market_event.py
    │   ├── lesson.py
    │   ├── memory_index.py
    │   └── api_usage_log.py
    │
    ├── schemas/                    # Pydantic API/domain schemas
    │   ├── __init__.py
    │   ├── common.py
    │   ├── recommendation.py
    │   ├── portfolio.py
    │   └── memory.py
    │
    ├── services/                   # Business logic (DB operations)
    │   ├── __init__.py
    │   ├── recommendation_service.py
    │   ├── portfolio_service.py
    │   ├── source_service.py
    │   ├── lesson_service.py
    │   └── cost_tracking_service.py
    │
    ├── telegram/                   # aiogram bot (separate process entry)
    │   ├── __init__.py
    │   ├── bot.py                  # Bot initialization
    │   ├── main.py                 # `python -m app.telegram.main`
    │   ├── handlers/
    │   │   ├── __init__.py
    │   │   ├── commands.py         # /portfolio, /profit, etc.
    │   │   ├── callbacks.py        # Inline approve/reject buttons
    │   │   └── reports.py          # Scheduled report formatters
    │   ├── keyboards.py
    │   ├── middleware.py           # Auth whitelist
    │   └── notifications.py        # Push alerts to users
    │
    ├── scheduler/                  # APScheduler jobs
    │   ├── __init__.py
    │   ├── main.py                 # `python -m app.scheduler.main`
    │   └── jobs/
    │       ├── research_cycle.py   # Every 15 min
    │       ├── daily_summary.py
    │       ├── weekly_review.py
    │       ├── outcome_resolution.py
    │       └── memory_maintenance.py
    │
    ├── db/                         # Database infrastructure
    │   ├── __init__.py
    │   ├── session.py              # Async session factory
    │   └── redis.py                # Redis client
    │
    └── core/                       # Cross-cutting concerns
        ├── __init__.py
        ├── logging.py              # structlog setup
        ├── metrics.py              # Prometheus instrumentation
        ├── exceptions.py
        ├── constants.py
        └── enums.py                # RecommendationStatus, AssetType, etc.
```

---

## Module Dependency Rules

```
api/          → services/, schemas/          (never agents directly)
telegram/     → services/, schemas/          (never agents directly)
scheduler/    → orchestration/               (triggers graphs)
orchestration/→ agents/, learning/, memory/
agents/       → providers/, memory/, schemas/
services/     → models/, db/
memory/       → providers/deepseek/         (compression embeddings)
providers/    → core/                        (logging, metrics, config)
models/       → db/
```

### Forbidden dependencies

- `providers/` must NOT import from `agents/` or `orchestration/`
- `models/` must NOT import from `agents/` or `providers/`
- Claude client (`providers/anthropic/`) callable ONLY from `agents/strategy/`

---

## Process Architecture

| Process | Entry Command | Responsibility |
|---------|---------------|----------------|
| **API** | `uvicorn app.main:app` | REST endpoints, health, metrics |
| **Telegram** | `python -m app.telegram.main` | User interaction, notifications |
| **Scheduler** | `python -m app.scheduler.main` | Cron jobs, agent cycle triggers |
| **Migrations** | `alembic upgrade head` | Schema management |

All processes share the same Docker image; `docker-compose.yml` defines separate services with different commands.

---

## Key Design Decisions

1. **Separate Telegram/Scheduler processes** — isolates long-running bot polling and cron from API latency
2. **Agents are pure functions over state** — LangGraph nodes receive/update `GraphState`; no global mutable state
3. **Services mediate DB access** — agents call services, not ORM directly (testability)
4. **Prompts as files** — version-controlled, hot-reloadable in dev
5. **Provider abstraction** — swap Tavily/DeepSeek/Claude implementations without touching agents

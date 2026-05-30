# Financial Intelligence Platform — API Design

**Base URL:** `/api/v1`  
**Format:** JSON  
**Auth:** Bearer token (admin) / Telegram-linked user sessions (future)

> All responses include a standard disclaimer header:  
> `X-FIP-Disclaimer: Recommendations are hypotheses for decision support only. No guaranteed profits.`

---

## 1. Common Conventions

### Response Envelope

```json
{
  "success": true,
  "data": { ... },
  "meta": {
    "request_id": "uuid",
    "timestamp": "2026-05-30T12:00:00Z"
  }
}
```

### Error Envelope

```json
{
  "success": false,
  "error": {
    "code": "RISK_VETO",
    "message": "Recommendation vetoed due to concentration limit",
    "details": { "max_allowed_pct": 25, "current_pct": 38 }
  },
  "meta": { "request_id": "uuid" }
}
```

### Pagination

```
GET /resources?page=1&page_size=20&sort=-created_at
```

```json
{
  "data": [...],
  "meta": {
    "page": 1,
    "page_size": 20,
    "total": 142,
    "has_next": true
  }
}
```

---

## 2. Health & System

### `GET /health`

Liveness probe.

**Response 200:**
```json
{
  "status": "healthy",
  "version": "1.0.0",
  "services": {
    "postgres": "up",
    "redis": "up",
    "qdrant": "up"
  }
}
```

### `GET /health/ready`

Readiness probe (checks DB connectivity).

### `GET /metrics`

Prometheus metrics endpoint (internal network only in production).

---

## 3. Assets

### `GET /assets`

List tracked assets.

**Query params:** `asset_type`, `symbol`, `is_active`

**Response:**
```json
{
  "data": [
    {
      "id": "uuid",
      "symbol": "BTC",
      "name": "Bitcoin",
      "asset_type": "crypto",
      "currency": "USD",
      "is_active": true
    }
  ]
}
```

### `POST /assets`

Register a new asset to monitor.

**Request:**
```json
{
  "symbol": "ETH",
  "name": "Ethereum",
  "asset_type": "crypto",
  "external_ids": { "coingecko": "ethereum" }
}
```

### `GET /assets/{asset_id}`

Single asset detail with latest quant signals.

### `GET /assets/{asset_id}/events`

Market events for an asset.

---

## 4. Recommendations

### `GET /recommendations`

List recommendations.

**Query params:**
| Param | Type | Description |
|-------|------|-------------|
| `status` | enum | Filter by status |
| `asset_id` | uuid | Filter by asset |
| `from_date` | datetime | Created after |
| `to_date` | datetime | Created before |
| `min_confidence` | int | Minimum confidence score |

**Response:**
```json
{
  "data": [
    {
      "id": "uuid",
      "asset": { "symbol": "BTC", "name": "Bitcoin" },
      "action": "buy",
      "status": "pending_approval",
      "confidence_score": 72,
      "risk_score": 45,
      "bull_case": {
        "probability": 30,
        "thesis": "...",
        "price_target": 95000
      },
      "base_case": {
        "probability": 50,
        "thesis": "...",
        "price_target": 82000
      },
      "bear_case": {
        "probability": 20,
        "thesis": "...",
        "price_target": 65000
      },
      "investment_thesis": "...",
      "risk_decision": "approved",
      "suggested_size_pct": 5.0,
      "created_at": "2026-05-30T10:00:00Z",
      "expires_at": "2026-06-06T10:00:00Z"
    }
  ]
}
```

### `GET /recommendations/{id}`

Full recommendation with evidence bundle.

**Response includes:**
```json
{
  "evidence": {
    "research_summary": "...",
    "sentiment_scores": { "bullish": 0.65, "bearish": 0.20, "fear": 0.30, "greed": 0.55 },
    "quant_signals": { "trend": "bullish", "momentum": 0.72, "volatility": "medium" },
    "source_rankings_used": ["uuid1", "uuid2"],
    "memory_refs": ["uuid3"]
  },
  "reasoning_summary": "..."
}
```

### `POST /recommendations/{id}/approve`

Approve a pending recommendation (mirrors Telegram `/approve`).

**Request:**
```json
{
  "user_id": "uuid",
  "quantity": 0.5,
  "notes": "Approved via API"
}
```

**Response 200:** Updated recommendation + created position.

### `POST /recommendations/{id}/reject`

Reject a pending recommendation.

**Request:**
```json
{
  "user_id": "uuid",
  "reason": "Risk too high for current portfolio"
}
```

### `POST /recommendations/trigger`

Manually trigger a research cycle (admin).

**Request:**
```json
{
  "watchlist": ["BTC", "ETH", "AAPL"],
  "user_id": "uuid"
}
```

**Response 202:**
```json
{
  "run_id": "uuid",
  "status": "started",
  "message": "Research cycle initiated"
}
```

---

## 5. Portfolio

### `GET /portfolio`

Current portfolio summary for a user.

**Query:** `user_id` (required)

**Response:**
```json
{
  "data": {
    "user_id": "uuid",
    "total_value": 125000.00,
    "cash_balance": 25000.00,
    "total_invested": 100000.00,
    "unrealized_pnl": 8500.00,
    "unrealized_pnl_pct": 8.5,
    "realized_pnl": 3200.00,
    "win_rate": 0.62,
    "max_drawdown_pct": -12.4,
    "open_positions_count": 5
  }
}
```

### `GET /portfolio/positions`

Open and closed positions.

**Query:** `user_id`, `status` (open|closed|all)

### `GET /portfolio/positions/{id}`

Single position with linked recommendation and transactions.

### `GET /portfolio/history`

Portfolio snapshots over time.

**Query:** `user_id`, `from_date`, `to_date`, `interval` (daily|weekly)

**Response:**
```json
{
  "data": [
    {
      "snapshot_at": "2026-05-30T00:00:00Z",
      "total_value": 125000.00,
      "unrealized_pnl": 8500.00,
      "realized_pnl": 3200.00,
      "win_rate": 0.62,
      "max_drawdown_pct": -12.4
    }
  ]
}
```

### `GET /portfolio/profit`

P&L breakdown.

**Query:** `user_id`, `period` (7d|30d|90d|all)

### `GET /portfolio/transactions`

Transaction history.

---

## 6. Sources & Reputation

### `GET /sources`

List tracked sources (analysts, media, influencers).

### `GET /sources/{id}/scores`

Historical accuracy scores across time windows.

**Response:**
```json
{
  "data": {
    "source": { "name": "Analyst X", "source_type": "analyst" },
    "scores": [
      { "window_days": 7, "accuracy_score": 0.72, "sample_size": 5 },
      { "window_days": 30, "accuracy_score": 0.68, "sample_size": 22 },
      { "window_days": 90, "accuracy_score": 0.65, "sample_size": 58 }
    ]
  }
}
```

### `GET /sources/rankings`

Top sources by reliability.

**Query:** `window_days` (default 30), `source_type`, `limit`

### `POST /sources`

Register a new source to track.

### `GET /sources/{id}/predictions`

Prediction history for a source.

---

## 7. Memory

### `POST /memory/search`

Semantic search over Qdrant memory.

**Request:**
```json
{
  "query": "Bitcoin halving impact on price",
  "entry_types": ["lesson", "recommendation"],
  "asset_id": "uuid",
  "limit": 10,
  "min_score": 0.7
}
```

**Response:**
```json
{
  "data": [
    {
      "id": "uuid",
      "entry_type": "lesson",
      "title": "BTC halving 2024 post-mortem",
      "summary": "...",
      "similarity_score": 0.89,
      "created_at": "2024-05-01T00:00:00Z"
    }
  ]
}
```

### `GET /memory/stats`

Memory system statistics.

```json
{
  "total_vectors": 125000,
  "storage_used_mb": 1850,
  "compression_ratio": 0.72,
  "entries_by_type": {
    "lesson": 450,
    "recommendation": 1200,
    "market_observation": 85000
  }
}
```

### `POST /memory/compress`

Trigger manual memory compression (admin).

---

## 8. Lessons

### `GET /lessons`

List lessons learned.

**Query:** `asset_id`, `outcome_classification`, `from_date`

### `GET /lessons/{id}`

Full lesson with post-analysis Q&A.

---

## 9. Agents & Orchestration

### `GET /agents/runs`

List agent orchestration runs.

**Query:** `status`, `from_date`, `limit`

### `GET /agents/runs/{run_id}`

Detailed run log with per-agent timing and outputs.

**Response:**
```json
{
  "run_id": "uuid",
  "status": "completed",
  "started_at": "...",
  "completed_at": "...",
  "agents": [
    { "name": "research", "status": "completed", "duration_ms": 12500 },
    { "name": "sentiment", "status": "completed", "duration_ms": 3200 },
    { "name": "quant", "status": "completed", "duration_ms": 800 },
    { "name": "strategy", "status": "completed", "duration_ms": 15000 },
    { "name": "risk_manager", "status": "completed", "duration_ms": 120 }
  ],
  "recommendation_id": "uuid",
  "total_cost_usd": 0.045
}
```

### `GET /agents/status`

Current agent system status (scheduler jobs, last run times).

---

## 10. Observability

### `GET /observability/costs`

API cost breakdown.

**Query:** `period` (7d|30d), `provider`

```json
{
  "data": {
    "total_usd": 12.45,
    "by_provider": {
      "tavily": 2.10,
      "deepseek": 3.25,
      "anthropic": 7.10
    },
    "by_agent": {
      "research": 4.50,
      "strategy": 7.10,
      "learning": 0.85
    }
  }
}
```

### `GET /observability/usage`

API call counts and token usage.

---

## 11. Webhooks (Future v1.1)

### `POST /webhooks/market-data`

Receive external market data push updates.

### `POST /webhooks/news`

Receive news feed webhooks.

---

## 12. HTTP Status Codes

| Code | Usage |
|------|-------|
| 200 | Success |
| 201 | Created |
| 202 | Accepted (async job started) |
| 400 | Validation error |
| 401 | Unauthorized |
| 403 | Forbidden (not in Telegram whitelist) |
| 404 | Resource not found |
| 409 | Conflict (duplicate, invalid state transition) |
| 422 | Business rule violation (e.g., approving expired rec) |
| 429 | Rate limited |
| 500 | Internal error |
| 503 | Dependency unavailable |

---

## 13. Rate Limits

| Endpoint group | Limit |
|----------------|-------|
| Read endpoints | 100 req/min |
| Write endpoints | 20 req/min |
| `/recommendations/trigger` | 5 req/hour |
| `/memory/search` | 30 req/min |

Enforced via Redis sliding window.

---

## 14. OpenAPI

FastAPI auto-generates OpenAPI 3.1 spec at:

```
GET /docs      — Swagger UI
GET /redoc     — ReDoc
GET /openapi.json
```

---

## 15. API ↔ Telegram Command Mapping

| Telegram Command | API Equivalent |
|------------------|----------------|
| `/portfolio` | `GET /portfolio?user_id=` |
| `/profit` | `GET /portfolio/profit?user_id=` |
| `/history` | `GET /portfolio/history?user_id=` |
| `/recommendations` | `GET /recommendations?status=pending_approval` |
| `/approve {id}` | `POST /recommendations/{id}/approve` |
| `/reject {id}` | `POST /recommendations/{id}/reject` |
| `/status` | `GET /agents/status` + `GET /health` |

Both interfaces call the same `services/` layer — no duplicated business logic.

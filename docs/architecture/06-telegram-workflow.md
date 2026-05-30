# Financial Intelligence Platform — Telegram Workflow

---

## 1. Overview

The Telegram bot (aiogram 3.x) is the **primary user interface** for:
- Receiving investment hypothesis notifications
- Approving/rejecting recommendations
- Viewing portfolio and performance
- Receiving scheduled reports

**Security:** Only users in `TELEGRAM_ALLOWED_USER_IDS` can interact with the bot.

---

## 2. Bot Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    Telegram Bot Process                  │
│                  (python -m app.telegram.main)           │
│                                                          │
│  ┌──────────────┐  ┌──────────────┐  ┌───────────────┐  │
│  │  Middleware  │  │   Handlers   │  │ Notifications │  │
│  │  (Auth)      │  │  (Commands)  │  │  (Push)       │  │
│  └──────┬───────┘  └──────┬───────┘  └───────┬───────┘  │
│         │                 │                   │          │
│         └─────────────────┼───────────────────┘          │
│                           ▼                              │
│                  ┌─────────────────┐                     │
│                  │    Services     │                     │
│                  │  (shared layer) │                     │
│                  └────────┬────────┘                     │
└───────────────────────────┼──────────────────────────────┘
                            ▼
                     PostgreSQL / Redis
```

---

## 3. Commands Reference

### `/start`

Register or greet user. Links Telegram ID to `users` table.

**Response:**
```
Welcome to Financial Intelligence Platform.

⚠️ Disclaimer: This system provides investment hypotheses for 
decision support only. It does NOT guarantee profits.

Available commands:
/portfolio — Current holdings
/profit — P&L summary
/history — Performance history
/recommendations — Pending recommendations
/approve — Approve a recommendation
/reject — Reject a recommendation
/status — System status
/help — Show this message
```

---

### `/portfolio`

**Action:** `GET portfolio summary + open positions`

**Response format:**
```
📊 PORTFOLIO SUMMARY
━━━━━━━━━━━━━━━━━━━━
Total Value:    $125,000.00
Invested:       $100,000.00
Unrealized P&L: +$8,500.00 (+8.5%)
Realized P&L:   +$3,200.00
Open Positions: 5

OPEN POSITIONS
─────────────────────
🟢 BTC   0.50 @ $82,000  →  $91,000  (+11.0%)
🟢 ETH   5.00 @ $3,200   →  $3,450   (+7.8%)
🔴 SOL  50.0 @ $180     →  $165     (-8.3%)
...
```

---

### `/profit`

**Action:** P&L breakdown by period

**Response:**
```
💰 PROFIT & LOSS
━━━━━━━━━━━━━━━━━━━━
Period: Last 30 days

Realized:     +$3,200.00
Unrealized:   +$8,500.00
Total:        +$11,700.00 (+10.5%)

Win Rate:     62% (8W / 5L)
Best Trade:   BTC +18.2%
Worst Trade:  SOL -8.3%
Max Drawdown: -12.4%
```

---

### `/history`

**Action:** Portfolio value over time (last 30 days, daily snapshots)

**Response:** Text-based sparkline + table, or generated chart image (v1.1).

```
📈 PORTFOLIO HISTORY (30d)
━━━━━━━━━━━━━━━━━━━━
May 01  $112,000
May 08  $115,500  ▲
May 15  $118,200  ▲
May 22  $121,800  ▲
May 30  $125,000  ▲

Trend: ↗ +11.6% over 30 days
```

---

### `/recommendations`

**Action:** List pending recommendations awaiting approval

**Response:**
```
📋 PENDING RECOMMENDATIONS (2)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━

1️⃣ BUY BTC — Confidence: 72 | Risk: 45
   ID: a1b2c3d4
   Size: 5% of portfolio
   Base case target: $95,000 (50% prob)
   Expires: Jun 06, 2026

2️⃣ WATCH ETH — Confidence: 58 | Risk: 35
   ID: e5f6g7h8
   ...

Use /approve a1b2c3d4 or /reject a1b2c3d4
```

Each recommendation also sent as a **rich message with inline buttons** when first created.

---

### `/approve {recommendation_id}`

**Action:** Approve recommendation → Portfolio Agent creates position

**Flow:**
```mermaid
sequenceDiagram
    participant U as User
    participant TG as Telegram Bot
    participant SVC as RecommendationService
    participant PA as Portfolio Agent
    participant PG as PostgreSQL

    U->>TG: /approve a1b2c3d4
    TG->>SVC: approve(recommendation_id, user_id)
    SVC->>PG: validate status = pending_approval
    SVC->>PG: validate not expired
    SVC->>PA: execute_approval(recommendation)
    PA->>PG: create position + transaction
    PA-->>SVC: position created
    SVC-->>TG: success
    TG-->>U: ✅ Approved! Position opened: BTC 0.05 @ $91,000
```

**Success response:**
```
✅ RECOMMENDATION APPROVED

Asset:     BTC
Action:    BUY
Quantity:  0.05
Entry:     $91,000.00
Stop-loss: $85,000.00 (set by Risk Manager)
Size:      5.0% of portfolio

Position ID: pos-uuid
```

**Error cases:**
| Error | Message |
|-------|---------|
| Not found | ❌ Recommendation not found |
| Already processed | ❌ Already approved/rejected |
| Expired | ❌ Recommendation expired on {date} |
| Unauthorized | ❌ You are not authorized |

---

### `/reject {recommendation_id}`

**Action:** Reject recommendation, log for learning

**Optional:** Bot asks for rejection reason via reply

**Response:**
```
❌ RECOMMENDATION REJECTED

ID: a1b2c3d4
Asset: BTC
Status: rejected

Reason recorded for learning system.
```

---

### `/status`

**Action:** System health + last agent run info

**Response:**
```
🟢 SYSTEM STATUS
━━━━━━━━━━━━━━━━━━━━
API:        Healthy
Database:   Connected
Memory:     125K vectors (1.8GB / 2GB)
Last Cycle: 12 min ago ✅
Next Cycle: ~3 min

TODAY
─────────────────────
Agent runs:     48
Recommendations: 3 (1 pending)
Vetoes:         1
API cost:       $0.82

Last recommendation: BTC BUY (72% conf) — pending
```

---

## 4. Push Notifications (Bot → User)

### 4.1 New Recommendation Alert

Sent immediately after Risk Manager approval.

```
🔔 NEW RECOMMENDATION

Asset: BTC (Bitcoin)
Action: BUY | Size: 5%
Confidence: 72/100 | Risk: 45/100

📈 Bull Case (30%): Target $105K — ETF inflows accelerate
📊 Base Case (50%): Target $95K — Consolidation breakout
📉 Bear Case (20%): Target $75K — Macro headwinds

Thesis: Bitcoin showing strong momentum with declining 
exchange reserves and positive sentiment shift post-halving...

⚠️ This is a hypothesis, not financial advice.
No guaranteed profits.

[✅ Approve] [❌ Reject] [📋 Details]
         ↑ inline keyboard buttons
```

### 4.2 Veto Notification

```
🚫 RECOMMENDATION VETOED

Asset: SOL
Reason: Position would exceed 25% concentration limit
Current SOL exposure: 22% → proposed add: 8%

Risk Manager protected portfolio from over-concentration.
```

### 4.3 Position Alert (Stop-loss / Take-profit hit)

```
⚠️ STOP-LOSS TRIGGERED

SOL position closed
Entry: $180 → Exit: $165
P&L: -$750.00 (-8.3%)

Learning system will analyze this outcome.
```

### 4.4 Daily Market Summary (08:00 UTC)

```
📰 DAILY MARKET SUMMARY — May 30, 2026
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

MARKET MOOD: Cautiously Bullish 🟡
Fear/Greed: 58 (Greed)

TOP MOVERS (Watchlist)
 BTC  +2.3%  │ Sentiment: Bullish
 ETH  +1.8%  │ Sentiment: Neutral
 AAPL -0.5%  │ Sentiment: Bearish

KEY EVENTS
 • Fed minutes release today
 • ETH ETF volume record high

PORTFOLIO
 Value: $125,000 (+0.8% today)
 Unrealized: +$8,500

No new recommendations today.
3 agent cycles completed.
```

### 4.5 Weekly Performance Review (Sunday 10:00 UTC)

```
📊 WEEKLY PERFORMANCE REVIEW
━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Week of May 24–30, 2026

PORTFOLIO
 Start: $121,800 → End: $125,000 (+2.6%)
 Realized P&L: +$450
 Win Rate: 67% (2W / 1L)

RECOMMENDATIONS
 Generated: 5 | Approved: 2 | Vetoed: 1

LESSONS LEARNED
 1. BTC momentum signals reliable this week
 2. SOL sentiment was misleading — source X over-rated
 3. Risk Manager correctly vetoed over-concentration

SOURCE RANKING UPDATES
 ▲ Analyst A: 72% → 75% accuracy
 ▼ Influencer B: 45% → 41% accuracy

Full report: /history
```

---

## 5. Inline Keyboard Interactions

```mermaid
flowchart LR
    MSG[Recommendation Message] --> BTN1[✅ Approve]
    MSG --> BTN2[❌ Reject]
    MSG --> BTN3[📋 Details]

    BTN1 --> CB1[callback: approve:{id}]
    BTN2 --> CB2[callback: reject:{id}]
    BTN3 --> CB3[callback: details:{id}]

    CB1 --> CONF[Confirmation dialog]
    CONF --> EXEC[Execute approval]

    CB2 --> REASON[Ask rejection reason]
    REASON --> EXEC2[Execute rejection]

    CB3 --> FULL[Send full thesis + evidence]
```

**Callback data format:** `action:recommendation_id` (max 64 bytes)

---

## 6. Auth Middleware

```python
# Conceptual flow
async def auth_middleware(handler, event, data):
    user_id = event.from_user.id
    if user_id not in settings.TELEGRAM_ALLOWED_USER_IDS:
        await event.answer("⛔ Unauthorized.")
        return
    # Resolve or create user in PostgreSQL
    data["db_user"] = await user_service.get_or_create_by_telegram(user_id)
    return await handler(event, data)
```

---

## 7. Scheduled Report Jobs

| Job | Schedule | Handler |
|-----|----------|---------|
| Daily market summary | `0 8 * * *` UTC | `reports.send_daily_summary()` |
| Weekly performance | `0 10 * * 0` UTC | `reports.send_weekly_review()` |
| Pending rec reminder | `0 18 * * *` UTC | Remind if unapproved recs exist |
| Expired rec cleanup | `0 0 * * *` UTC | Mark expired, notify user |

---

## 8. Message Formatting Rules

1. **Always include disclaimer** on recommendation messages
2. **Never use language implying guaranteed returns** ("will profit", "sure thing")
3. Use confidence/risk scores on every recommendation
4. Format currency with 2 decimal places, percentages with 1
5. Keep messages under 4096 chars (Telegram limit); split if needed
6. Use emoji sparingly for scanability, not decoration

---

## 9. Error Handling

| Scenario | Bot behavior |
|----------|--------------|
| Service unavailable | "⚠️ System temporarily unavailable. Try /status" |
| Invalid command args | Usage hint: "Usage: /approve {recommendation_id}" |
| Rate limited | "Please wait before requesting again." |
| Unhandled exception | Log error, send generic message, alert admin |

---

## 10. Bot Process Lifecycle

```mermaid
stateDiagram-v2
    [*] --> Starting: docker compose up telegram
    Starting --> Polling: aiogram start_polling()
    Polling --> Handling: receive update
    Handling --> Polling: response sent
    Polling --> Reconnecting: connection lost
    Reconnecting --> Polling: reconnected
    Polling --> Stopping: SIGTERM
    Stopping --> [*]
```

**Graceful shutdown:** Finish in-flight handlers before exit (30s timeout).

---

## 11. Future Enhancements (v1.1+)

- `/watchlist` — Manage monitored assets
- `/risk` — View/adjust risk profile
- `/sources` — View source rankings
- Chart images for `/history`
- Multi-user support with per-user portfolios
- Telegram Mini App for rich dashboard

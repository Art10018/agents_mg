# Financial Intelligence Platform — Agent Interaction Diagrams

---

## 1. Master Orchestration Graph (LangGraph)

```mermaid
stateDiagram-v2
    [*] --> InitRun: Scheduler / Manual trigger

    InitRun --> ResearchAgent
    InitRun --> QuantAgent: parallel
    InitRun --> SentimentAgent: parallel

    ResearchAgent --> DeepSeekFilter: raw Tavily results
    DeepSeekFilter --> ReputationAgent: extract source predictions

    QuantAgent --> MergeContext
    SentimentAgent --> MergeContext
    DeepSeekFilter --> MergeContext
    ReputationAgent --> MergeContext

    MergeContext --> MemoryRetrieve: top-K similar cases
    MemoryRetrieve --> StrategyAgent: Claude reasoning

    StrategyAgent --> RiskManagerAgent

    RiskManagerAgent --> Vetoed: VETO
    RiskManagerAgent --> Approved: APPROVED/MODIFIED

    Vetoed --> StoreVeto
    StoreVeto --> NotifyTelegram
    NotifyTelegram --> [*]

    Approved --> StoreRecommendation
    StoreRecommendation --> NotifyTelegram2: pending approval
    NotifyTelegram2 --> [*]
```

---

## 2. Parallel Research Cycle (Detailed Sequence)

```mermaid
sequenceDiagram
    autonumber
    participant SCH as APScheduler
    participant ORC as LangGraph Orchestrator
    participant RES as Research Agent
    participant TAV as Tavily API
    participant DS as DeepSeek
    participant REP as Reputation Agent
    participant SEN as Sentiment Agent
    participant QNT as Quant Agent
    participant MEM as Qdrant Memory
    participant STR as Strategy Agent
    participant CLA as Claude API
    participant RSK as Risk Manager
    participant PG as PostgreSQL
    participant TG as Telegram Bot

    SCH->>ORC: trigger_research_cycle(watchlist)
    ORC->>ORC: generate run_id, init GraphState

    par Parallel data gathering
        ORC->>RES: gather(asset_watchlist)
        RES->>TAV: search(news, events, social)
        TAV-->>RES: raw_results[]
        RES->>DS: filter_and_summarize(raw_results)
        DS-->>RES: ResearchBundle (structured)
        RES-->>ORC: research_output

        ORC->>SEN: analyze(research_bundle, social_feeds)
        SEN->>DS: classify_sentiment(texts)
        DS-->>SEN: sentiment_scores
        SEN-->>ORC: SentimentReport

        ORC->>QNT: analyze(ohlcv_data)
        QNT-->>ORC: QuantSignals
    end

    ORC->>REP: update_scores(new_predictions)
    REP->>PG: read predictions, write source_scores
    REP-->>ORC: SourceRankings

    ORC->>MEM: retrieve_similar(context, k=10)
    MEM-->>ORC: past_lessons[], similar_recommendations[]

    ORC->>STR: synthesize(all_evidence, memory_context)
    Note over STR,CLA: Claude receives ONLY DeepSeek-processed bundles
    STR->>CLA: generate_thesis(evidence_bundle)
    CLA-->>STR: RecommendationDraft
    STR-->>ORC: bull/base/bear cases + scores

    ORC->>RSK: evaluate(draft, portfolio_state, risk_rules)
    alt VETO
        RSK-->>ORC: VETOED + reason
        ORC->>PG: store vetoed recommendation
        ORC->>TG: notify_veto(summary)
    else APPROVED or MODIFIED
        RSK-->>ORC: APPROVED/MODIFIED + adjustments
        ORC->>PG: store pending_approval recommendation
        ORC->>MEM: store recommendation vector
        ORC->>TG: send_approval_request(inline buttons)
    end
```

---

## 3. Agent Responsibility Matrix

```mermaid
flowchart TB
    subgraph INPUTS["External Inputs"]
        NEWS[Financial News]
        CRYPTO[Crypto Markets]
        STOCKS[Stock Markets]
        PREDMKT[Prediction Markets]
        SOCIAL[Social Discussions]
        ANALYST[Analyst Opinions]
        OHLCV[Price/Volume Data]
    end

    subgraph AGENTS["Agent Layer"]
        RA[Research Agent<br/>Tavily only<br/>NO decisions]
        REPA[Reputation Agent<br/>Accuracy DB]
        SA[Sentiment Agent<br/>DeepSeek]
        QA[Quant Agent<br/>Pure computation]
        STA[Strategy Agent<br/>Claude only]
        RMA[Risk Manager<br/>VETO authority]
        PA[Portfolio Agent<br/>PostgreSQL]
    end

    subgraph OUTPUTS["Outputs"]
        HYP[Investment Hypotheses]
        RISK[Risk-Adjusted Recs]
        PORT[Portfolio State]
        LEARN[Lessons Learned]
    end

    NEWS --> RA
    CRYPTO --> RA
    STOCKS --> RA
    PREDMKT --> RA
    SOCIAL --> RA
    ANALYST --> RA
    ANALYST --> REPA

    RA -->|DeepSeek filtered| SA
    RA -->|predictions extracted| REPA
    OHLCV --> QA

    RA --> STA
    REPA --> STA
    SA --> STA
    QA --> STA

    STA --> RMA
    RMA --> PA
    PA --> LEARN
    LEARN --> REPA

    RMA --> RISK
    STA --> HYP
    PA --> PORT
```

---

## 4. Model Routing Enforcement

```mermaid
flowchart LR
    subgraph FORBIDDEN["❌ FORBIDDEN PATH"]
        T1[Tavily Raw] -.->|NEVER| C1[Claude]
    end

    subgraph REQUIRED["✅ REQUIRED PIPELINE"]
        T2[Tavily] --> D1[DeepSeek<br/>Summarize<br/>Filter<br/>Classify]
        D1 --> C2[Claude<br/>Strategy Agent<br/>Thesis & Scenarios]
        C2 --> R1[Risk Manager<br/>Rules Engine]
    end

    style FORBIDDEN fill:#fee,stroke:#c00
    style REQUIRED fill:#efe,stroke:#060
```

**Enforcement:** `providers/anthropic/client.py` is imported only from `agents/strategy/agent.py`. CI lint rule validates no other import paths.

---

## 5. Risk Manager Decision Flow

```mermaid
flowchart TD
    START[RecommendationDraft received] --> C1{Confidence >= 40<br/>OR Risk <= 60?}
    C1 -->|No| VETO1[VETO: Low confidence + High risk]
    C1 -->|Yes| C2{Position size <= MAX_POSITION_PCT?}
    C2 -->|No| MOD1[MODIFY: Reduce to max allowed]
    C2 -->|Yes| C3{Concentration <= MAX_CONCENTRATION_PCT?}
    C3 -->|No| VETO2[VETO: Over-concentrated]
    C3 -->|Yes| C4{Diversification >= 3 assets<br/>if new position?}
    C4 -->|No| VETO3[VETO: Insufficient diversification]
    C4 -->|Yes| C5{Risk score <= MAX_RISK_SCORE?}
    C5 -->|No| VETO4[VETO: Risk threshold exceeded]
    C5 -->|Yes| C6{Stop-loss defined?}
    C6 -->|No| MOD2[MODIFY: Add mandatory stop-loss]
    C6 -->|Yes| APPROVE[APPROVED]

    MOD1 --> STORE
    MOD2 --> STORE
    APPROVE --> STORE[Store as pending_approval]
    VETO1 --> LOG
    VETO2 --> LOG
    VETO3 --> LOG
    VETO4 --> LOG
    LOG[Log veto + notify Telegram]
```

---

## 6. Learning Cycle (Post-Outcome)

```mermaid
sequenceDiagram
    participant SCH as Scheduler (daily)
    participant PA as Portfolio Agent
    participant PG as PostgreSQL
    participant LR as Learning System
    participant DS as DeepSeek
    participant MEM as Qdrant
    participant REP as Reputation Agent
    participant TG as Telegram

    SCH->>PA: resolve_outcomes()
    PA->>PG: find expired/closed recommendations
    PG-->>PA: recommendations[]

    loop For each resolved recommendation
        PA->>PG: update realized_pnl, status
        PA->>LR: trigger_post_analysis(recommendation)
        LR->>DS: analyze_outcome(rec, market_data, signals)
        DS-->>LR: PostAnalysisReport
        LR->>PG: insert into lessons
        LR->>MEM: store lesson vector
        LR->>REP: update source accuracy scores
    end

    PA->>TG: weekly performance review (if Sunday)
```

---

## 7. Approval Flow (User Interaction)

```mermaid
stateDiagram-v2
    [*] --> PendingApproval: Risk Manager approves

    PendingApproval --> Approved: /approve {id}
    PendingApproval --> Rejected: /reject {id}
    PendingApproval --> Expired: expires_at reached

    Approved --> Executed: Portfolio Agent creates position
    Executed --> ClosedWin: take profit / target hit
    Executed --> ClosedLoss: stop loss hit
    Executed --> ClosedNeutral: manual close / expiry

    ClosedWin --> LearningCycle
    ClosedLoss --> LearningCycle
    ClosedNeutral --> LearningCycle

    Rejected --> LearningCycle: log rejection reason
    Expired --> [*]

    LearningCycle --> [*]: post-analysis stored
```

---

## 8. GraphState Schema (LangGraph Shared State)

```python
# Conceptual — not implementation code

GraphState = {
    "run_id": UUID,
    "triggered_at": datetime,
    "watchlist": list[AssetRef],
    "user_id": UUID | None,

    # Agent outputs (populated sequentially/parallel)
    "research_bundle": ResearchBundle | None,
    "sentiment_report": SentimentReport | None,
    "quant_signals": QuantSignals | None,
    "source_rankings": SourceRankings | None,
    "memory_context": list[MemoryEntry],

    # Strategy + Risk
    "recommendation_draft": RecommendationDraft | None,
    "risk_decision": RiskDecision | None,

    # Final
    "recommendation_id": UUID | None,
    "errors": list[AgentError],
    "agent_timings": dict[str, int],  # ms per agent
}
```

---

## 9. Agent Communication Rules

| Rule | Description |
|------|-------------|
| **No direct agent-to-agent calls** | All communication via GraphState |
| **Research never decides** | Output is evidence only; no buy/sell/hold |
| **Claude isolation** | Only Strategy Agent invokes Claude |
| **Risk veto is final** | Strategy Agent cannot override Risk Manager |
| **Portfolio is source of truth** | All P&L calculations from PostgreSQL |
| **Idempotent runs** | Same `run_id` never creates duplicate recommendations |
| **Evidence traceability** | Every recommendation cites upstream evidence IDs |

---

## 10. Error Handling & Fallbacks

```mermaid
flowchart TD
    AGENT[Agent execution] --> OK{Success?}
    OK -->|Yes| NEXT[Continue graph]
    OK -->|No| RETRY{Retries < 3?}
    RETRY -->|Yes| AGENT
    RETRY -->|No| DEGRADE{Critical agent?}

    DEGRADE -->|Research/Strategy| ABORT[Abort run, log error]
    DEGRADE -->|Sentiment/Quant| SKIP[Skip agent, continue with partial data]
    DEGRADE -->|Risk Manager| ABORT

    SKIP --> NEXT
    ABORT --> NOTIFY[Notify Telegram: cycle failed]
```

**Critical agents** (failure aborts run): Research, Strategy, Risk Manager  
**Optional agents** (degraded mode): Sentiment, Quant, Reputation

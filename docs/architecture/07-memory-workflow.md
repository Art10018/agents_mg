# Financial Intelligence Platform — Memory Workflow

---

## 1. Overview

The memory system uses **Qdrant** for semantic vector storage with **PostgreSQL `memory_index`** as the metadata catalog. Target: **~2GB logical memory capacity** with compression and deduplication.

**Purpose:** Enable agents to learn from past observations, recommendations, and outcomes without training ML models.

---

## 2. Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        MEMORY SYSTEM                             │
│                                                                  │
│  ┌─────────────┐    ┌──────────────┐    ┌──────────────────┐   │
│  │   Write     │    │   Retrieve   │    │   Maintenance    │   │
│  │   Pipeline  │    │   Pipeline   │    │   Pipeline       │   │
│  └──────┬──────┘    └──────┬───────┘    └────────┬─────────┘   │
│         │                  │                      │              │
│         ▼                  ▼                      ▼              │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │                    Qdrant Collection                      │    │
│  │                   (fip_memory)                            │    │
│  │         Vector dim: 1536 (DeepSeek embeddings)          │    │
│  │         Max vectors: ~500,000 (~2GB logical)            │    │
│  └──────────────────────────┬──────────────────────────────┘    │
│                             │                                    │
│  ┌──────────────────────────▼──────────────────────────────┐    │
│  │              PostgreSQL memory_index                       │    │
│  │         (metadata, dedup hashes, access stats)            │    │
│  └───────────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────────┘
```

---

## 3. Memory Entry Types

| Type | Stored By | Retrieved By | TTL |
|------|-----------|--------------|-----|
| `market_observation` | Research Agent | Strategy Agent | 90 days → compress |
| `prediction` | Reputation Agent | Strategy, Reputation | Permanent |
| `recommendation` | Strategy Agent | Strategy, Learning | Permanent |
| `lesson` | Learning System | Strategy Agent | Permanent (high priority) |
| `source_ranking` | Reputation Agent | Strategy Agent | 30 days rolling |
| `strategy_note` | Strategy Agent | Strategy Agent | 180 days |

---

## 4. Write Pipeline

```mermaid
flowchart TD
    INPUT[New content to store] --> HASH[Compute SHA-256 content_hash]
    HASH --> DEDUP{Hash exists in memory_index?}

    DEDUP -->|Yes| UPDATE[Update access_count + last_accessed_at]
    DEDUP -->|No| EMBED[Generate embedding via DeepSeek]

    EMBED --> ENRICH[Extract metadata: tags, asset_id, importance]
    ENRICH --> QDRANT[Upsert vector to Qdrant]
    QDRANT --> PG[Insert row into memory_index]
    PG --> CHECK{Total vectors > threshold?}

    CHECK -->|Yes| COMPRESS[Trigger compression job]
    CHECK -->|No| DONE[Done]
    COMPRESS --> DONE
    UPDATE --> DONE
```

### Write API (internal)

```python
# Conceptual interface
async def store_memory(
    content: str,
    entry_type: MemoryEntryType,
    asset_id: UUID | None = None,
    recommendation_id: UUID | None = None,
    source_id: UUID | None = None,
    tags: list[str] = [],
    importance_score: float = 0.5,
) -> MemoryEntry:
    ...
```

### Content preparation before embedding

1. Normalize whitespace and encoding
2. Truncate to max 8000 chars (embedding input limit)
3. Prepend structured header: `[TYPE:{entry_type}][ASSET:{symbol}][DATE:{iso}]`
4. Append key metadata as text for richer embeddings

---

## 5. Retrieval Pipeline

```mermaid
flowchart TD
    QUERY[Agent query + context] --> BUILD[Build search query from GraphState]
    BUILD --> EMBED_Q[Embed query via DeepSeek]
    EMBED_Q --> FILTER[Apply Qdrant filters: entry_type, asset_id, date_range]
    FILTER --> SEARCH[Semantic search top-K=20]
    SEARCH --> RERANK[Rerank by importance_score × similarity × recency]
    RERANK --> TOP[Return top-K=10 results]
    TOP --> LOG[Update access_count on retrieved entries]
    LOG --> RETURN[Inject into agent context]
```

### Retrieval triggers

| Agent | Query constructed from | K | Min similarity |
|-------|------------------------|---|----------------|
| Strategy Agent | asset + action + current signals | 10 | 0.65 |
| Learning System | recommendation + outcome | 5 | 0.70 |
| Reputation Agent | source_id + prediction type | 5 | 0.60 |

### Retrieval API (internal)

```python
async def retrieve_memory(
    query: str,
    entry_types: list[MemoryEntryType] | None = None,
    asset_id: UUID | None = None,
    limit: int = 10,
    min_score: float = 0.65,
    max_age_days: int | None = None,
) -> list[MemoryEntry]:
    ...
```

---

## 6. Duplicate Prevention

### Strategy: Content hashing

```
content_hash = SHA-256(normalize(content))
```

| Scenario | Action |
|----------|--------|
| Exact duplicate (same hash) | Skip write; increment `access_count` |
| Near-duplicate (cosine > 0.95) | Merge into existing entry; update summary |
| Related but distinct (0.80–0.95) | Store with `parent_memory_id` link |
| Unique (< 0.80) | Store as new entry |

### Near-duplicate detection flow

```mermaid
flowchart LR
    NEW[New content] --> EMBED[Embed]
    EMBED --> SEARCH[Search top-3 similar]
    SEARCH --> SIM{Max similarity?}
    SIM -->|> 0.95| MERGE[Merge/update existing]
    SIM -->|0.80-0.95| LINK[Store with parent link]
    SIM -->|< 0.80| STORE[Store new entry]
```

---

## 7. Memory Compression

Triggered when:
- Vector count exceeds `MEMORY_MAX_VECTORS` (default 500,000)
- Storage exceeds 85% of 2GB target
- Scheduled weekly maintenance job

### Compression strategies

```mermaid
flowchart TD
    TRIGGER[Compression triggered] --> AGE[Find entries older than TTL]
    AGE --> GROUP[Group by asset_id + entry_type + month]
    GROUP --> SUMMARIZE[DeepSeek: summarize group into single entry]
    SUMMARIZE --> NEWVEC[Create compressed vector]
    NEWVEC --> LINK[Set is_compressed=true, parent_memory_id links]
    LINK --> DELETE[Delete original vectors from Qdrant]
    DELETE --> STATS[Update compression stats]
```

### Compression rules by type

| Entry Type | TTL before compression | Compression method |
|------------|------------------------|-------------------|
| `market_observation` | 90 days | Monthly rollup summary |
| `source_ranking` | 30 days | Keep latest only |
| `strategy_note` | 180 days | Merge related notes |
| `lesson` | Never compress | Permanent |
| `recommendation` | Never compress | Permanent |
| `prediction` | 1 year | Archive to PostgreSQL only |

### Compressed entry format

```json
{
  "entry_type": "market_observation",
  "is_compressed": true,
  "title": "BTC observations — April 2026 (compressed)",
  "summary": "DeepSeek-generated summary of 47 daily observations...",
  "metadata": {
    "original_count": 47,
    "date_range": ["2026-04-01", "2026-04-30"],
    "parent_ids": ["uuid1", "uuid2", "..."]
  }
}
```

---

## 8. Qdrant Collection Configuration

```python
# Collection setup
collection_config = {
    "collection_name": "fip_memory",
    "vectors_config": {
        "size": 1536,           # DeepSeek embedding dimension
        "distance": "Cosine"
    },
    "optimizers_config": {
        "memmap_threshold": 20000,
        "indexing_threshold": 10000
    },
    "quantization_config": {
        "scalar": {
            "type": "int8",
            "quantile": 0.99,
            "always_ram": True
        }
    }
}
```

### Payload indexes (for filtered search)

```python
payload_indexes = [
    ("entry_type", "keyword"),
    ("asset_id", "keyword"),
    ("importance_score", "float"),
    ("created_at", "integer"),  # Unix timestamp
    ("tags", "keyword"),
]
```

---

## 9. Memory in Agent Context

Strategy Agent receives memory as part of evidence bundle:

```json
{
  "memory_context": [
    {
      "entry_type": "lesson",
      "similarity": 0.87,
      "title": "BTC halving 2024 — momentum strategy worked",
      "summary": "Quant momentum signals were reliable 2 weeks post-halving. Sentiment was lagging indicator.",
      "outcome": "success",
      "created_at": "2024-05-15"
    },
    {
      "entry_type": "recommendation",
      "similarity": 0.82,
      "title": "Similar BTC setup — March 2026",
      "summary": "Previous similar setup resulted in +12% over 3 weeks",
      "outcome": "closed_win"
    }
  ]
}
```

**Claude prompt instruction:** "Consider past lessons but do not assume identical outcomes. Historical patterns inform probability estimates only."

---

## 10. Learning System → Memory Flow

```mermaid
sequenceDiagram
    participant LR as Learning System
    participant DS as DeepSeek
    participant MEM as Memory Store
    participant QD as Qdrant
    participant PG as PostgreSQL

    LR->>DS: post_analysis(recommendation, outcome, signals)
    DS-->>LR: PostAnalysisReport

    LR->>PG: INSERT INTO lessons

    LR->>MEM: store_memory(type=lesson, content=analysis)
    MEM->>MEM: dedup check
    MEM->>DS: embed(content)
    MEM->>QD: upsert vector
    MEM->>PG: INSERT INTO memory_index

    LR->>MEM: store_memory(type=strategy_note, content=suggested_changes)
```

### Post-analysis questions stored as lesson

| Field | Question |
|-------|----------|
| `what_was_predicted` | What did we predict? |
| `what_happened` | What actually happened? |
| `signals_that_worked` | Which signals were accurate? |
| `signals_that_failed` | Which signals failed? |
| `suggested_changes` | What should change next time? |

---

## 11. Capacity Management

### 2GB logical target breakdown

| Entry Type | Est. Count | Avg Size | Total |
|------------|-----------|----------|-------|
| market_observation | 400,000 | 2 KB | 800 MB |
| prediction | 50,000 | 3 KB | 150 MB |
| recommendation | 10,000 | 5 KB | 50 MB |
| lesson | 5,000 | 8 KB | 40 MB |
| source_ranking | 20,000 | 1 KB | 20 MB |
| strategy_note | 15,000 | 3 KB | 45 MB |
| **Total** | **~500,000** | | **~1.1 GB vectors + index ≈ 2 GB** |

*Int8 quantization reduces storage ~4x*

### Monitoring metrics

```
fip_memory_vectors_total{type}
fip_memory_storage_bytes
fip_memory_compression_runs_total
fip_memory_dedup_skipped_total
fip_memory_retrieval_latency_seconds
fip_memory_retrieval_results_count
```

---

## 12. Scheduled Maintenance Jobs

| Job | Schedule | Action |
|-----|----------|--------|
| `memory_compress` | Weekly (Sun 03:00 UTC) | Run compression on aged entries |
| `memory_dedup_scan` | Daily (04:00 UTC) | Scan for near-duplicates |
| `memory_stats_snapshot` | Daily (05:00 UTC) | Record capacity metrics |
| `memory_expire` | Daily (04:30 UTC) | Remove expired entries from Qdrant |

---

## 13. Failure Modes

| Failure | Impact | Fallback |
|---------|--------|----------|
| Qdrant unavailable | Memory retrieval fails | Strategy Agent proceeds without memory context; log warning |
| Embedding API fails | Cannot store/retrieve | Queue writes in Redis for retry; reads return empty |
| Compression fails | Storage grows | Alert via Telegram; continue operations |
| Duplicate hash collision (extremely rare) | Skip write | Log anomaly for review |

**Principle:** Memory enhances decisions but is never required for core pipeline operation.

---

## 14. Memory Workflow Summary Diagram

```mermaid
flowchart TB
    subgraph WRITE["Write Path"]
        A1[Agent produces content] --> A2[Deduplicate]
        A2 --> A3[Embed via DeepSeek]
        A3 --> A4[Store in Qdrant + PG]
    end

    subgraph READ["Read Path"]
        B1[Agent needs context] --> B2[Build query]
        B2 --> B3[Embed query]
        B3 --> B4[Filtered semantic search]
        B4 --> B5[Rerank + return top-K]
    end

    subgraph MAINTAIN["Maintenance"]
        C1[Capacity threshold] --> C2[Compress aged entries]
        C2 --> C3[DeepSeek summarize groups]
        C3 --> C4[Replace with compressed vectors]
        D1[Weekly dedup scan] --> D2[Merge near-duplicates]
    end

    subgraph LEARN["Learning Loop"]
        E1[Outcome resolved] --> E2[Post-analysis]
        E2 --> E3[Store lesson in memory]
        E3 --> B1
    end

    A4 -.-> C1
    E3 --> A1
```

---

## 15. Security & Data Integrity

- Memory entries never contain raw API keys or credentials
- PII scrubbed before embedding (usernames, emails)
- `content_hash` prevents tampering detection
- Qdrant accessible only on internal Docker network
- Backup: Qdrant snapshots + PostgreSQL `memory_index` daily

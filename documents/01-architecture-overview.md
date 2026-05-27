# 01 — Architecture Overview

## 1. System Design

OpenMemory is a **memory infrastructure layer** for AI systems. It sits between any AI model and persistent, structured memory, providing a standard protocol for reading and writing cognitive state.

```
┌──────────────────────────────────────────────────┐
│                  AI Clients                       │
│  Claude (MCP)  │  ChatGPT  │  Cursor  │  Custom  │
└────────────┬─────────────────────────────────────┘
             │  HTTP / MCP Protocol
             ▼
┌──────────────────────────────────────────────────┐
│              OpenMemory API (FastAPI)             │
│  /health  /memories  /retrieve  /events  /context │
└────┬──────────┬─────────────┬────────────────────┘
     │          │             │
     ▼          ▼             ▼
┌─────────┐ ┌───────┐  ┌──────────┐
│PostgreSQL│ │ Redis │  │  Worker   │
│ +pgvector│ │Cache  │  │Background │
│   (DB)   │ │       │  │   Jobs    │
└─────────┘ └───────┘  └──────────┘
```

## 2. Component Topology

### 2.1 API Server (`api/`)
- **Framework:** FastAPI with async lifespan
- **Port:** 8000
- **Concurrency:** Async (asyncio + asyncpg)
- **Connection Pool:** min=5, max=20, recycle=50K queries, idle=300s
- **Statement Timeout:** 5,000ms

### 2.2 Database (`db`)
- **Engine:** PostgreSQL 16 with pgvector extension
- **Vector Dimension:** 1,536 (OpenAI text-embedding-3-small, configurable)
- **Index Strategy:** Composite B-tree for filtering, IVFFlat for ANN vector search, BRIN for chronological scans
- **Event Log:** Append-only, immutable, cursor-paginated

### 2.3 Cache (`redis`)
- **Engine:** Redis 7 Alpine
- **Purpose:** Retrieval result caching (60s TTL), assembled context (120s TTL), rate limit counters, access count buffer
- **Status in Phase 1:** Connected and healthy; caching logic implemented in Phase 2

### 2.4 Worker (`worker/`)
- **Runtime:** Same Python image as API
- **Status in Phase 1:** Stub — heartbeat loop only
- **Phase 2+:** Embedding generation, recency_score recompute (hourly), access_count flush (60s), session cleanup (hourly), confidence decay (weekly)

## 3. Docker Architecture

```
docker-compose.yml
├── db        (pgvector/pgvector:pg16)     ── port 5432
├── redis     (redis:7-alpine)              ── port 6379
├── api       (openmemory-api:latest)       ── port 8000
└── worker    (openmemory-worker:latest)    ── no exposed ports
```

### Health Check Chain
```
db (pg_isready) ──► healthy ──► api starts
redis (ping)    ──► healthy ──► api starts
                                 ──► worker starts
```

## 4. Data Flow

### Write Path
```
AI Client → POST /memories
  → validate (Pydantic)
  → detect_contradiction (subject_id + key match)
  → resolve_contradiction (confidence delta / explicit source)
  → INSERT into memories
  → INSERT into memory_events (immutable)
  → RETURN memory with ID
```

### Read Path
```
AI Client → GET /memories/{id}
  → SELECT by primary key
  → RETURN MemoryResponse
```

### Event Log Path
```
AI Client → GET /events?cursor=X&limit=N
  → SELECT with keyset pagination (id > cursor)
  → ORDER BY id ASC LIMIT N+1
  → RETURN events + next_cursor + has_more
```

## 5. Technology Choices — Rationale

| Choice | Alternative | Why Chosen |
|--------|-------------|------------|
| PostgreSQL + pgvector | Pinecone, Weaviate, Milvus | Single DB for relational + vector; no additional infrastructure; pgvector is Postgres-native |
| Python/FastAPI | Go, TypeScript | Fastest path to ML ecosystem integration (embeddings, async pipeline); broad AI community |
| SQLAlchemy 2.0 async | raw asyncpg, Prisma | Mature ORM with async support; Alembic migrations; type-safe |
| Redis 7 | Memcached, in-memory dict | Pub/sub for cache invalidation; sliding window rate limiting; counters |
| Docker Compose | Kubernetes, bare metal | Simple 4-service dev setup; K8s-ready for production |
| pgvector IVFFlat | HNSW | Better for datasets < 1M vectors; faster build time; well-tested |

## 6. Directory Structure

```
openmemory/
├── api/
│   ├── main.py            # FastAPI app, lifespan, route registration
│   ├── config.py          # Pydantic Settings from .env
│   ├── database.py        # Async engine, pool, session factory
│   ├── models/
│   │   └── memory.py      # Memory, MemoryEvent, MemoryRelation, Subject ORM
│   ├── routes/
│   │   ├── health.py      # GET /health
│   │   ├── memories.py    # POST /memories, POST /memories/batch, GET /memories/{id}
│   │   └── events.py      # GET /events (cursor-paginated)
│   └── services/
│       ├── memory_store.py    # Write logic + event log
│       └── contradiction.py   # Detection + resolution
├── worker/
│   └── main.py            # Background job runner (stub)
├── migrations/
│   ├── env.py             # Async Alembic environment
│   └── versions/
│       └── 001_initial_schema.py  # Full DDL: 4 tables + pgvector + 8 indexes
├── docker-compose.yml
├── Dockerfile
├── pyproject.toml
├── alembic.ini
├── .env.example
└── .env
```

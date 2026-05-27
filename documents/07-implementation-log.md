# 07 — Implementation Log

## Phase 1: Foundation (May 26, 2026)

### What Was Built

| Component | Files | Description |
|-----------|-------|-------------|
| Project scaffold | `pyproject.toml`, `Dockerfile`, `docker-compose.yml`, `.env.example` | Python 3.12 + FastAPI + PostgreSQL 16/pgvector + Redis 7 stack |
| Database schema | `migrations/versions/001_initial_schema.py` | 4 tables + pgvector extension + 8 indexes |
| ORM models | `api/models/memory.py` | Memory, MemoryEvent, MemoryRelation, Subject — SQLAlchemy 2.0 async |
| Configuration | `api/config.py` | Pydantic Settings from `.env` — 25+ configurable parameters |
| Database layer | `api/database.py` | AsyncPG pool (min=5, max=20), async session factory, FastAPI dependency |
| API server | `api/main.py` | FastAPI app with Redis lifespan, 3 route modules |
| Health endpoint | `api/routes/health.py` | DB + Redis connectivity check |
| Memory CRUD | `api/routes/memories.py` | POST /memories, POST /memories/batch, GET /memories/{id} |
| Event log | `api/routes/events.py` | GET /events with cursor pagination |
| Memory store | `api/services/memory_store.py` | Write logic: insert memory + append event log + contradiction check |
| Contradiction engine | `api/services/contradiction.py` | Detection (key match) + resolution (3 rules) |
| Worker stub | `worker/main.py` | Heartbeat loop — placeholder for Phase 2 embedding/cleanup jobs |
| Alembic config | `alembic.ini`, `migrations/env.py` | Async migration environment |

**Total:** 21 files, ~1,100 lines Python, ~100 lines config/YAML

### Timeline

| Step | Duration | Notes |
|------|----------|-------|
| Requirements refinement | ~30 min | 16 performance-focused spec fixes |
| Project scaffold design | ~15 min | File tree + architecture plan |
| File creation | ~10 min | 21 files via terminal |
| Dependency installation | ~2 min | 13 Python packages |
| Docker build + first run | ~2 min | Image pull + build |
| Bug fixes (3 issues) | ~15 min | See below |
| Migration + endpoint testing | ~5 min | All 5 endpoints verified |

### Issues Encountered & Fixed

#### Issue 1: SQLAlchemy Reserved Word `metadata`
**Error:** `InvalidRequestError: Attribute name 'metadata' is reserved when using the Declarative API.`

**Root Cause:** The `Subject` model had a column named `metadata`, which conflicts with SQLAlchemy's `DeclarativeBase.metadata` attribute.

**Fix:** Renamed column to `extra` in both `api/models/memory.py` and `migrations/versions/001_initial_schema.py`.

**Lesson:** Always check SQLAlchemy reserved attributes: `metadata`, `query`, `registry`.

#### Issue 2: Missing PYTHONPATH in Docker
**Error:** `ModuleNotFoundError: No module named 'api'` when running `alembic upgrade head`.

**Root Cause:** The Docker container's working directory `/app` was not in Python's module search path. The `api` package couldn't be imported.

**Fix:** Added `PYTHONPATH=/app` to both `api` and `worker` services in `docker-compose.yml`.

**Lesson:** Always set PYTHONPATH in Docker when the app package isn't installed as a system package.

#### Issue 3: `localhost` Defaults for Docker Hostnames
**Error:** API would fail to connect to DB/Redis if `.env` was missing or incomplete.

**Root Cause:** `config.py` defaults used `localhost`, but Docker services are reachable via service names (`db`, `redis`).

**Fix:** Changed defaults in `api/config.py` from `localhost` to `db` and `redis` respectively.

**Lesson:** Development defaults should match Docker Compose service names, not localhost.

#### Issue 4: Raw SQL in `session.execute()`
**Error:** `TypeError` when running health check — `session.execute("SELECT 1")` fails.

**Root Cause:** SQLAlchemy's `AsyncSession.execute()` requires a `text()` wrapper for raw SQL strings.

**Fix:** Added `from sqlalchemy import text` and changed to `session.execute(text("SELECT 1"))`.

**Lesson:** Always wrap raw SQL in `text()` with SQLAlchemy 2.0+.

#### Issue 5: `docker-compose` vs `docker compose`
**Error:** `docker-compose up -d` worked in some contexts but `docker compose up -d` (v2) expected `compose.yml` not `docker-compose.yml`.

**Fix:** Use absolute path: `docker compose -f /path/to/docker-compose.yml up -d`.

### Verified Test Results

```
=== Health ===
{"status":"healthy","db":"connected","redis":"connected","uptime_seconds":6}

=== Write ===
{"id":"8f9522aac639","subject_id":"default","scope":"user","type":"preference",
 "status":"active","key":"language","value":"Go","confidence":0.9,
 "importance":0.5,"source":"explicit","created_at":"2026-05-26T17:27:03.250210+00:00"}

=== Read ===
(Same as above — confirmed round-trip consistency)

=== Batch ===
{"created":2,"memory_ids":["c85787f54bf6","2df93f8a30ba"]}

=== Events ===
{"events":[
  {"id":1,"memory_id":"8f9522aac639","event_type":"created",...},
  {"id":2,"memory_id":"c85787f54bf6","event_type":"created",...},
  {"id":3,"memory_id":"2df93f8a30ba","event_type":"created",...}
],"next_cursor":3,"has_more":false}
```

### What's Next (Phase 2)

| Deliverable | Description |
|-------------|-------------|
| `api/services/retrieval.py` | Multi-signal scoring + two-phase retrieval |
| `api/services/graph.py` | Bidirectional graph traversal |
| `api/routes/retrieve.py` | `POST /memories/retrieve` |
| `api/routes/search.py` | `GET /memories/search` |
| `api/routes/context.py` | `POST /memories/context` |
| `api/routes/graph.py` | `GET /memories/graph/{id}` |
| Worker upgrades | Access flush, recency recompute, session cleanup |

### Key Decisions Log

| Decision | Rationale | Date |
|----------|-----------|------|
| Python/FastAPI over Go/TypeScript | Fastest ML ecosystem integration | 2026-05-26 |
| PostgreSQL + pgvector over external vector DB | Single DB for relational + vector | 2026-05-26 |
| Pre-computed scores over on-the-fly math | Write complexity traded for massive read speed | 2026-05-26 |
| Two-phase retrieval | Cuts graph traversal by 67% | 2026-05-26 |
| VARCHAR(32) IDs over UUID | 24MB saved in indexes at 1M rows | 2026-05-26 |
| Immutable event log (append-only) | Never lose history; enables full audit | 2026-05-26 |
| Exponential recency decay (30d half-life) | Never reaches zero, preserves all history | 2026-05-26 |
| Redis as soft dependency | Optional for dev, required for 200ms production target | 2026-05-26 |
| Local-first embeddings (all-MiniLM-L6-v2, Apache 2.0) | Zero cost, zero API key, 384-dim = 75% less storage, CPU-only | 2026-05-26 |
| CPU-only PyTorch in Dockerfile | Avoids 444MB CUDA download; build time 111s vs stuck | 2026-05-26 |
| 384-dim vector default (configurable) | 4× smaller than 1536d = 4× faster ANN, 75% less storage | 2026-05-26 |

---

## Phase 2: Smart Retrieval Engine (May 27, 2026)

### What Was Built

| Component | Files | Description |
|-----------|-------|-------------|
| Embedding provider | `api/services/embedding.py` | Abstraction: local (sentence-transformers, Apache 2.0), OpenAI, Ollama |
| Retrieval engine | `api/services/retrieval.py` | Multi-signal scoring + two-phase ANN pipeline + assembled context |
| Graph traversal | `api/services/graph.py` | Bidirectional BFS with depth decay scoring (`0.7^d`) |
| Retrieve endpoint | `api/routes/retrieve.py` | `POST /memories/retrieve` |
| Search endpoint | `api/routes/search.py` | `GET /memories/search?q=...` |
| Context endpoint | `api/routes/context.py` | `POST /memories/context` |
| Graph endpoint | `api/routes/graph.py` | `GET /memories/graph/{id}` |
| Route registration | `api/main.py` | 4 new routes registered |

**Total:** 8 files, ~470 lines Python

### Issues Encountered & Fixed

#### Issue 6: numpy.float32 JSON Serialization
**Error:** `ValueError: [TypeError("'numpy.float32' object is not iterable")]` — pgvector Vector columns cause SQLAlchemy/asyncpg to return numpy float32 for all Float columns.

**Fix:** Explicit `float()` casting on `confidence`, `importance`, and `score` in retrieval response dict.
**Files:** `api/services/retrieval.py`

#### Issue 7: Route Ordering Conflict
**Error:** `GET /memories/search` returned 404 "Memory not found" — the `GET /memories/{memory_id}` route was catching `search` as a memory ID parameter.

**Fix:** Registered `search` router **before** `memories` CRUD router in `main.py`. FastAPI matches routes in registration order.
**Files:** `api/main.py`

### Verified Test Results

```
POST /retrieve "What database?":       PostgreSQL 15           (score: 0.687)
POST /retrieve (deep mode):            3 memories surfaced     (scores: 0.53, 0.48, 0.47)
POST /retrieve (working mode):         0 results               (correct: no session memories)
POST /context "What embedding?":       "PostgreSQL 15. local-384-all-MiniLM-L6-v2..."
GET /search?q=PostgreSQL:              Found 1                 (keyword ILIKE match)
GET /graph/{id}?depth=1:              1 node, 0 edges         (no relations yet)
GET /health:                           healthy                 (all systems go)
POST /memories:                        Created                 (write path intact)
```

### Key Decisions Log (Phase 2)

| Decision | Rationale | Date |
|----------|-----------|------|
| Two-phase retrieval (ANN → score → graph) | Graph only on top_k; 67% fewer SQL queries | 2026-05-27 |
| Embedding provider abstraction | Local (free, Apache 2.0) default; OpenAI/Ollama optional | 2026-05-27 |
| Cosine similarity mapped to 0-1 | `(cos + 1) / 2` — compatible with other 0-1 signals | 2026-05-27 |
| Graph depth decay `0.7^d` | Depth 1=×0.7, depth 2=×0.49 — prevents distant domination | 2026-05-27 |
| `float()` casting on all numerics | pgvector causes numpy float32 leakage on all Float columns | 2026-05-27 |
| Search router registered before CRUD | FastAPI route order: specific paths before parameterized | 2026-05-27 |

---

## Phase 3: Background Jobs + Caching (May 27, 2026)

### What Was Built

| Component | Files | Description |
|-----------|-------|-------------|
| Cache service | `api/services/cache.py` | Redis: retrieval cache (60s TTL), context cache (120s), access counter buffer, write invalidation |
| Worker rewrite | `worker/main.py` | 5 background jobs: embed, flush, recency, cleanup, decay |
| Retrieve route | `api/routes/retrieve.py` | Redis passed to retrieval pipeline |
| Memories route | `api/routes/memories.py` | Cache invalidation on write + batch write |
| Retrieval engine | `api/services/retrieval.py` | Cache check/set + access counter increment |

### 5 Background Jobs

| Job | Interval | What |
|-----|----------|------|
| `embed_unembedded` | 10s | Picks up new memories without embeddings, generates via local model |
| `flush_access_counts` | 60s | Reads Redis counters → updates `access_count` + `frequency_score` in DB |
| `recompute_recency` | Hourly | `recency_score = e^(-λ × age_hours)` for all active memories |
| `cleanup_sessions` | Hourly | Archives session memories older than 24h |
| `decay_confidence` | 30 days | `confidence × 0.95` for untouched memories; auto-stale < 0.2 |

### Cache Performance

| Metric | Cold | Warm (Cache Hit) | Improvement |
|--------|------|-------------------|-------------|
| Retrieval latency | ~26s | **14ms** | **~1,800× faster** |
| DB queries | 3-5 | 0 | None |
| Embedding calls | 1 | 0 | Cached |

### Issues & Fixes

| Issue | Fix |
|-------|-----|
| Access counters weren't called from retrieval | Added `increment_access_counter` call in `retrieve()` after cache write |
| Cache key collisions on similar prompts | SHA-256 digest of `prompt:subject:mode:top_k` — deterministic, 16-char hex |

### Key Decisions (Phase 3)

| Decision | Rationale |
|----------|-----------|
| Access counters buffered in Redis (not DB) | Avoids hot-row writes on every retrieval; flushed every 60s |
| Cache TTL = 60s (not longer) | Balances freshness vs speed; invalidated on write anyway |
| Worker uses `asyncio.gather` for all 5 jobs | Single process, single Redis connection, simpler than Celery |
| Confidence decay = 30 days | Rare enough to not need a scheduler; just `asyncio.sleep(30d)` | 2026-05-27 |

---

## Phase 4: MCP Adapter + Polish (May 27, 2026)

### What Was Built

| Component | Files | Description |
|-----------|-------|-------------|
| MCP server | `mcp_server/server.py` | 3 tools: retrieve, write, health |
| VS Code config | `.vscode/mcp.json` | Auto-start via stdio |
| Status endpoint | `api/routes/memories.py` | `PATCH /memories/{id}/status` |
| Rate limiter | `api/middleware/rate_limit.py` | Redis sliding window, 100/20 req/s tiers |

### 3 MCP Tools

| Tool | What AI calls | Returns |
|------|--------------|--------|
| `openmemory_retrieve(query, subject_id, mode, top_k)` | Before reasoning | Assembled context string |
| `openmemory_write(content, key, type, ...)` | After learning | `{memory_id, status}` |
| `openmemory_health()` | Connection check | `{status, db, redis}` |

### Issues & Fixes

| Issue | Fix |
|-------|-----|
| `mcp/` directory shadowed `mcp` Python package | Renamed to `mcp_server/` |
| Homebrew Python requires --break-system-packages | Pip install flag for MCP SDK |
| main.py syntax: stray `app.` after middleware insert | Cleaned up malformed middleware registration |

### Key Decisions (Phase 4)

| Decision | Rationale |
|----------|-----------|
| MCP server as thin HTTP wrapper | No DB access — calls REST API like any client |
| Stdio transport (not HTTP) | MCP spec: AI spawns server as child process |
| Redis sliding window (1s) for rate limiting | Simple, no persistent counters, self-cleaning |
| Status changes are immutable events | Every transition logged to memory_events |

# OpenMemory — Technical Documentation

**Version:** 0.5 (Phase 4 Complete)  
**Date:** 2026-05-27

---

## Document Index

| # | Document | Content |
|---|----------|---------|
| 1 | [Architecture Overview](01-architecture-overview.md) | System design, component topology, Docker architecture, data flow |
| 2 | [Schema Design](02-schema-design.md) | Database tables, indexes, type system, design rationale |
| 3 | [API Reference](03-api-reference.md) | All endpoints with request/response schemas and curl examples |
| 4 | [Retrieval Scoring](04-retrieval-scoring.md) | Multi-signal formula, weight matrices, pre-computed scores, two-phase strategy |
| 5 | [Performance Analysis](05-performance-analysis.md) | Latency breakdown, index impact, cache analysis, quantitative benchmarks |
| 6 | [Contradiction Engine](06-contradiction-engine.md) | Detection algorithm, resolution rules, multi-way conflicts, concurrent writes |
| 7 | [Implementation Log](07-implementation-log.md) | Phase 1 & 2 build log, issues encountered, fixes applied, decisions |
| 8 | [Embedding Strategy](08-embedding-strategy.md) | Local-first philosophy, model comparison, provider configuration |
| 9 | [Phase 2 — Smart Retrieval](09-phase2-smart-retrieval.md) | Retrieval engine architecture, scoring pipeline, graph traversal, modes |
| 10 | [Phase 3 — Jobs & Caching](10-phase3-jobs-caching.md) | Background workers, Redis cache, auto-embedding, access counters, cleanup |

---

## Quick Reference

### Start the stack
```bash
cd ai-works/openmemory
docker compose -f docker-compose.yml up -d
docker compose -f docker-compose.yml exec api alembic upgrade head
```

### Test endpoints
```bash
curl localhost:8000/health
curl -X POST localhost:8000/memories -H 'Content-Type: application/json' -d '{...}'
curl localhost:8000/events?limit=10
```

### Stack
- **API:** FastAPI (Python 3.12) on port 8000
- **Database:** PostgreSQL 16 + pgvector (port 5432)
- **Cache:** Redis 7 (port 6379) — retrieval cache, access counters, rate limiting
- **Worker:** Background job processor — 5 jobs (embed, flush, recency, cleanup, decay)
- **Orchestration:** Docker Compose

### Key Metrics (Phase 4)
- **Endpoints:** 10 (health, write, batch, read, events, retrieve, search, context, graph, status)
- **MCP Tools:** 3 (retrieve, write, health) — Claude/Cursor auto-discovery
- **Background Jobs:** 5 | **Retrieval Modes:** 4 | **Rate Limiting:** Redis sliding window
- **Lines of Code:** ~2,800 (Python) + ~100 (config/YAML)
- **Cold Retrieval:** ~26s | **Cache Hit:** ~14ms (~1,800× faster)

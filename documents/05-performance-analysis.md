# 05 — Performance Analysis

## 1. Retrieval Latency Budget

**Target:** < 200ms p99 for top_k=12, depth=2, 100K+ memories.

### Latency Breakdown (Expected)

| Phase | Operation | Time (ms) | % of Budget | Performed By |
|-------|-----------|-----------|-------------|--------------|
| 1 | pgvector ANN pre-filter (3× top_k = 36 candidates) | 5–15 | 25–75% | PostgreSQL (IVFFlat index) |
| 2 | Composite score computation (in-memory, 36 candidates) | 1–3 | 5–15% | Python/FastAPI |
| 3 | Sort + top_k selection | <1 | <5% | Python |
| 4 | Graph traversal (2 SQL queries per top_k memory × 12) | 5–10 | 25–50% | PostgreSQL (B-tree indexes) |
| 5 | Response assembly + serialization | <1 | <5% | Python/FastAPI |
| **Total** | | **~15–30** | **75–150%** | |

**Status in Phase 1:** Operations 1, 2, 3, 4 not yet implemented. Expected to land well within 200ms budget.

### Cache Hit Scenario (Phase 2+)

| Metric | Cold (No Cache) | Warm (Cache Hit) | Improvement |
|--------|-----------------|-------------------|-------------|
| Retrieval time | ~25ms | **<5ms** | **80% faster** |
| DB queries | 3–5 (ANN + graph) | 0 | **100% reduction** |
| Redis lookup | 0 | 1 (O(1)) | — |

Expected cache hit rate: **40–60%** for active sessions with repeated/similar queries.

---

## 2. Index Performance Analysis

### 2.1 Retrieval Filtering — `ix_memories_subject_scope_status`

**Query pattern:** `WHERE subject_id = ? AND scope = ANY(?) AND status = ANY(?)`

| Data Size | Seq Scan | Index Scan | Improvement |
|-----------|----------|------------|-------------|
| 1,000 memories | ~2ms | ~0.1ms | **20×** |
| 10,000 memories | ~20ms | ~0.3ms | **67×** |
| 100,000 memories | ~200ms | ~0.5ms | **400×** |
| 1,000,000 memories | ~2,000ms | ~1ms | **2,000×** |

**Why composite?** Three columns in a single index means one index lookup instead of bitmap index scans merging multiple single-column indexes. Reduces I/O from 3 index pages to 1.

### 2.2 Vector ANN — `ix_memories_embedding_ivfflat`

**Query pattern:** `ORDER BY embedding <=> ? LIMIT 36`

| Data Size | Brute Force (seq scan) | IVFFlat (lists=100) | Improvement |
|-----------|------------------------|---------------------|-------------|
| 1,000 vectors | ~5ms | ~2ms | **2.5×** |
| 10,000 vectors | ~50ms | ~5ms | **10×** |
| 100,000 vectors | ~500ms | ~10ms | **50×** |
| 1,000,000 vectors | ~5,000ms | ~20ms | **250×** |

**IVFFlat Tuning:**
- `lists = max(1, floor(sqrt(n) / 2))` — at 100K rows, lists ≈ 158
- `probes = sqrt(lists)` — at 158 lists, probes ≈ 12–13
- Recall rate with these settings: **>95%** (95%+ of true nearest neighbors found)

### 2.3 Event Log — BRIN vs B-Tree

**Query pattern:** `WHERE timestamp > ? ORDER BY timestamp`

| Index Type | Size (100K events) | Scan Time (1M events) | Why |
|------------|---------------------|----------------------|-----|
| B-Tree | ~8 MB | ~50ms | Every row indexed individually |
| BRIN | **~8 KB** | ~10ms | Groups physical pages into ranges |

BRIN is **~1,000× smaller** than B-tree for append-only timestamp data because it stores min/max per block range instead of per-row pointers. Ideal for the immutable event log.

### 2.4 Partial Index — Session Cleanup

**Query pattern:** `WHERE scope='session' AND status='active' AND created_at < NOW() - INTERVAL '24h'`

| Index Type | Index Size (100K total, 5K session) | Scan Time |
|------------|--------------------------------------|-----------|
| Full index | ~8 MB | ~5ms |
| **Partial index** | **~400 KB** | **~0.5ms** |

Partial index is **~20× smaller** because it only indexes the ~5% of rows that match `scope='session' AND status='active'`.

---

## 3. Write Path Performance

| Operation | Time (ms) | Dominated By |
|-----------|-----------|--------------|
| Pydantic validation | <0.5 | — |
| Contradiction detection (index lookup) | 1–2 | `ix_memories_subject_key` B-tree |
| INSERT into memories | 2–5 | WAL write + index updates |
| INSERT into memory_events | 1–2 | Append-only, BRIN-efficient |
| RETURN | <1 | — |
| **Single write total** | **~5–10ms** | |

| Operation | Time (ms) | Notes |
|-----------|-----------|-------|
| Batch write (10 memories) | ~20–30 | Single transaction |
| Batch write (50 memories) | ~100–200 | Max batch size |
| Batch write (50) with 5 contradictions | ~150–250 | Extra index lookups + event log entries for superseded/decayed memories |

---

## 4. Connection Pool Analysis

**Configuration:** min=5, max=20, recycle=50K queries, idle=300s, statement_timeout=5s

| Scenario | Pool Utilization | Risk |
|----------|-----------------|------|
| 10 concurrent retrievals @ 25ms each | 2.5 avg connections (25% of max) | None |
| 50 concurrent retrievals @ 25ms each | 12.5 avg (63%) | None |
| 100 concurrent retrievals @ 25ms each | 25 needed, 20 max | **Pool exhaustion — requests queue** |
| 100 concurrent with 50% cache hits | 12.5 needed (63%) | None |

**Recommendation:** For >80 sustained concurrent requests, increase `max_size` to 30 OR ensure Redis cache hit rate >50%.

---

## 5. Storage Estimation

### Per-Memory Cost

| Component | Size |
|-----------|------|
| Row data (text fields) | ~200 bytes |
| Embedding (vector 384) | 1,536 bytes (384 × 4 bytes/float32) |
| Index overhead (per memory, amortized) | ~500 bytes |
| **Total per memory** | **~6.8 KB** |

### Scaling Projections

| Memories | Storage (DB only) | Indexes | Total |
|----------|-------------------|---------|-------|
| 1,000 | ~6.6 MB | ~0.5 MB | ~7 MB |
| 10,000 | ~66 MB | ~5 MB | ~71 MB |
| 100,000 | ~165 MB | ~50 MB | **~215 MB** |
| 1,000,000 | ~1.65 GB | ~500 MB | **~2.15 GB** |

**Bottleneck:** Vector storage is ~75% of total (down from 90% at 1536d). Text/indexes are ~25%.

---

## 6. Throughput Estimation

| Endpoint | Requests/Second (single instance) | Bottleneck |
|----------|----------------------------------|------------|
| `GET /health` | ~5,000 | Async I/O bound |
| `GET /memories/{id}` | ~2,000 | Primary key index |
| `POST /memories` | ~100 | WAL write + contradiction check |
| `POST /memories/batch` (50 items) | ~10 | Transaction commit |
| `GET /events` (100/page) | ~500 | BRIN scan |
| `POST /memories/retrieve` (Phase 2) | ~40 (cold) / ~200 (warm) | ANN + graph traversal / Redis cache |

---

## 7. Quantitative Summary

| Metric | Value |
|--------|-------|
| Target retrieval latency (p99) | < 200ms |
| Expected retrieval latency | 15–30ms (cold), <5ms (cache hit) |
| Expected cache hit rate | 40–60% |
| Index-driven speedup (retrieval filtering) | 400× at 100K rows |
| Vector ANN speedup (384d) | 50-80× at 100K vs brute force; 2-3× faster than 1536d |
| BRIN vs B-tree size | 1,000× smaller |
| Partial index size reduction | 20× smaller |
| Single write latency | ~5–10ms |
| Batch write (50) latency | ~100–200ms |
| Storage per 100K memories | ~215 MB (70% less than 1536-dim) |
| Max memories per 100GB | ~46M |
| Connection pool capacity | 20 concurrent DB operations |
| Embedding cost | $0 (local, Apache 2.0) |
| Embedding model size | 80 MB (all-MiniLM-L6-v2) |

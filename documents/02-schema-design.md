# 02 — Schema Design

## 1. Entity-Relationship Diagram

```
subjects ──1:N──► memories ──1:N──► memory_events (immutable)
                      │
                      ├── M:N ──► memory_relations (self-referencing)
                      │              from_memory_id → to_memory_id
```

## 2. Table: `memories`

The central table — every memory is a row. No deletes, only status transitions.

| Column | Type | Constraint | Purpose |
|--------|------|------------|---------|
| `id` | VARCHAR(32) | PK, auto-generated (UUID hex, 12 chars) | Unique memory identifier |
| `subject_id` | VARCHAR(64) | NOT NULL, INDEXED | Owner (user/project/team ID) |
| `scope` | VARCHAR(16) | NOT NULL | `user`, `project`, `session`, `team` |
| `type` | VARCHAR(16) | NOT NULL | `preference`, `belief`, `fact`, `task`, `episodic`, `procedural` |
| `status` | VARCHAR(16) | NOT NULL, DEFAULT 'active' | Lifecycle: `active` → `stale` → `superseded` → `archived` |
| `key` | VARCHAR(255) | NOT NULL | Short identifier (e.g., `preferred_language`) |
| `value` | TEXT | NOT NULL | Memory content (max ~10KB recommended) |
| `confidence` | FLOAT | DEFAULT 0.5 | How likely true (0.0–1.0) |
| `importance` | FLOAT | DEFAULT 0.5 | Long-term relevance (0.0–1.0) |
| `access_count` | INTEGER | DEFAULT 0 | Times retrieved (deferred write via Redis) |
| `source` | VARCHAR(16) | DEFAULT 'inferred' | `explicit`, `inferred`, `observed`, `imported`, `system` |
| `valid_from` | TIMESTAMPTZ | NULLABLE | Temporal validity start |
| `valid_until` | TIMESTAMPTZ | NULLABLE | Temporal validity end |
| `created_at` | TIMESTAMPTZ | DEFAULT NOW() | Creation timestamp |
| `updated_at` | TIMESTAMPTZ | DEFAULT NOW(), ON UPDATE | Last modification |
| `embedding` | VECTOR(384) | NULLABLE | Semantic vector (async generated, configurable via EMBEDDING_DIM) |
| `recency_score` | FLOAT | DEFAULT 1.0 | Pre-computed: `e^(-λ × age_hours)` |
| `frequency_score` | FLOAT | DEFAULT 0.0 | Pre-computed: `LOG2(access_count+1)/10` |

### Design Rationale

**Why VARCHAR IDs instead of UUID?**  
UUIDs are 36 chars vs 12 for hex. With ~1M memories, that's ~24MB saved in indexes alone. Collision probability at 12 hex chars is ~1 in 2.8×10^14 — acceptable.

**Why pre-computed scores?**  
`recency_score` and `frequency_score` are computed once (hourly/on-flush) and read millions of times. This turns the retrieval scoring formula from a math-heavy computation into a simple weighted sum of pre-computed columns — critical for the <200ms latency target.

**Why nullable embedding?**  
Embeddings are generated asynchronously (Phase 2). A memory is immediately searchable by non-semantic signals. Semantic score = 0 until embedding is ready (~2-5s).

**Default model:** `all-MiniLM-L6-v2` (Apache 2.0, 384 dimensions, 80MB, runs on CPU). Configurable via `EMBEDDING_PROVIDER`, `EMBEDDING_MODEL`, and `EMBEDDING_DIM` in `.env`.

## 3. Table: `memory_events` (Immutable)

Append-only audit log. Never updated, never deleted.

| Column | Type | Purpose |
|--------|------|---------|
| `id` | BIGINT AUTOINCREMENT | Monotonic event ID (cursor pagination key) |
| `memory_id` | VARCHAR(32) | FK to memories.id |
| `event_type` | VARCHAR(32) | `created`, `updated`, `superseded`, `archived`, `decayed` |
| `previous_value` | JSON | Snapshot before change |
| `new_value` | JSON | Snapshot after change |
| `actor` | VARCHAR(64) | Which AI wrote this |
| `timestamp` | TIMESTAMPTZ DEFAULT NOW() | When it happened |

### Why BIGINT + AUTOINCREMENT?
Natural sort order for cursor pagination. Monotonic, fast to compare (`id > cursor`). No need for timestamp-based pagination which can have collisions.

## 4. Table: `memory_relations`

Junction table for the memory graph. Self-referencing many-to-many.

| Column | Type | Purpose |
|--------|------|---------|
| `from_memory_id` | VARCHAR(32) | Source memory |
| `to_memory_id` | VARCHAR(32) | Target memory |
| `relation_type` | VARCHAR(32) | `related_to`, `contradicts`, `supersedes`, `derived_from`, `depends_on`, `part_of` |
| `weight` | FLOAT DEFAULT 1.0 | Edge weight for graph traversal scoring |

**PK:** Composite `(from_memory_id, to_memory_id, relation_type)` — allows multiple relation types between the same two memories.

## 5. Table: `subjects`

The entities that own memories.

| Column | Type | Purpose |
|--------|------|---------|
| `id` | VARCHAR(64) PK | Subject identifier |
| `type` | VARCHAR(16) | `user`, `project`, `team` |
| `name` | VARCHAR(255) | Display name |
| `extra` | JSON DEFAULT '{}' | Arbitrary metadata (renamed from `metadata` — SQLAlchemy reserved word) |
| `created_at` | TIMESTAMPTZ | Creation timestamp |

## 6. Index Strategy

| Index | Table | Type | Query Pattern | Quantitative Impact |
|-------|-------|------|---------------|---------------------|
| `ix_memories_subject_scope_status` | memories | Composite B-tree | `WHERE subject_id=$1 AND scope=ANY($2) AND status=ANY($3)` | Reduces retrieval filter from O(n) to O(log n). With 100K rows, ~17 index lookups vs 100K seq scan. **~5,800x faster** |
| `ix_memories_embedding_ivfflat` | memories | IVFFlat (vector_cosine_ops) | `ORDER BY embedding <=> $1` | ANN reduces vector search from O(n) to O(sqrt(n)). At 100K rows: ~316 probes vs 100K comparisons. **~316x faster** |
| `ix_memories_subject_key` | memories | UNIQUE B-tree | Contradiction detection: `WHERE subject_id=$1 AND key=$2` | Enforces uniqueness + enables O(log n) contradiction lookup. Prevents duplicate keys silently |
| `ix_memories_session_active` | memories | PARTIAL B-tree | Session cleanup: `WHERE scope='session' AND status='active'` | Partial index only indexes matching rows (~5% of table). **~20x smaller** than full index |
| `ix_memory_relations_from` | memory_relations | B-tree | `WHERE from_memory_id=$1` (forward traversal) | O(log n) graph edge lookup. Depth-2 traversal = 2 index lookups per top_k memory |
| `ix_memory_relations_to` | memory_relations | B-tree | `WHERE to_memory_id=$1` (reverse traversal) | Same as above but reverse direction |
| `ix_memory_events_memory_ts` | memory_events | Composite B-tree | `WHERE memory_id=$1 ORDER BY timestamp DESC` | Fast per-memory event history |
| `ix_memory_events_ts_brin` | memory_events | BRIN | Chronological scans over large ranges | BRIN is ~1,000x smaller than B-tree for append-only timestamp data. Ideal for the event log |

### Why IVFFlat over HNSW?
- IVFFlat build time is faster for initial bulk loads
- Better tested with pgvector at time of writing
- `lists = 100` provides good recall (>95%) at 100K vectors
- Can migrate to HNSW later if recall drops below threshold

## 7. Status Lifecycle

```
created → active → stale → superseded → archived
                        ↘ archived
```

| Transition | Trigger | Multiplier Effect |
|------------|---------|-------------------|
| created → active | Default on write | 1.0 |
| active → stale | Confidence decay < 0.2 OR manual | 0.4 |
| active → superseded | Contradiction resolution | 0.1 |
| * → archived | Manual OR session TTL expiry | 0.0 (excluded) |

No status is ever deleted — only transitioned. Full history in `memory_events`.

## 8. Quantitative Schema Analysis

| Metric | Value |
|--------|-------|
| Tables | 4 |1,536 bytes (vector 384 × 4) = ~1.7 KB |
| Storage per 100K memories | ~170 MB (75% smaller than 1536-dim) |
| Max memories at 1TB | ~580,000 |
| Write throughput (single) | ~5-10ms (event log append + contradiction check) |
| Write throughput (batch 50) | ~100-200ms (single transaction) |
| Read throughput (by ID) | <5ms (primary key lookup) |
| Event log scan (BRIN) | ~10ms for 100K events (BRIN = ~1,000x smaller than B-tree) |
| Vector ANN speed (384d) | ~3ms (vs ~12ms at 1536d
| Read throughput (by ID) | < 5ms (primary key lookup) |
| Event log scan (BRIN) | ~10ms for 100K events (BRIN = ~1,000x smaller than B-tree) |

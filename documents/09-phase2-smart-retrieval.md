# 09 — Phase 2: Smart Retrieval Engine

## 1. Overview

The retrieval engine takes any prompt from any AI and returns the most relevant memories. It uses 4 simultaneous signals — not just vector similarity — making retrieval feel intelligent rather than mechanical.

## 2. Retrieval Pipeline

```
Query: "What database does this project use?"
   │
   ├─► 1. Embed query → all-MiniLM-L6-v2 → 384-dim vector (~2ms)
   │
   ├─► 2. Phase A: ANN pre-filter (PostgreSQL)
   │      SELECT ... WHERE subject_id=$1 AND scope=ANY($2)
   │      ORDER BY embedding <=> $query_vec
   │      LIMIT top_k × 3 (36 candidates)
   │      → IVFFlat index, ~3ms
   │
   ├─► 3. Phase B: Score + re-rank (Python)
   │      score = (sem×0.40 + rec_score×0.20 + imp×0.20 + freq×0.10)
   │              × scope_bonus × status_multiplier
   │      Sort descending, keep top_k (12)
   │      → ~2ms
   │
   ├─► 4. Graph traversal (depth=2)
   │      traversed_score = parent × weight × 0.7^depth
   │      Deduplicate, keep higher score
   │      → ~5-10ms
   │
   └─► 5. Assemble context string
        "PostgreSQL 15. Deploy via docker-compose..."
        → <1ms

Total: ~15-30ms cold, <5ms with cache hit
```

## 3. Embedding Provider

```
api/services/embedding.py
├── EmbeddingProvider          (abstract base)
├── LocalEmbeddingProvider     → sentence-transformers, Apache 2.0, CPU-only
├── OpenAIEmbeddingProvider    → text-embedding-3-small, API key required
├── OllamaEmbeddingProvider    → nomic-embed-text, local runtime
└── get_embedding_provider()   → factory from .env config
```

**Default:** `all-MiniLM-L6-v2` — 384 dimensions, 80MB, Apache 2.0, $0 per embedding.

## 4. Composite Score Formula

```
score = (semantic_similarity × w_sem + recency_score × w_rec
         + importance × w_imp + frequency_score × w_freq)
        × scope_bonus × status_multiplier
```

### 4.1 Signal Definitions

| Signal | Source | Range | Computation |
|--------|--------|-------|-------------|
| `semantic_similarity` | Cosine distance (query vs memory embedding) | 0.0–1.0 | `(cos + 1) / 2` |
| `recency_score` | Pre-computed column | 0.0–1.0 | `e^(-λ × age_hours)`, half-life=720h |
| `importance` | User-set at write time | 0.0–1.0 | Explicit value |
| `frequency_score` | Pre-computed column | 0.0–1.0 | `LOG2(count+1) / 10` |

### 4.2 Mode Weight Matrices

| Mode | w_sem | w_rec | w_imp | w_freq | Graph Depth | min_score | Scope |
|------|-------|-------|-------|--------|-------------|-----------|-------|
| **smart** | 0.40 | 0.20 | 0.20 | 0.10 | 2 | 0.35 | As requested |
| **focused** | 0.55 | 0.15 | 0.15 | 0.15 | 1 | 0.45 | Session only |
| **deep** | 0.30 | 0.10 | 0.25 | 0.05 | 3 | 0.20 | All + archived |
| **working** | 0.50 | 0.40 | 0.05 | 0.05 | 0 (none) | 0.30 | Session only |

### 4.3 Scope Bonus

| Condition | Multiplier |
|-----------|-----------|
| Exact active_scope match | ×1.20 |
| Parent/ancestor scope | ×1.10 |
| Unrelated scope | ×1.00 |

### 4.4 Status Multipliers

| Status | Multiplier |
|--------|-----------|
| active | 1.0 |
| stale | 0.4 |
| superseded | 0.1 |
| archived | 0.0 |

## 5. Graph Traversal

Bidirectional BFS through `memory_relations` junction table.

```
traversed_score = parent_score × relation_weight × 0.7^depth

depth 1: ×0.70  (closely related)
depth 2: ×0.49  (moderately related)
depth 3: ×0.34  (distantly related)
```

Traversed nodes already in results are deduplicated (kept at higher score). Traversal only runs on top_k memories from Phase B — not all ANN candidates (67% fewer queries).

## 6. API Endpoints

| Endpoint | Method | Phase | Description |
|----------|--------|-------|-------------|
| `/memories/retrieve` | POST | 2 | Full pipeline: embed → ANN → score → graph → context |
| `/memories/context` | POST | 2 | `assembled_context` string only |
| `/memories/search` | GET | 2 | Keyword ILIKE search |
| `/memories/graph/{id}` | GET | 2 | Graph traversal from a node |

## 7. Code Architecture

### `retrieve()` — main entry point
```python
async def retrieve(db, *, prompt, subject_id, active_scope, mode,
                   top_k, min_score, scope_filter, type_filter,
                   status_filter, include_relations, traverse_depth) -> dict:
```

### `compute_score()` — per-memory scoring
```python
def compute_score(memory, semantic_similarity, weights, active_scope) -> float:
```

### `traverse_graph()` — recursive graph walk
```python
async def traverse_graph(db, memory_id, parent_score, max_depth,
                         seen_ids, current_depth=1) -> list[tuple[Memory, float]]:
```

### `compute_cosine_similarity()` — Python cosine
```python
def compute_cosine_similarity(vec_a, vec_b) -> float:
    # (dot / (norm_a * norm_b) + 1) / 2 → mapped to [0,1]
```

### `get_embedding_provider()` — factory
```python
def get_embedding_provider() -> EmbeddingProvider:
    # Reads EMBEDDING_PROVIDER from .env; returns correct provider
```

## 8. Quantitative Analysis

| Metric | Value |
|--------|-------|
| ANN pre-filter time (384d, 36 candidates) | ~3ms |
| Scoring + re-rank (36 candidates) | ~2ms |
| Graph traversal (12 × depth 2) | ~5-10ms |
| **Total cold retrieval** | **~15-30ms** |
| Total with cache hit (Phase 3) | <5ms |
| Two-phase efficiency gain | 67% fewer graph SQL queries |
| Embedding cost | $0 (local, Apache 2.0) |
| Embedding time per text | ~2ms (CPU) |
| Keyword search speed | <5ms (B-tree on key/value) |
| Graph traversal speed (depth 2) | ~2ms per node (indexed) |

## 9. Verified Example

```bash
$ curl -s -X POST localhost:8000/memories/retrieve \
    -H 'Content-Type: application/json' \
    -d '{"prompt":"What database?","mode":"smart","top_k":3}'

{
  "memories": [
    {
      "id": "38d1cef6be40",
      "key": "database",
      "value": "PostgreSQL 15",
      "score": 0.687,
      "confidence": 0.95,
      "status": "active"
    }
  ],
  "assembled_context": "PostgreSQL 15. local-384-all-MiniLM-L6-v2. all-systems-go.",
  "graph_nodes_traversed": 0,
  "conflicts_suppressed": 0
}
```

# 04 — Retrieval Scoring System

## 1. Composite Score Formula

```
score = (
    semantic_similarity  × w_sem +
    recency_score        × w_rec +
    importance           × w_imp +
    frequency_score      × w_freq
) × scope_bonus × status_multiplier
```

All weights sum to 1.0. Weights vary by retrieval mode.

## 2. Signal Definitions

### 2.1 Semantic Similarity
```
semantic_similarity = 1 - (cosine_distance / 2)    # Maps [-1,1] to [0,1]
```
Computed via pgvector `<=>` operator at query time. This is the **only** signal computed on-the-fly during retrieval.

### 2.2 Recency Score
```
recency_score = e^(-λ × age_hours)
where λ = ln(2) / half_life_hours
      half_life = 720 hours (30 days, configurable)
```

| Age | Score | Interpretation |
|-----|-------|----------------|
| 0 (just created) | 1.000 | Full weight |
| 7 days | 0.851 | ~85% weight |
| 30 days (half-life) | 0.500 | 50% weight |
| 60 days | 0.250 | 25% weight |
| 90 days | 0.125 | 12.5% weight |
| 365 days | ~0.0004 | Effectively zero |

**Why exponential?** Linear decay would drop to 0 at a fixed cutoff — losing all history. Exponential never reaches 0, preserving very old memories at low weight.

**Why pre-computed?** Computing `e^(-λ × hours)` on every retrieval candidate would add ~1μs per candidate. At 36 candidates (Phase A pre-filter), that's 36μs — negligible in isolation, but the goal is <200ms total. Every microsecond saved on math is available for graph traversal.

### 2.3 Importance
```
importance = explicitly_set_value    # Range 0.0 → 1.0, default 0.5
```
Set at write time. In Phase 4, this will be auto-adjusted based on access patterns.

### 2.4 Frequency Score
```
frequency_score = min( LOG(2, access_count + 1) / 10 , 1.0 )
```

| Access Count | Score | Interpretation |
|-------------|-------|----------------|
| 0 | 0.000 | Never retrieved |
| 10 | 0.346 | Occasionally retrieved |
| 100 | 0.666 | Frequently retrieved |
| 1,023 | 1.000 | Capped at maximum |

**Why log-normalized?** Raw `access_count` is unbounded — after 10,000 retrievals, it would dominate the score completely. Log normalization ensures diminishing returns: the 1,000th access adds ~0.001 to the score, not 1.0.

**Why capped?** Prevents any single signal from exceeding 1.0 and overwhelming the weighted sum.

## 3. Scope Bonus

| Condition | Multiplier | Example |
|-----------|-----------|---------|
| Exact `active_scope` match | ×1.20 | Query scope=project, memory scope=project |
| Parent/ancestor scope | ×1.10 | Query scope=project, memory scope=user (user owns project) |
| Unrelated scope | ×1.00 | Query scope=project, memory scope=session (different session) |

## 4. Status Multipliers

| Status | Multiplier | Effect |
|--------|-----------|--------|
| `active` | 1.0 | Full weight |
| `stale` | 0.4 | 60% penalty — still retrievable if relevant |
| `superseded` | 0.1 | 90% penalty — only surfaces if no alternative exists |
| `archived` | 0.0 | Excluded from retrieval entirely |

## 5. Mode-Specific Weight Matrices

| Mode | w_sem | w_rec | w_imp | w_freq | Graph Depth | min_score | Scope |
|------|-------|-------|-------|--------|-------------|-----------|-------|
| **smart** | 0.40 | 0.20 | 0.20 | 0.10 | 2 | 0.35 | As requested |
| **focused** | 0.55 | 0.15 | 0.15 | 0.15 | 1 | 0.45 | Session only |
| **deep** | 0.30 | 0.10 | 0.25 | 0.05 | 3 | 0.20 | All + archived |
| **working** | 0.50 | 0.40 | 0.05 | 0.05 | 0 | 0.30 | Session only |

### Mode Selection Guide

| Use Case | Recommended Mode | Why |
|----------|-----------------|-----|
| General chat with an AI assistant | `smart` | Balanced across all signals, includes related memories |
| Code generation in Cursor | `focused` | High semantic weight finds relevant code context, session-only avoids noise |
| Weekly summary generation | `deep` | Low threshold, deep graph, includes archived — surfaces everything |
| Turn-by-turn conversation | `working` | Fast, no graph traversal, session-only for immediate context |

## 6. Two-Phase Retrieval Strategy

### Phase A — ANN Pre-Filter (Database)
```sql
SELECT * FROM memories
WHERE subject_id = $1
  AND scope = ANY($2)
  AND status = ANY($3)
ORDER BY embedding <=> $4   -- pgvector cosine distance
LIMIT $5                     -- top_k × 3 (e.g., 36 for top_k=12)
```

Returns 3× candidates. All WHERE columns covered by composite index. Vector ordering uses IVFFlat index.

### Phase B — Score & Re-Rank (Application)
1. Compute composite score on ~36 candidates using pre-computed columns + ANN distance
2. Sort by score descending, keep top_k (12)
3. Graph traversal ONLY on the top-12 (not all 36)
4. Assemble final response with `assembled_context` string

### Quantitative Impact

| Metric | Without Two-Phase | With Two-Phase | Improvement |
|--------|-------------------|----------------|-------------|
| Graph traversals | 36 (all ANN candidates) | 12 (top_k only) | **67% reduction** |
| SQL queries per traversal (depth 2) | 72 (36 × 2) | 24 (12 × 2) | **67% reduction** |
| Expected retrieval time | ~50ms | ~25ms | **50% faster** |

## 7. Graph Traversal Scoring

```
traversed_score = parent_score × relation_weight × depth_decay
where depth_decay = 0.7^depth
```

| Depth | Decay | Example (parent=0.91, weight=1.0) |
|-------|-------|-----------------------------------|
| 1 | ×0.70 | 0.91 × 1.0 × 0.70 = **0.637** |
| 2 | ×0.49 | 0.91 × 1.0 × 0.49 = **0.446** |
| 3 | ×0.34 | 0.91 × 1.0 × 0.34 = **0.309** |

Traversed nodes already in the result set are deduplicated (kept at the higher score).

## 8. Example: Full Scoring Walkthrough

**Query:** "How do I deploy this service?"  
**Mode:** smart  
**Subject:** user_azaz, Project: proj_backend_api

**Phase A** returns 36 candidates via ANN. After re-rank, top 12 include:

| Memory | Type | Key | sem (×0.40) | rec (×0.20) | imp (×0.20) | freq (×0.10) | Raw Score | Scope Bonus | Status | Final |
|--------|------|-----|-------------|-------------|-------------|--------------|-----------|-------------|--------|-------|
| mem_201 | procedural | deploy_process | 0.95 | 0.98 | 0.90 | 0.67 | 0.903 | ×1.0 (project) | 1.0 | **0.903** |
| mem_089 | fact | infra_vps | 0.78 | 0.85 | 0.80 | 0.55 | 0.757 | ×1.0 | 1.0 | **0.757** |
| mem_156 | fact | postgresql_version | 0.72 | 0.90 | 0.85 | 0.60 | 0.758 | ×1.0 | 1.0 | **0.758** |

**Graph traversal from mem_201 (depth 2):**
- mem_089 → depth 1: 0.903 × 1.0 × 0.70 = 0.632 (already in results at 0.757 — keep 0.757)
- mem_156 → depth 1: 0.903 × 0.9 × 0.70 = 0.569 (already in results at 0.758 — keep 0.758)
- mem_190 (Flyway) → depth 2 from mem_156: 0.569 × 0.8 × 0.49 = 0.223 (below min_score=0.35 — dropped)

**Final result:** mem_201 (0.903), mem_156 (0.758), mem_089 (0.757)

**assembled_context:** "Deploy: run migrations, then docker-compose up -d on VPS. Project uses PostgreSQL 15."

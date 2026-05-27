# 06 — Contradiction Engine

## 1. Overview

The contradiction engine ensures that when multiple AIs write to the same memory key, conflicts are detected, resolved, and logged — without ever deleting data.

## 2. Detection Algorithm

```
Input: new memory (subject_id, key, value, confidence, source)
Output: existing memory (if contradiction found) or None

1. SELECT * FROM memories
   WHERE subject_id = $new.subject_id
     AND key = $new.key
     AND status IN ('active', 'stale')

2. If no row returned → return None (no conflict)

3. If existing.value != new.value → return existing (contradiction!)

4. If existing.value == new.value → return None (same fact, no conflict)
```

**Why `(subject_id, key)` as the conflict domain?**  
Each subject should have exactly one active belief about each key. Two different subjects can have different `preferred_language` values without conflict. The unique index `ix_memories_subject_key` enforces this at the database level.

**Why only check active/stale?**  
Superseded and archived memories are already resolved. Checking them would create infinite chains of re-evaluation.

## 3. Resolution Rules

```
Rule 1: Confidence Delta
  IF new.confidence > existing.confidence + 0.2
  THEN supersede existing

Rule 2: Explicit Source
  IF new.source == 'explicit'
  THEN supersede existing
  (User directly stated this — always trust over inference)

Rule 3: Decay (Default)
  ELSE decay existing.confidence by 20%
  Keep both memories active
  Log the conflict
```

### Resolution Decision Tree

```
                    ┌─────────────────┐
                    │ Contradiction    │
                    │ Detected?        │
                    └────────┬────────┘
                             │ Yes
                    ┌────────▼────────┐
                    │ source ==       │
                    │ 'explicit'?     │
                    └────┬───────┬────┘
                     Yes │       │ No
                         │       │
              ┌──────────▼┐  ┌───▼──────────────────┐
              │ SUPERSEDE │  │ confidence delta > 0.2?│
              │ existing   │  └───┬───────┬──────────┘
              └───────────┘  Yes │       │ No
                                 │       │
                      ┌──────────▼┐  ┌───▼──────────┐
                      │ SUPERSEDE │  │ DECAY existing│
                      │ existing   │  │ confidence    │
                      └───────────┘  │ by 20%        │
                                     └───────────────┘
```

## 4. Resolution Outcomes

| Action | Existing Status | New Status | Event Logged |
|--------|----------------|------------|--------------|
| **Supersede** | `active` → `superseded` | `active` | `superseded` event + `created` event |
| **Decay** | `active` (confidence reduced 20%) | `active` | `decayed` event + `created` event |
| **No conflict** | Unchanged | `active` | `created` event only |

## 5. Event Log Examples

### Supersede Example
```json
// Event 1: Old memory superseded
{
  "event_type": "superseded",
  "memory_id": "abc123",
  "previous_value": {"status": "active"},
  "new_value": {"status": "superseded"},
  "actor": "claude"
}

// Event 2: New memory created
{
  "event_type": "created",
  "memory_id": "def456",
  "new_value": {"key": "language", "value": "Rust", "confidence": 0.95},
  "actor": "claude"
}
```

### Decay Example
```json
// Event 1: Old memory decayed
{
  "event_type": "decayed",
  "memory_id": "abc123",
  "previous_value": {"confidence": 0.7},
  "new_value": {"confidence": 0.56},
  "actor": "system"
}

// Event 2: New memory created
{
  "event_type": "created",
  "memory_id": "ghi789",
  "new_value": {"key": "language", "value": "Rust", "confidence": 0.6},
  "actor": "claude"
}
```

## 6. Multi-Way Contradictions

**Scenario:** Memory A (confidence=0.9) exists. Memory B (0.7) is written.

```
A (active, 0.9)
  ↓ B written with same key, different value, confidence=0.7
  ↓ 0.7 > 0.9+0.2? No. source=explicit? No.
  ↓ → Decay A to 0.72. Both active.

Result: A (active, 0.72) + B (active, 0.7)
```

**Then Memory C (0.95, explicit) is written:**

```
A (active, 0.72), B (active, 0.7)
  ↓ C written, source=explicit
  ↓ → Supersede A. Supersede B.
  
Result: A (superseded, 0.72), B (superseded, 0.7), C (active, 0.95)
```

**Key rule:** Each contradiction is resolved pairwise. B already-superseded memories stay superseded — no "un-superseding."

## 7. Concurrent Writes

**Scenario:** Two AIs simultaneously write to the same key.

```
Time T: AI-1 writes {key: "language", value: "Go", confidence: 0.9}
Time T: AI-2 writes {key: "language", value: "Rust", confidence: 0.85}

Both succeed (no lock contention — they create separate rows).
Contradiction detection runs after each INSERT completes.

Order of resolution depends on commit order:
  If AI-1 commits first → AI-2 sees AI-1's row → contradiction detected
  If AI-2 commits first → AI-1 sees AI-2's row → contradiction detected
```

**Why not lock?** Locking would serialize writes and hurt throughput. The event log captures the resolution order deterministically — the timeline is preserved regardless of which detection ran first.

## 8. Quantitative Analysis

| Scenario | Detection Time | Resolution Time | Total |
|----------|---------------|-----------------|-------|
| No conflict | ~1ms (index lookup, no match) | 0ms | **~1ms** |
| Supersede | ~1ms (index lookup) | ~2ms (UPDATE status + INSERT event) | **~3ms** |
| Decay | ~1ms (index lookup) | ~2ms (UPDATE confidence + INSERT event) | **~3ms** |
| Multi-contradiction (supersede both) | ~1ms | ~4ms (2× UPDATE + 2× INSERT) | **~5ms** |

All operations are covered by the `ix_memories_subject_key` unique index — O(log n) lookup regardless of table size.

## 9. Code Reference

```python
# api/services/contradiction.py

async def detect_contradiction(db, subject_id, key, new_value, new_confidence, source):
    """Returns existing memory if contradiction found, None otherwise."""
    existing = await db.execute(
        select(Memory).where(
            Memory.subject_id == subject_id,
            Memory.key == key,
            Memory.status.in_(["active", "stale"]),
        )
    )
    existing = existing.scalar_one_or_none()
    if existing and existing.value != new_value:
        return existing
    return None

async def resolve_contradiction(db, existing, new_confidence, source, actor):
    """Returns: 'supersede', 'decay', or 'keep'."""
    if source == "explicit":
        await _supersede_memory(db, existing, actor)
        return "supersede"
    if new_confidence > existing.confidence + 0.2:
        await _supersede_memory(db, existing, actor)
        return "supersede"
    # Decay
    new_conf = max(existing.confidence * 0.8, 0.0)
    existing.confidence = new_conf
    await log_event(db, existing.id, "decayed", 
                    {"confidence": existing.confidence}, 
                    {"confidence": new_conf}, actor)
    return "decay"
```

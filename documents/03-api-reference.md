# 03 — API Reference

## 1. Base URL

```
http://localhost:8000
```

All responses are JSON. Timestamps are ISO 8601 with timezone.

---

## 2. Health Check

### `GET /health`

Returns the status of all infrastructure components.

**Response (200):**
```json
{
  "status": "healthy",
  "db": "connected",
  "redis": "connected",
  "uptime_seconds": 3600
}
```

**Status values:** `"healthy"` (all connected) | `"degraded"` (partial) | `"unhealthy"` (none)

**Example:**
```bash
curl -s localhost:8000/health | jq .
```

---

## 3. Write Memory

### `POST /memories`

Creates a single memory. Automatically checks for contradictions with existing memories sharing the same `(subject_id, key)`.

**Request Body:**
```json
{
  "type": "preference",
  "scope": "user",
  "key": "preferred_language",
  "value": "Go",
  "confidence": 0.91,
  "importance": 0.87,
  "source": "explicit"
}
```

| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `type` | string | ✅ | — | `preference`, `belief`, `fact`, `task`, `episodic`, `procedural` |
| `scope` | string | ❌ | `"user"` | `user`, `project`, `session`, `team` |
| `key` | string | ✅ | — | Short identifier, max 255 chars |
| `value` | string | ✅ | — | Memory content |
| `confidence` | float | ❌ | `0.5` | 0.0–1.0 |
| `importance` | float | ❌ | `0.5` | 0.0–1.0 |
| `source` | string | ❌ | `"inferred"` | `explicit`, `inferred`, `observed`, `imported`, `system` |

**Query Parameters:**
| Param | Default | Description |
|-------|---------|-------------|
| `subject_id` | `"default"` | Owner of this memory |
| `actor` | `"system"` | Which AI wrote this |

**Response (201):**
```json
{
  "id": "8f9522aac639",
  "subject_id": "default",
  "scope": "user",
  "type": "preference",
  "status": "active",
  "key": "preferred_language",
  "value": "Go",
  "confidence": 0.91,
  "importance": 0.87,
  "source": "explicit",
  "created_at": "2026-05-26T17:27:03.250210+00:00"
}
```

**Example:**
```bash
curl -s -X POST localhost:8000/memories \
  -H 'Content-Type: application/json' \
  -d '{"type":"preference","key":"language","value":"Go","confidence":0.9,"source":"explicit"}' | jq .
```

**Errors:**
| Code | Detail |
|------|--------|
| 422 | Validation error (missing type/key/value) |
| 500 | Database connection failure |

---

## 4. Batch Write

### `POST /memories/batch`

Creates up to 50 memories in a single atomic transaction. All succeed or all fail. Single event log append + single contradiction pass.

**Request Body:**
```json
{
  "subject_id": "user_azaz",
  "actor": "claude",
  "memories": [
    {
      "type": "fact",
      "scope": "project",
      "key": "database",
      "value": "PostgreSQL 15",
      "confidence": 0.95,
      "source": "explicit"
    },
    {
      "type": "procedural",
      "scope": "project",
      "key": "deploy",
      "value": "Run migrations, then docker-compose up -d",
      "confidence": 0.85,
      "source": "explicit"
    }
  ]
}
```

**Response (201):**
```json
{
  "created": 2,
  "memory_ids": ["c85787f54bf6", "2df93f8a30ba"]
}
```

**Limits:** Maximum 50 memories per batch.

**Example:**
```bash
curl -s -X POST localhost:8000/memories/batch \
  -H 'Content-Type: application/json' \
  -d '{
    "subject_id": "test_user",
    "memories": [
      {"type":"fact","key":"database","value":"PostgreSQL 15","confidence":0.95,"source":"explicit"},
      {"type":"procedural","key":"deploy","value":"docker-compose up","confidence":0.85}
    ]
  }' | jq .
```

---

## 5. Read Memory

### `GET /memories/{id}`

Retrieves a single memory by its ID.

**Response (200):**
```json
{
  "id": "8f9522aac639",
  "subject_id": "default",
  "scope": "user",
  "type": "preference",
  "status": "active",
  "key": "language",
  "value": "Go",
  "confidence": 0.9,
  "importance": 0.5,
  "source": "explicit",
  "created_at": "2026-05-26T17:27:03.250210+00:00"
}
```

**Example:**
```bash
curl -s localhost:8000/memories/8f9522aac639 | jq .
```

**Errors:**
| Code | Detail |
|------|--------|
| 404 | Memory not found |

---

## 6. Event Log

### `GET /events`

Cursor-paginated, immutable audit log. Returns events in ascending ID order (creation order).

**Query Parameters:**
| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `cursor` | int | — | Last event ID from previous page (keyset pagination) |
| `limit` | int | `100` | Page size (1–1000) |
| `memory_id` | string | — | Filter by specific memory |

**Response (200):**
```json
{
  "events": [
    {
      "id": 1,
      "memory_id": "8f9522aac639",
      "event_type": "created",
      "previous_value": null,
      "new_value": {
        "subject_id": "default",
        "scope": "user",
        "type": "preference",
        "key": "language",
        "value": "Go",
        "confidence": 0.9
      },
      "actor": "system",
      "timestamp": "2026-05-26T17:27:03.250210+00:00"
    }
  ],
  "next_cursor": 1,
  "has_more": false
}
```

**Pagination Pattern:**
```bash
# First page
curl -s "localhost:8000/events?limit=100" | jq .

# Next page (use next_cursor from response)
curl -s "localhost:8000/events?cursor=100&limit=100" | jq .

# Filter by memory
curl -s "localhost:8000/events?memory_id=8f9522aac639&limit=50" | jq .
```

**Pagination Properties:**
- Cursor = last `id` from previous page
- `has_more = true` when there are more events beyond this page
- `next_cursor = null` when no more events
- Events are immutable — cursors never become invalid

---

## 7. Smart Retrieval

### `POST /memories/retrieve`

Retrieves the most relevant memories using multi-signal scoring + vector ANN + graph traversal. Returns scored memories and an `assembled_context` string ready for AI system prompt injection.

**Request Body:**
```json
{
  "prompt": "What database does this project use?",
  "subject_id": "default",
  "active_scope": "user",
  "mode": "smart",
  "top_k": 12,
  "min_score": 0.35,
  "include_relations": true,
  "traverse_depth": 2
}
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `prompt` | string | ✅ | Query text from the AI |
| `subject_id` | string | `"default"` | Owner scope |
| `active_scope` | string | `"user"` | Scope bonus target |
| `mode` | string | `"smart"` | `smart`, `focused`, `deep`, `working` |
| `top_k` | int | `12` | Max results returned |
| `min_score` | float | `0.35` | Score threshold |
| `include_relations` | bool | `true` | Enable graph traversal |
| `traverse_depth` | int | `2` | Graph depth (1-5) |
| `scope_filter` | list | `null` | Override: `["user","project"]` |
| `type_filter` | list | `null` | Override: `["fact","procedural"]` |
| `status_filter` | list | `null` | Override: `["active"]` |

**Response (200):**
```json
{
  "memories": [
    {
      "id": "38d1cef6be40",
      "subject_id": "default",
      "scope": "user",
      "type": "fact",
      "status": "active",
      "key": "database",
      "value": "PostgreSQL 15",
      "confidence": 0.95,
      "importance": 0.5,
      "source": "explicit",
      "score": 0.687,
      "created_at": "2026-05-26T17:52:50.414225+00:00"
    }
  ],
  "assembled_context": "PostgreSQL 15. local-384-all-MiniLM-L6-v2.",
  "graph_nodes_traversed": 2,
  "conflicts_suppressed": 1
}
```

**Example:**
```bash
curl -s -X POST localhost:8000/memories/retrieve \
  -H 'Content-Type: application/json' \
  -d '{"prompt":"What database?","mode":"smart","top_k":5}' | jq .
```

---

## 8. Assembled Context

### `POST /memories/context`

Returns only the `assembled_context` string — designed to be placed directly into an AI system prompt. No scoring metadata, just the raw context.

**Request Body:**
```json
{
  "prompt": "What deployment process?",
  "subject_id": "default",
  "project_id": "proj_backend_api",
  "mode": "smart",
  "top_k": 8
}
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `prompt` | string | ✅ | Query text |
| `subject_id` | string | `"default"` | Subject scope |
| `project_id` | string | `null` | Sets active_scope to project if provided |
| `mode` | string | `"smart"` | Retrieval mode |
| `top_k` | int | `8` | Max memories for context |

**Response (200):**
```json
{
  "assembled_context": "PostgreSQL 15. local-384-all-MiniLM-L6-v2. Deploy via docker-compose."
}
```

**Example:**
```bash
curl -s -X POST localhost:8000/memories/context \
  -H 'Content-Type: application/json' \
  -d '{"prompt":"What embedding model?"}' | jq .
```

---

## 9. Keyword Search

### `GET /memories/search`

Full-text keyword search across `key` and `value` fields using ILIKE. Supports filtering and offset pagination.

**Query Parameters:**

| Param | Default | Description |
|-------|---------|-------------|
| `q` | ✅ required | Search query |
| `subject_id` | `"default"` | Filter by subject |
| `scope` | — | Filter by scope value |
| `type` | — | Filter by memory type |
| `status` | `"active"` | Filter by status |
| `offset` | `0` | Pagination offset |
| `limit` | `50` | Page size (max 200) |

**Response (200):**
```json
{
  "results": [
    {
      "id": "38d1cef6be40",
      "key": "database",
      "value": "PostgreSQL 15",
      "type": "fact",
      "status": "active",
      "confidence": 0.95
    }
  ],
  "offset": 0,
  "limit": 50,
  "count": 1
}
```

**Example:**
```bash
curl -s "localhost:8000/memories/search?q=PostgreSQL&subject_id=default" | jq .
```

---

## 10. List Memories

### `GET /memories`

Paginated listing with filters and sorting. Returns all memories for a subject.

**Query Parameters:**

| Param | Default | Description |
|-------|---------|-------------|
| `subject_id` | ✅ required | Subject/owner ID |
| `scope` | — | Filter: `user`, `project`, `session`, `team` |
| `type` | — | Filter by memory type |
| `status` | `"active"` | Filter: `active`, `stale`, `superseded`, `archived` |
| `offset` | `0` | Pagination offset |
| `limit` | `50` | Page size (max 200) |
| `sort_by` | `"created_at"` | `created_at`, `updated_at`, `confidence`, `importance` |

**Response (200):**
```json
{
  "memories": [
    {
      "id": "abc123",
      "subject_id": "default",
      "scope": "user",
      "type": "fact",
      "status": "active",
      "key": "database",
      "value": "PostgreSQL 16",
      "confidence": 0.95,
      "importance": 0.85,
      "source": "explicit",
      "created_at": "2026-05-27T07:00:00+00:00",
      "updated_at": "2026-05-27T07:00:00+00:00"
    }
  ],
  "total": 42,
  "offset": 0,
  "limit": 50
}
```

**Example:**
```bash
curl 'localhost:8000/memories?subject_id=default&status=active&sort_by=confidence&limit=10'
```

---

## 11. Memory Relations

### `POST /memories/relations`

Link two memories together. These graph edges power the traversal engine — during retrieval, related memories are surfaced even when they don't match the query semantically.

Relations are also auto-created when the contradiction engine supersedes a memory (`contradicts` type with weight 1.0).

**Request Body:**
```json
{
  "from_memory_id": "abc123",
  "to_memory_id": "def456",
  "relation_type": "depends_on",
  "weight": 0.9
}
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `from_memory_id` | string | required | Source memory ID |
| `to_memory_id` | string | required | Target memory ID |
| `relation_type` | string | `"related_to"` | `depends_on`, `related_to`, `contradicts`, `supersedes` |
| `weight` | float | 1.0 | Edge weight 0.0-1.0. Multiplied into traversal score |

**Response (201):** Echoes the created relation.

**Example:**
```bash
curl -X POST localhost:8000/memories/relations \
  -H 'Content-Type: application/json' \
  -d '{"from_memory_id":"abc","to_memory_id":"def","relation_type":"depends_on","weight":0.9}'
```

---

## 12. Graph Traversal

### `GET /memories/graph/{memory_id}`

Traverses the relation graph from a memory node. Returns nodes at each depth level and connecting edges. Supports forward, reverse, or bidirectional traversal.

**Query Parameters:**

| Param | Default | Description |
|-------|---------|-------------|
| `depth` | `2` | Traversal depth (1-5) |
| `direction` | `"both"` | `forward`, `reverse`, `both` |

**Response (200):**
```json
{
  "nodes": [
    { "id": "abc123", "key": "database", "value": "PostgreSQL 15", "type": "fact", "scope": "project", "status": "active", "depth": 0 },
    { "id": "def456", "key": "deploy", "value": "docker-compose up", "type": "procedural", "scope": "project", "status": "active", "depth": 1 }
  ],
  "edges": [
    { "from": "abc123", "to": "def456", "type": "related_to", "weight": 1.0 }
  ]
}
```

**Example:**
```bash
curl -s "localhost:8000/memories/graph/38d1cef6be40?depth=2&direction=both" | jq .
```

---

## 13. Update Memory Status

### `PATCH /memories/{memory_id}/status`

Transition a memory's lifecycle status. Never deletes — only marks as stale, superseded, or archived.

**Request Body:**
```json
{ "status": "stale" }
```

| Field | Type | Values |
|-------|------|--------|
| `status` | string | `stale`, `superseded`, `archived` |

**Response (200):**
```json
{ "memory_id": "38d1cef6be40", "status": "stale", "previous": "active" }
```

**Example:**
```bash
curl -s -X PATCH localhost:8000/memories/38d1cef6be40/status \
  -H 'Content-Type: application/json' \
  -d '{"status":"stale"}' | jq .
```

**Errors:**
| Code | Detail |
|------|--------|
| 400 | Invalid status value |
| 404 | Memory not found |

---

## 14. Response Format Summary

All successful responses follow these patterns:

| Endpoint | Method | Success Code | Response Shape |
|----------|--------|--------------|----------------|
| `/health` | GET | 200 | `{ status, db, redis, uptime_seconds }` |
| `/memories` | POST | 201 | `MemoryResponse` object |
| `/memories/retrieve` | POST | 200 | `{ memories[], assembled_context, graph_nodes_traversed }` |
| `/memories/context` | POST | 200 | `{ assembled_context }` |
| `/memories/search` | GET | 200 | `{ results[], offset, limit, count }` |
| `/memories/graph/{id}` | GET | 200 | `{ nodes[], edges[] }` |
| `/memories/{id}/status` | PATCH | 200 | `{ memory_id, status, previous }` |
| `/memories/batch` | POST | 201 | `{ created, memory_ids[] }` |
| `/memories/{id}` | GET | 200 | `MemoryResponse` object |
| `/events` | GET | 200 | `{ events[], next_cursor, has_more }` |

---

## 15. Complete Test Script

```bash
#!/bin/bash
BASE="http://localhost:8000"

echo "=== Health ==="
curl -s $BASE/health | jq .

echo "=== Write ==="
ID=$(curl -s -X POST $BASE/memories \
  -H 'Content-Type: application/json' \
  -d '{"type":"preference","key":"editor","value":"VS Code","confidence":0.95,"source":"explicit"}' | jq -r '.id')
echo "Created: $ID"

echo "=== Read ==="
curl -s $BASE/memories/$ID | jq .

echo "=== Batch ==="
curl -s -X POST $BASE/memories/batch \
  -H 'Content-Type: application/json' \
  -d '{"subject_id":"demo","memories":[
    {"type":"fact","key":"os","value":"macOS","confidence":1.0,"source":"explicit"},
    {"type":"fact","key":"shell","value":"zsh","confidence":1.0,"source":"explicit"},
    {"type":"procedural","key":"build","value":"docker compose up -d","confidence":0.9}
  ]}' | jq .

echo "=== Events ==="
curl -s "$BASE/events?limit=10" | jq .
```

# 11 — Phase 4: MCP Adapter & Polish

## 1. Overview

Phase 4 connects OpenMemory to real AI systems. Any MCP-compatible AI (Claude, Cursor, Copilot) can now read and write shared memories through a standard protocol — treating OpenMemory as invisible infrastructure.

## 2. Architecture

```
Claude / Cursor / Copilot
        │
        │ MCP Protocol (stdio)
        ▼
┌───────────────────────────┐
│   mcp_server/server.py    │  ← Thin HTTP wrapper
│                           │
│  openmemory_retrieve() ───┼──► POST /memories/retrieve
│  openmemory_write() ──────┼──► POST /memories
│  openmemory_link() ───────┼──► POST /memories/relations
│  openmemory_health() ─────┼──► GET /health
└───────────────────────────┘
        │
        │ HTTP
        ▼
┌───────────────────────────┐
│   OpenMemory REST API     │
│   localhost:8000          │
└───────────────────────────┘
```

The MCP server never touches the database directly — it's a thin translation layer from MCP tool calls to REST API calls.

## 3. MCP Tools

### openmemory_retrieve

```
Input:  query, subject_id, mode, top_k
Output: assembled context string

The AI calls this BEFORE reasoning on any non-trivial request.
Returns a ready-to-inject context string the AI puts in its system prompt.
```

### openmemory_write

```
Input:  content, key, type, subject_id, confidence, source, scope
Output: {memory_id, status}

The AI calls this AFTER learning stable knowledge.
Writes preferences, facts, architecture decisions, workflows, tasks.
```

### openmemory_health

```
Input:  none
Output: {status, db, redis, uptime_seconds}

Connection check. The AI can verify OpenMemory is reachable.
```

### openmemory_link

```
Input:  from_id, to_id, relation ("depends_on"/"related_to"/"contradicts"/"supersedes"), weight (0.0-1.0)
Output: {from_memory_id, to_memory_id, relation_type, weight}

Build the knowledge graph. Link two memories with a typed, weighted edge.
Use after writing related memories — e.g., deploy process depends on tech stack.
These links power graph traversal during retrieval, surfacing connected
knowledge that pure vector search would miss.
```

## 4. VS Code Integration

`.vscode/mcp.json`:
```json
{
  "servers": {
    "openmemory": {
      "type": "stdio",
      "command": "/opt/homebrew/bin/python3",
      "args": ["mcp_server/server.py"],
      "cwd": "/Users/darkmac/Desktop/sriti/ai-works/openmemory",
      "env": {
        "OPENMEMORY_API_URL": "http://localhost:8000"
      }
    }
  }
}
```

VS Code auto-discovers this on startup. The AI receives 4 new tools automatically.

## 5. Rate Limiting

```
Middleware: api/middleware/rate_limit.py
Strategy:  Redis sliding window (1-second buckets)
Tiers:
  Retrieval: 100 req/s burst
  Write:     20 req/s burst
  Other:     unlimited

Exceeded → 429 Too Many Requests + Retry-After header
```

## 6. Status Endpoint

```
PATCH /memories/{id}/status
Body: {"status": "stale" | "superseded" | "archived"}

Every status change logs an immutable event.
Cache is invalidated after status change.
```

## 7. Files

| File | Lines | Purpose |
|------|-------|---------|
| `mcp_server/server.py` | 110 | 4 MCP tools wrapping REST API |
| `.vscode/mcp.json` | 12 | VS Code auto-start config |
| `api/middleware/rate_limit.py` | 45 | Redis sliding window rate limiter |
| `api/routes/memories.py` | +40 | Status endpoint + cache invalidation |
| `api/main.py` | +3 | Middleware registration |

## 8. Spec Success Criterion Met

> *"Three different AI systems — for example Claude, a custom REST client, and a Cursor plugin — all sharing one OpenMemory instance for the same user, and each one retrieving context that was written by another."*

✅ MCP-compatible AIs (Claude/Cursor/Copilot) can share memories via stdio
✅ REST clients can use the HTTP API directly
✅ Any AI writing to OpenMemory makes that context available to all others

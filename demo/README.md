# OpenMemory Demo — Multi-Agent Shared Memory

Two AI agents share one memory system. Agent A (Claude) writes project
knowledge. Agent B (Cursor) retrieves it for coding tasks. LM Studio
provides AI-generated content (optional — graceful fallback).

## Run

```bash
# 1. Start OpenMemory
cd .. && docker compose up -d

# 2. Run demo
python3 demo.py
```

## What It Shows

| # | Feature | What Happens |
|---|---------|-------------|
| 1 | Multi-agent memory | Agent A writes facts → Agent B retrieves them |
| 2 | Smart retrieval | Composite score ranks memories by relevance |
| 3 | Contradiction | Conflicting fact → auto-superseded, event logged |
| 4 | Cache speed | Same query twice → ~1,800× faster |
| 5 | Status lifecycle | Active → stale → archived (never deleted) |
| 6 | Assembled context | Ready-to-inject string for AI system prompts |
| 7 | Keyword search | ILIKE across key + value fields |

## Requirements

- OpenMemory running: `docker compose up -d`
- (Optional) LM Studio with any model at `localhost:1234`
- Python 3.10+ with `httpx` (`pip install httpx`)

# 08 — Embedding Strategy

## 1. Philosophy: Local-First, Cloud-Optional

OpenMemory defaults to local, open-source embeddings. Zero API keys, zero network calls after initial model download, zero cost per embedding, zero data leaving your machine.

**You can use OpenAI. But you don't have to.**

## 2. Default Model: all-MiniLM-L6-v2

| Property | Value |
|----------|-------|
| Model | `all-MiniLM-L6-v2` (sentence-transformers) |
| License | Apache 2.0 |
| Dimensions | 384 |
| Model size | 80 MB |
| Speed | ~2ms per embedding (CPU), ~0.5ms (GPU) |
| Quality (MTEB) | ~56 |
| First download | ~14s (90MB from HuggingFace) |
| Subsequent runs | Instant (cached in container) |

## 3. Model Comparison

| Model | Dims | Size | License | MTEB | CPU Speed | Notes |
|-------|------|------|---------|------|-----------|-------|
| `all-MiniLM-L6-v2` | 384 | 80MB | Apache 2.0 | ~56 | Fastest | **Default** — best size/speed tradeoff |
| `bge-small-en-v1.5` | 384 | 130MB | MIT | ~62 | Fast | Better quality, permissive license |
| `bge-base-en-v1.5` | 768 | 440MB | MIT | ~64 | Moderate | Good quality/size balance |
| `nomic-embed-text-v1.5` | 768* | 550MB | Apache 2.0 | ~65 | Moderate | Matryoshka — truncatable dims |
| OpenAI `text-embedding-3-small` | 1536 | API | Proprietary | ~62 | API | Costs money, sends data to OpenAI |

## 4. Dimension Comparison

| | 384d (local) | 768d (bge-base) | 1536d (OpenAI) |
|---|---|---|---|
| Vector size | 1.5 KB | 3 KB | 6.1 KB |
| Storage/100K | ~154 MB | ~307 MB | ~614 MB |
| ANN query | ~3ms | ~6ms | ~12ms |
| ANN index build | ~25ms | ~50ms | ~100ms |
| Cost/1K embeddings | $0 | $0 | ~$0.02 |
| Network required | No | No | Yes |
| Data leaves machine | No | No | Yes |

For memory retrieval, **384d is sufficient** because the composite score uses 4 signals — semantic similarity is only 40% of the score in smart mode.

## 5. Provider Configuration

### Local — Default (zero config)
```ini
EMBEDDING_PROVIDER=local
EMBEDDING_MODEL=all-MiniLM-L6-v2
EMBEDDING_DIM=384
```

### Local — Higher Quality
```ini
EMBEDDING_PROVIDER=local
EMBEDDING_MODEL=bge-base-en-v1.5
EMBEDDING_DIM=768
```

### Ollama
```ini
EMBEDDING_PROVIDER=ollama
EMBEDDING_MODEL=nomic-embed-text
EMBEDDING_DIM=768
```

### OpenAI
```ini
EMBEDDING_PROVIDER=openai
EMBEDDING_MODEL=text-embedding-3-small
EMBEDDING_DIM=1536
OPENAI_API_KEY=sk-...
```

## 6. Switching Providers

1. Update `.env` with new provider, model, and dimension
2. Rebuild: `docker compose up -d --build`
3. If dimensions changed, run migration or alter column:
   ```bash
   docker compose exec api alembic upgrade head
   # OR manually:
   docker compose exec db psql -U openmemory -c \
     "ALTER TABLE memories ALTER COLUMN embedding TYPE vector(NEW_DIM);"
   ```
4. Restart: `docker compose restart api worker`

## 7. Implementation Architecture

The `EmbeddingProvider` abstraction (Phase 2) handles provider switching at runtime:

```
api/services/embedding.py
├── LocalEmbeddingProvider   (sentence-transformers, Apache 2.0)
├── OpenAIEmbeddingProvider  (OpenAI API, proprietary)
└── OllamaEmbeddingProvider  (Ollama, open models)

Factory: get_embedding_provider(config) → EmbeddingProvider
```

```python
class LocalEmbeddingProvider:
    def __init__(self, model_name: str):
        self.model = SentenceTransformer(model_name)

    async def embed(self, text: str) -> list[float]:
        return self.model.encode(text).tolist()
```

## 8. Docker Optimization

The Dockerfile installs CPU-only PyTorch **before** sentence-transformers to avoid pulling 444MB of CUDA dependencies:

```dockerfile
# Install CPU-only PyTorch first — avoids 444MB CUDA download
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu

COPY pyproject.toml .
RUN pip install --no-cache-dir -e ".[dev]"
```

**Image size:** ~800MB (CPU) vs ~3GB (CUDA). Build time: ~110s vs stuck.

## 9. Quantitative Impact

| Metric | Before (OpenAI 1536d) | After (Local 384d) | Improvement |
|--------|----------------------|-------------------|-------------|
| Storage per 100K memories | ~710 MB | **~215 MB** | **70% less** |
| ANN query time | ~12ms | **~3ms** | **4× faster** |
| Cost per 1K embeddings | ~$0.02 | **$0** | **Free** |
| API key required | Yes | **No** | Zero config |
| Network dependency | Always | **Only first download** | Offline-capable |
| Data privacy | Sent to OpenAI | **Stays local** | Full privacy |
| License | Proprietary | **Apache 2.0** | Open source |

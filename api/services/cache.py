"""Redis caching layer — retrieval results, assembled context, access counters."""

import hashlib
import json

import redis.asyncio as redis

from api.config import settings


def _cache_key(prefix: str, *parts: str) -> str:
    """Build a deterministic cache key."""
    raw = ":".join(parts)
    digest = hashlib.sha256(raw.encode()).hexdigest()[:16]
    return f"om:{prefix}:{digest}"


async def get_cached_retrieval(
    r: redis.Redis,
    prompt: str,
    subject_id: str,
    mode: str,
    top_k: int,
) -> dict | None:
    """Check if retrieval result is cached."""
    key = _cache_key("retrieve", prompt, subject_id, mode, str(top_k))
    data = await r.get(key)
    if data:
        return json.loads(data)
    return None


async def set_cached_retrieval(
    r: redis.Redis,
    prompt: str,
    subject_id: str,
    mode: str,
    top_k: int,
    result: dict,
    ttl: int = 60,
) -> None:
    """Cache a retrieval result."""
    key = _cache_key("retrieve", prompt, subject_id, mode, str(top_k))
    await r.setex(key, ttl, json.dumps(result))


async def get_cached_context(
    r: redis.Redis,
    subject_id: str,
    project_id: str | None = None,
) -> str | None:
    """Get cached assembled context for a subject."""
    pid = project_id or "none"
    key = _cache_key("context", subject_id, pid)
    return await r.get(key)


async def set_cached_context(
    r: redis.Redis,
    subject_id: str,
    context: str,
    project_id: str | None = None,
    ttl: int = 120,
) -> None:
    """Cache assembled context string."""
    pid = project_id or "none"
    key = _cache_key("context", subject_id, pid)
    await r.setex(key, ttl, context)


async def invalidate_subject_cache(
    r: redis.Redis,
    subject_id: str,
) -> None:
    """Invalidate all cached data for a subject after a write."""
    pattern = f"om:*:*{subject_id}*"
    # Simple approach: delete known context key
    await r.delete(_cache_key("context", subject_id, "none"))
    # For retrieval cache, we rely on TTL expiry (60s) since
    # pattern-based deletion with SCAN would be expensive
    # and the cache is short-lived anyway


async def increment_access_counter(
    r: redis.Redis,
    memory_id: str,
) -> None:
    """Buffer an access count increment in Redis (flushed every 60s by worker)."""
    key = f"om:access:{memory_id}"
    await r.incr(key)


async def flush_access_counters(
    r: redis.Redis,
    db_session_factory,
) -> dict:
    """Flush all access counters from Redis to Postgres. Called by worker."""
    from sqlalchemy import text

    pattern = "om:access:*"
    cursor = 0
    updates = {}
    total = 0

    while True:
        cursor, keys = await r.scan(cursor, match=pattern, count=100)
        for key in keys:
            # key is already a string when decode_responses=True
            memory_id = (key if isinstance(key, str) else key.decode()).split(":")[-1]
            count = int(await r.get(key) or 0)
            if count > 0:
                updates[memory_id] = count
        if cursor == 0:
            break

    if updates:
        async with db_session_factory() as db:
            async with db.begin():
                for memory_id, count in updates.items():
                    await db.execute(
                        text(
                            "UPDATE memories SET access_count = access_count + :count, "
                            "updated_at = NOW() WHERE id = :id"
                        ),
                        {"count": count, "id": memory_id},
                    )
                    # Also recompute frequency_score
                    import math
                    await db.execute(
                        text(
                            "UPDATE memories SET frequency_score = LEAST(LOG(2, access_count + 1) / 10.0, 1.0) "
                            "WHERE id = :id"
                        ),
                        {"id": memory_id},
                    )
                total = sum(updates.values())
            await db.commit()

        # Delete flushed counters
        await r.delete(*[f"om:access:{mid}" for mid in updates])

    return {"flushed": len(updates), "total_increments": total}

"""Background worker — embedding generation, score recompute, cleanup, access flush."""

import asyncio
import math

import redis.asyncio as redis
import structlog
from sqlalchemy import select, text, update

from api.config import settings
from api.database import async_session_factory
from api.models.memory import Memory
from api.services.embedding import get_provider
from api.services.cache import flush_access_counters

structlog.configure(
    processors=[
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.dev.ConsoleRenderer() if settings.debug else structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.stdlib.BoundLogger,
    context_class=dict,
    logger_factory=structlog.PrintLoggerFactory(),
    cache_logger_on_first_use=True,
)
logger = structlog.get_logger()


async def embed_unembedded():
    """Generate embeddings for memories that are missing them."""
    provider = await get_provider()
    while True:
        try:
            async with async_session_factory() as db:
                async with db.begin():
                    result = await db.execute(
                        select(Memory).where(Memory.embedding == None).limit(50)
                    )
                    memories = result.scalars().all()

                    if memories:
                        texts = [m.value for m in memories]
                        embeddings = await provider.embed_batch(texts)
                        for mem, emb in zip(memories, embeddings):
                            mem.embedding = emb
                        await db.commit()
                        logger.info("embedded_memories", count=len(memories))
        except Exception as e:
            logger.error("embedding_error", error=str(e))

        await asyncio.sleep(10)


async def flush_access_counts(r: redis.Redis):
    """Flush buffered access counters from Redis to Postgres."""
    while True:
        await asyncio.sleep(settings.access_flush_interval_sec)
        try:
            result = await flush_access_counters(r, async_session_factory)
            if result["flushed"] > 0:
                logger.info("flushed_access_counters", flushed=result["flushed"], total_increments=result["total_increments"])
        except Exception as e:
            logger.error("access_flush_error", error=str(e))


async def recompute_recency():
    """Recompute recency_score for all active memories."""
    while True:
        await asyncio.sleep(3600)  # hourly
        try:
            half_life = settings.recency_half_life_hours
            decay = math.log(2) / half_life

            async with async_session_factory() as db:
                async with db.begin():
                    await db.execute(
                        text(
                            "UPDATE memories SET recency_score = EXP(-:decay * "
                            "EXTRACT(EPOCH FROM (NOW() - created_at)) / 3600.0), "
                            "updated_at = NOW() "
                            "WHERE status = 'active'"
                        ),
                        {"decay": decay},
                    )
                    await db.commit()
            logger.info("recency_recomputed")
        except Exception as e:
            logger.error("recency_error", error=str(e))


async def cleanup_sessions():
    """Archive expired session memories."""
    while True:
        await asyncio.sleep(3600)  # hourly
        try:
            hours = settings.session_cleanup_hours
            async with async_session_factory() as db:
                async with db.begin():
                    result = await db.execute(
                        text(
                            "UPDATE memories SET status = 'archived', updated_at = NOW() "
                            "WHERE scope = 'session' "
                            "AND status = 'active' "
                            "AND created_at < NOW() - INTERVAL '1 hour' * :hours"
                        ),
                        {"hours": hours},
                    )
                    await db.commit()
                    if result.rowcount:
                        logger.info("archived_sessions", count=result.rowcount)
        except Exception as e:
            logger.error("session_cleanup_error", error=str(e))


async def decay_confidence():
    """Decay confidence for untouched active memories."""
    while True:
        await asyncio.sleep(86400 * settings.confidence_decay_days)  # e.g., every 30 days
        try:
            threshold = settings.confidence_stale_threshold
            rate = settings.confidence_decay_rate

            async with async_session_factory() as db:
                async with db.begin():
                    # Decay confidence
                    await db.execute(
                        text(
                            "UPDATE memories SET confidence = confidence * :rate, updated_at = NOW() "
                            "WHERE status = 'active' "
                            "AND updated_at < NOW() - INTERVAL '1 day' * :days"
                        ),
                        {"rate": rate, "days": settings.confidence_decay_days},
                    )
                    # Auto-stale if below threshold
                    await db.execute(
                        text(
                            "UPDATE memories SET status = 'stale', updated_at = NOW() "
                            "WHERE status = 'active' AND confidence < :threshold"
                        ),
                        {"threshold": threshold},
                    )
                    await db.commit()
            logger.info("confidence_decay_applied", rate=rate, stale_threshold=threshold)
        except Exception as e:
            logger.error("confidence_decay_error", error=str(e))


async def main():
    logger.info(
        "worker_starting",
        embedder=f"{settings.embedding_provider}/{settings.embedding_model}",
        access_flush_interval_s=settings.access_flush_interval_sec,
        recency_recompute="hourly",
        session_cleanup_hours=settings.session_cleanup_hours,
        confidence_decay_days=settings.confidence_decay_days,
    )

    r = redis.from_url(settings.redis_url, decode_responses=True)

    tasks = [
        asyncio.create_task(embed_unembedded()),
        asyncio.create_task(flush_access_counts(r)),
        asyncio.create_task(recompute_recency()),
        asyncio.create_task(cleanup_sessions()),
        asyncio.create_task(decay_confidence()),
    ]

    logger.info("all_jobs_started", count=5)
    await asyncio.gather(*tasks)


if __name__ == "__main__":
    asyncio.run(main())

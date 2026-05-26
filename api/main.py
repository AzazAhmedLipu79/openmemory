"""OpenMemory API — FastAPI application entrypoint."""

from contextlib import asynccontextmanager

import redis.asyncio as redis
from fastapi import FastAPI

from api.config import settings
from api.middleware.rate_limit import RateLimitMiddleware
from api.routes import health, memories, events, retrieve, search, context, graph


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.redis = redis.from_url(settings.redis_url, decode_responses=True)
    yield
    await app.state.redis.close()


app = FastAPI(
    title="OpenMemory",
    version="0.1.0",
    description="Universal memory protocol and engine for AI systems",
    lifespan=lifespan,
)

app.add_middleware(RateLimitMiddleware)

app.include_router(health.router, tags=["health"])
app.include_router(retrieve.router, prefix="/memories", tags=["retrieval"])
app.include_router(search.router, prefix="/memories", tags=["search"])
app.include_router(context.router, prefix="/memories", tags=["context"])
app.include_router(graph.router, prefix="/memories", tags=["graph"])
app.include_router(memories.router, prefix="/memories", tags=["memories"])
app.include_router(events.router, prefix="/events", tags=["events"])

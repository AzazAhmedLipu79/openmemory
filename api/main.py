"""OpenMemory API — FastAPI application entrypoint."""

import time
from contextlib import asynccontextmanager

import redis.asyncio as redis
import structlog
from fastapi import FastAPI, Request
from starlette.middleware.base import BaseHTTPMiddleware

from api.config import settings
from api.middleware.rate_limit import RateLimitMiddleware
from api.routes import health, memories, events, retrieve, search, context, graph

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


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Log every request: method, path, status, duration."""
    async def dispatch(self, request: Request, call_next):
        start = time.time()
        response = await call_next(request)
        duration_ms = round((time.time() - start) * 1000, 2)
        logger.info(
            "request",
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            duration_ms=duration_ms,
        )
        return response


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

app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(RateLimitMiddleware)

app.include_router(health.router, tags=["health"])
app.include_router(retrieve.router, prefix="/memories", tags=["retrieval"])
app.include_router(search.router, prefix="/memories", tags=["search"])
app.include_router(context.router, prefix="/memories", tags=["context"])
app.include_router(graph.router, prefix="/memories", tags=["graph"])
app.include_router(memories.router, prefix="/memories", tags=["memories"])
app.include_router(events.router, prefix="/events", tags=["events"])

"""Rate limiting middleware using Redis sliding window."""

import time

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from api.config import settings


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        redis_client = getattr(request.app.state, "redis", None)
        if redis_client is None:
            return await call_next(request)

        path = request.url.path
        method = request.method

        if "/retrieve" in path or "/context" in path or "/search" in path:
            burst = settings.rate_limit_retrieval_burst
        elif method in ("POST", "PATCH") and "/memories" in path:
            burst = settings.rate_limit_write_burst
        else:
            return await call_next(request)

        identifier = request.headers.get("x-api-key", request.client.host or "unknown")
        window_key = f"om:rate:{identifier}:{int(time.time())}"

        count = await redis_client.incr(window_key)
        if count == 1:
            await redis_client.expire(window_key, 1)

        if count > burst:
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests", "retry_after": 1},
                headers={"Retry-After": "1"},
            )

        return await call_next(request)

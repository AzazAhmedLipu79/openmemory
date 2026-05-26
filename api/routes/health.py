"""Health check endpoint."""

import time

from fastapi import APIRouter, Request
from sqlalchemy import text

router = APIRouter()
_start_time = time.time()


@router.get("/health")
async def health_check(request: Request):
    db_status = "disconnected"
    redis_status = "disconnected"

    try:
        from api.database import async_session_factory
        async with async_session_factory() as session:
            await session.execute(text("SELECT 1"))
        db_status = "connected"
    except Exception:
        pass

    try:
        await request.app.state.redis.ping()
        redis_status = "connected"
    except Exception:
        pass

    overall = "healthy" if db_status == "connected" and redis_status == "connected" else "degraded"

    return {
        "status": overall,
        "db": db_status,
        "redis": redis_status,
        "uptime_seconds": int(time.time() - _start_time),
    }

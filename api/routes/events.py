"""Immutable event log endpoint (cursor-paginated)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db
from api.models.memory import MemoryEvent

router = APIRouter()


@router.get("")
async def list_events(
    cursor: int | None = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    memory_id: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    query = select(MemoryEvent).order_by(MemoryEvent.id.asc())

    if cursor is not None:
        query = query.where(MemoryEvent.id > cursor)
    if memory_id:
        query = query.where(MemoryEvent.memory_id == memory_id)

    query = query.limit(limit + 1)
    result = await db.execute(query)
    events = result.scalars().all()

    has_more = len(events) > limit
    if has_more:
        events = events[:limit]

    return {
        "events": [
            {
                "id": e.id,
                "memory_id": e.memory_id,
                "event_type": e.event_type,
                "previous_value": e.previous_value,
                "new_value": e.new_value,
                "actor": e.actor,
                "timestamp": e.timestamp.isoformat() if e.timestamp else None,
            }
            for e in events
        ],
        "next_cursor": events[-1].id if events else None,
        "has_more": has_more,
    }

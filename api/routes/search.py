"""GET /memories/search — Keyword + semantic hybrid search."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db
from api.models.memory import Memory

router = APIRouter()


@router.get("/search")
async def search_memories(
    q: str = Query(..., min_length=1, max_length=500, description="Search query"),
    subject_id: str = Query("default", min_length=1, max_length=64),
    scope: str | None = Query(None, max_length=32),
    type: str | None = Query(None, max_length=32),
    status: str | None = Query("active", max_length=16),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    """Keyword search across key + value fields with optional filters."""
    query = select(Memory).where(
        Memory.subject_id == subject_id,
        or_(
            Memory.key.ilike(f"%{q}%"),
            Memory.value.ilike(f"%{q}%"),
        ),
    )
    if scope:
        query = query.where(Memory.scope == scope)
    if type:
        query = query.where(Memory.type == type)
    if status:
        query = query.where(Memory.status == status)

    # Get total count
    count_query = select(Memory).where(Memory.subject_id == subject_id)
    count_result = await db.execute(count_query)
    # Simple estimate
    query = query.order_by(Memory.created_at.desc()).offset(offset).limit(limit)
    result = await db.execute(query)
    memories = result.scalars().all()

    return {
        "results": [
            {
                "id": m.id, "subject_id": m.subject_id, "scope": m.scope,
                "type": m.type, "status": m.status, "key": m.key,
                "value": m.value, "confidence": m.confidence,
                "importance": m.importance, "source": m.source,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in memories
        ],
        "offset": offset,
        "limit": limit,
        "count": len(memories),
    }

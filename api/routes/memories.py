"""Memory CRUD endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db
from api.models.memory import Memory, MemoryEvent
from api.services.memory_store import write_memory, write_memories_batch

router = APIRouter()


class MemoryWriteRequest(BaseModel):
    type: str = Field(min_length=1, max_length=32, description="Memory type: preference, fact, belief, task, episodic, procedural")
    scope: str = Field(default="user", min_length=1, max_length=32, description="Lifetime: user (permanent), project, session (24h), team")
    key: str = Field(min_length=1, max_length=255, pattern=r'^[a-z0-9_-]+$', description="Short unique identifier, e.g. 'preferred_language'. Lowercase letters, digits, hyphens, underscores only.")
    value: str = Field(min_length=1, max_length=10000, description="The memory content itself")
    confidence: float = Field(default=0.5, ge=0.0, le=1.0, description="Certainty. explicit=0.90-0.95, inferred=0.50-0.65")
    importance: float = Field(default=0.5, ge=0.0, le=1.0, description="Long-term relevance. prefs/procedures=0.80-0.90, episodic=0.20-0.40")
    source: str = Field(default="inferred", min_length=1, max_length=32, description="How known: explicit (user said), observed (pattern), inferred (deduced)")


class BatchWriteRequest(BaseModel):
    subject_id: str = Field(min_length=1, max_length=64)
    memories: list[MemoryWriteRequest]
    actor: str = "system"


class MemoryResponse(BaseModel):
    id: str
    subject_id: str
    scope: str
    type: str
    status: str
    key: str
    value: str
    confidence: float
    importance: float
    source: str
    created_at: str

    model_config = {"from_attributes": True}


@router.post("", response_model=MemoryResponse, status_code=201)
async def create_memory(
    body: MemoryWriteRequest,
    request: Request,
    subject_id: str = "default",
    actor: str = "system",
    db: AsyncSession = Depends(get_db),
):
    memory = await write_memory(
        db,
        subject_id=subject_id,
        scope=body.scope,
        type=body.type,
        key=body.key,
        value=body.value,
        confidence=body.confidence,
        importance=body.importance,
        source=body.source,
        actor=actor,
    )
    # Invalidate cache after write
    redis_client = getattr(request.app.state, "redis", None)
    if redis_client:
        from api.services.cache import invalidate_subject_cache
        await invalidate_subject_cache(redis_client, subject_id)
    return MemoryResponse(
        id=memory.id,
        subject_id=memory.subject_id,
        scope=memory.scope,
        type=memory.type,
        status=memory.status,
        key=memory.key,
        value=memory.value,
        confidence=memory.confidence,
        importance=memory.importance,
        source=memory.source,
        created_at=memory.created_at.isoformat() if memory.created_at else "",
    )


@router.post("/batch", status_code=201)
async def create_memories_batch(
    body: BatchWriteRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    if len(body.memories) > 50:
        raise HTTPException(status_code=400, detail="Maximum 50 memories per batch")

    memories = await write_memories_batch(
        db,
        subject_id=body.subject_id,
        memories_data=[m.model_dump() for m in body.memories],
        actor=body.actor,
    )
    # Invalidate cache
    redis_client = getattr(request.app.state, "redis", None)
    if redis_client:
        from api.services.cache import invalidate_subject_cache
        await invalidate_subject_cache(redis_client, body.subject_id)
    return {"created": len(memories), "memory_ids": [m.id for m in memories]}


@router.get("")
async def list_memories(
    subject_id: str = Query(..., min_length=1, max_length=64, description="Subject/owner ID"),
    scope: str | None = Query(None, max_length=32, description="Filter by scope: user, project, session, team"),
    type: str | None = Query(None, max_length=32, description="Filter by memory type"),
    status: str | None = Query("active", max_length=16, description="Filter by status: active, stale, superseded, archived"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    limit: int = Query(50, ge=1, le=200, description="Max results per page"),
    sort_by: str = Query("created_at", max_length=32, description="Sort field: created_at, updated_at, confidence, importance"),
    db: AsyncSession = Depends(get_db),
):
    """List memories for a subject with pagination and filters."""
    allowed_sort = {"created_at", "updated_at", "confidence", "importance"}
    if sort_by not in allowed_sort:
        raise HTTPException(status_code=400, detail=f"sort_by must be one of: {', '.join(sorted(allowed_sort))}")

    sort_col = getattr(Memory, sort_by, Memory.created_at)

    # Build filtered count query
    filters = [Memory.subject_id == subject_id]
    if scope:
        filters.append(Memory.scope == scope)
    if type:
        filters.append(Memory.type == type)
    if status:
        filters.append(Memory.status == status)

    count_result = await db.execute(select(func.count()).select_from(Memory).where(*filters))
    total = count_result.scalar() or 0

    # Build data query
    query = select(Memory).where(*filters).order_by(sort_col.desc()).offset(offset).limit(limit)
    result = await db.execute(query)
    memories = result.scalars().all()

    return {
        "memories": [
            {
                "id": m.id, "subject_id": m.subject_id, "scope": m.scope,
                "type": m.type, "status": m.status, "key": m.key,
                "value": m.value, "confidence": m.confidence,
                "importance": m.importance, "source": m.source,
                "created_at": m.created_at.isoformat() if m.created_at else None,
                "updated_at": m.updated_at.isoformat() if m.updated_at else None,
            }
            for m in memories
        ],
        "total": total,
        "offset": offset,
        "limit": limit,
    }


@router.get("/{memory_id}", response_model=MemoryResponse)
async def get_memory(memory_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Memory).where(Memory.id == memory_id))
    memory = result.scalar_one_or_none()
    if memory is None:
        raise HTTPException(status_code=404, detail="Memory not found")
    return MemoryResponse(
        id=memory.id,
        subject_id=memory.subject_id,
        scope=memory.scope,
        type=memory.type,
        status=memory.status,
        key=memory.key,
        value=memory.value,
        confidence=memory.confidence,
        importance=memory.importance,
        source=memory.source,
        created_at=memory.created_at.isoformat() if memory.created_at else "",
    )


class StatusUpdateRequest(BaseModel):
    status: str


@router.patch("/{memory_id}/status")
async def update_memory_status(
    memory_id: str,
    body: StatusUpdateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Mark a memory as stale, superseded, or archived (never deleted)."""
    if body.status not in ("stale", "superseded", "archived"):
        raise HTTPException(status_code=400, detail="Status must be: stale, superseded, or archived")

    result = await db.execute(select(Memory).where(Memory.id == memory_id))
    memory = result.scalar_one_or_none()
    if memory is None:
        raise HTTPException(status_code=404, detail="Memory not found")

    previous_status = memory.status
    memory.status = body.status

    event = MemoryEvent(
        memory_id=memory.id,
        event_type="staled" if body.status == "stale" else body.status + "d",
        previous_value={"status": previous_status},
        new_value={"status": body.status},
        actor="api",
    )
    db.add(event)

    redis_client = getattr(request.app.state, "redis", None)
    if redis_client:
        from api.services.cache import invalidate_subject_cache
        await invalidate_subject_cache(redis_client, memory.subject_id)

    return {"memory_id": memory.id, "status": memory.status, "previous": previous_status}

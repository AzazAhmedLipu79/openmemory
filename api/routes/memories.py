"""Memory CRUD endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db
from api.models.memory import Memory, MemoryEvent
from api.services.memory_store import write_memory, write_memories_batch

router = APIRouter()


class MemoryWriteRequest(BaseModel):
    type: str
    scope: str = "user"
    key: str
    value: str
    confidence: float = 0.5
    importance: float = 0.5
    source: str = "inferred"


class BatchWriteRequest(BaseModel):
    subject_id: str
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

"""Memory write logic — store, event log, contradiction check."""

from sqlalchemy.ext.asyncio import AsyncSession

from api.models.memory import Memory, MemoryEvent
from api.services.contradiction import detect_contradiction, resolve_contradiction


async def write_memory(
    db: AsyncSession,
    *,
    subject_id: str,
    scope: str,
    type: str,
    key: str,
    value: str,
    confidence: float = 0.5,
    importance: float = 0.5,
    source: str = "inferred",
    actor: str = "system",
    embedding: list[float] | None = None,
) -> Memory:
    """Write a single memory with contradiction check and event logging."""
    existing = await detect_contradiction(db, subject_id, key, value, confidence, source)
    if existing:
        await resolve_contradiction(db, existing, confidence, source, actor)

    memory = Memory(
        subject_id=subject_id,
        scope=scope,
        type=type,
        key=key,
        value=value,
        confidence=confidence,
        importance=importance,
        source=source,
        embedding=embedding,
    )
    db.add(memory)
    await db.flush()

    event = MemoryEvent(
        memory_id=memory.id,
        event_type="created",
        new_value={"subject_id": subject_id, "scope": scope, "type": type, "key": key, "value": value, "confidence": confidence},
        actor=actor,
    )
    db.add(event)

    return memory


async def write_memories_batch(
    db: AsyncSession,
    *,
    subject_id: str,
    memories_data: list[dict],
    actor: str = "system",
) -> list[Memory]:
    """Write multiple memories in a single transaction (up to 50)."""
    created = []
    for data in memories_data:
        memory = await write_memory(
            db,
            subject_id=subject_id,
            scope=data["scope"],
            type=data["type"],
            key=data["key"],
            value=data["value"],
            confidence=data.get("confidence", 0.5),
            importance=data.get("importance", 0.5),
            source=data.get("source", "inferred"),
            actor=actor,
        )
        created.append(memory)
    return created

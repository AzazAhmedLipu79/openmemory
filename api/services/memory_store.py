"""Memory write logic — store, event log, contradiction check."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.models.memory import Memory, MemoryEvent, MemoryRelation, Subject
from api.services.contradiction import detect_contradiction, resolve_contradiction


async def _ensure_subject(db: AsyncSession, subject_id: str) -> None:
    """Auto-create a Subject row if one doesn't exist for this subject_id."""
    existing = await db.execute(select(Subject).where(Subject.id == subject_id))
    if existing.scalar_one_or_none() is None:
        db.add(Subject(id=subject_id, type="unknown", name=subject_id))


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
    await _ensure_subject(db, subject_id)

    existing = await detect_contradiction(db, subject_id, key, value, confidence, source)
    superseded_id = None
    if existing:
        action = await resolve_contradiction(db, existing, confidence, source, actor)
        if action == "supersede":
            superseded_id = existing.id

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

    # Auto-create relation if this memory superseded an older one
    if superseded_id:
        db.add(MemoryRelation(
            from_memory_id=memory.id,
            to_memory_id=superseded_id,
            relation_type="contradicts",
            weight=1.0,
        ))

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

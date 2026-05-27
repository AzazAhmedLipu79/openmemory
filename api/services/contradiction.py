"""Contradiction detection and resolution (Section 9 of requirements)."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.models.memory import Memory, MemoryEvent


async def detect_contradiction(
    db: AsyncSession,
    subject_id: str,
    key: str,
    new_value: str,
    new_confidence: float,
    source: str,
) -> Memory | None:
    """Detect if a new memory contradicts an existing active/stale memory.
    Detection: same (subject_id, key) with different value.
    """
    result = await db.execute(
        select(Memory).where(
            Memory.subject_id == subject_id,
            Memory.key == key,
            Memory.status.in_(["active", "stale"]),
        ).order_by(Memory.created_at.desc()).limit(1)
    )
    existing = result.scalar_one_or_none()

    if existing is None:
        return None

    if existing.value != new_value:
        return existing

    return None


async def resolve_contradiction(
    db: AsyncSession,
    existing: Memory,
    new_confidence: float,
    source: str,
    actor: str = "system",
) -> str:
    """Resolve a contradiction. Returns: 'supersede', 'decay', or 'keep'."""
    if source == "explicit":
        await _supersede_memory(db, existing, actor)
        return "supersede"

    if new_confidence > existing.confidence + 0.2:
        await _supersede_memory(db, existing, actor)
        return "supersede"

    new_conf = max(existing.confidence * 0.8, 0.0)
    event = MemoryEvent(
        memory_id=existing.id,
        event_type="decayed",
        previous_value={"confidence": existing.confidence},
        new_value={"confidence": new_conf},
        actor=actor,
    )
    db.add(event)
    existing.confidence = new_conf
    return "decay"


async def _supersede_memory(db: AsyncSession, memory: Memory, actor: str) -> None:
    previous_status = memory.status
    memory.status = "superseded"
    event = MemoryEvent(
        memory_id=memory.id,
        event_type="superseded",
        previous_value={"status": previous_status},
        new_value={"status": "superseded"},
        actor=actor,
    )
    db.add(event)

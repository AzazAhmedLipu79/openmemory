"""Bidirectional graph traversal with depth-decay scoring."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.models.memory import Memory, MemoryRelation

DEPTH_DECAY = 0.7  # per-level multiplier


async def traverse_graph(
    db: AsyncSession,
    memory_id: str,
    parent_score: float,
    max_depth: int,
    seen_ids: set,
    current_depth: int = 1,
) -> list[tuple[Memory, float]]:
    """Recursively traverse relations from a memory, scoring by depth decay."""
    if current_depth > max_depth:
        return []

    result = await db.execute(
        select(MemoryRelation).where(MemoryRelation.from_memory_id == memory_id)
    )
    relations = result.scalars().all()

    found = []
    for rel in relations:
        if rel.to_memory_id in seen_ids:
            continue

        mem_result = await db.execute(
            select(Memory).where(Memory.id == rel.to_memory_id)
        )
        memory = mem_result.scalar_one_or_none()

        if memory is None or memory.status == "archived":
            continue

        score = parent_score * rel.weight * (DEPTH_DECAY ** current_depth)
        seen_ids.add(memory.id)
        found.append((memory, score))

        deeper = await traverse_graph(
            db, memory.id, score, max_depth, seen_ids, current_depth + 1
        )
        found.extend(deeper)

    return found


async def get_relations(
    db: AsyncSession,
    memory_id: str,
    depth: int = 2,
    direction: str = "both",
) -> dict:
    """Get all relations for a memory, traversed to given depth."""
    nodes = []
    edges = []
    seen = {memory_id}

    mem_result = await db.execute(select(Memory).where(Memory.id == memory_id))
    root = mem_result.scalar_one_or_none()

    if root is None:
        return {"nodes": [], "edges": []}

    nodes.append({
        "id": root.id, "key": root.key, "value": root.value,
        "type": root.type, "scope": root.scope, "status": root.status,
        "depth": 0,
    })

    # Forward traversal
    if direction in ("forward", "both"):
        await _traverse_direction(db, memory_id, depth, "forward", nodes, edges, seen)

    # Reverse traversal
    if direction in ("reverse", "both"):
        await _traverse_direction(db, memory_id, depth, "reverse", nodes, edges, seen)

    return {"nodes": nodes, "edges": edges}


async def _traverse_direction(db, memory_id, max_depth, direction, nodes, edges, seen, current_depth=1):
    if current_depth > max_depth:
        return

    if direction == "forward":
        col = MemoryRelation.from_memory_id
        target_col = MemoryRelation.to_memory_id
    else:
        col = MemoryRelation.to_memory_id
        target_col = MemoryRelation.from_memory_id

    result = await db.execute(select(MemoryRelation).where(col == memory_id))
    relations = result.scalars().all()

    for rel in relations:
        target_id = rel.to_memory_id if direction == "forward" else rel.from_memory_id
        if target_id in seen:
            continue

        mem_result = await db.execute(select(Memory).where(Memory.id == target_id))
        mem = mem_result.scalar_one_or_none()
        if mem is None:
            continue

        seen.add(target_id)
        nodes.append({
            "id": mem.id, "key": mem.key, "value": mem.value,
            "type": mem.type, "scope": mem.scope, "status": mem.status,
            "depth": current_depth,
        })
        edges.append({
            "from": rel.from_memory_id,
            "to": rel.to_memory_id,
            "type": rel.relation_type,
            "weight": rel.weight,
        })

        await _traverse_direction(db, target_id, max_depth, direction, nodes, edges, seen, current_depth + 1)

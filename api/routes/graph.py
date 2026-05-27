"""Graph endpoints — traverse relations, create links between memories."""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db
from api.models.memory import MemoryRelation
from api.services.graph import get_relations

router = APIRouter()


class RelationCreateRequest(BaseModel):
    from_memory_id: str = Field(min_length=1, max_length=32)
    to_memory_id: str = Field(min_length=1, max_length=32)
    relation_type: str = Field(default="related_to", max_length=32, description="e.g. depends_on, related_to, contradicts, supersedes")
    weight: float = Field(default=1.0, ge=0.0, le=1.0)


@router.post("/relations", status_code=201)
async def create_relation(
    body: RelationCreateRequest,
    db: AsyncSession = Depends(get_db),
):
    """Link two memories together. Powers the graph traversal engine."""
    if body.from_memory_id == body.to_memory_id:
        raise HTTPException(status_code=400, detail="Cannot relate a memory to itself")

    relation = MemoryRelation(
        from_memory_id=body.from_memory_id,
        to_memory_id=body.to_memory_id,
        relation_type=body.relation_type,
        weight=body.weight,
    )
    db.add(relation)
    await db.flush()

    return {
        "from_memory_id": relation.from_memory_id,
        "to_memory_id": relation.to_memory_id,
        "relation_type": relation.relation_type,
        "weight": relation.weight,
    }


@router.get("/graph/{memory_id}")
async def memory_graph(
    memory_id: str,
    depth: int = Query(2, ge=1, le=5),
    direction: str = Query("both", max_length=16),
    db: AsyncSession = Depends(get_db),
):
    """Traverse the relation graph from a memory."""
    if len(memory_id) < 1 or len(memory_id) > 32:
        raise HTTPException(status_code=400, detail="Invalid memory_id length")
    if direction not in ("forward", "reverse", "both"):
        direction = "both"
    return await get_relations(db, memory_id, depth=depth, direction=direction)

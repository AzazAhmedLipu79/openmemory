"""GET /memories/graph/{id} — Traverse relations from a memory."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db
from api.services.graph import get_relations

router = APIRouter()


@router.get("/graph/{memory_id}")
async def memory_graph(
    memory_id: str,
    depth: int = Query(2, ge=1, le=5),
    direction: str = Query("both"),
    db: AsyncSession = Depends(get_db),
):
    """Traverse the relation graph from a memory."""
    if direction not in ("forward", "reverse", "both"):
        direction = "both"
    return await get_relations(db, memory_id, depth=depth, direction=direction)

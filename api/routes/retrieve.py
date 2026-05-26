"""POST /memories/retrieve — Smart retrieval for AI context injection."""

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db
from api.services.retrieval import retrieve

router = APIRouter()


class RetrievalRequest(BaseModel):
    prompt: str
    subject_id: str = "default"
    active_scope: str = "user"
    mode: str = "smart"
    top_k: int = 12
    min_score: float = 0.35
    scope_filter: list[str] | None = None
    type_filter: list[str] | None = None
    status_filter: list[str] | None = None
    include_relations: bool = True
    traverse_depth: int = 2


@router.post("/retrieve")
async def retrieve_memories(
    body: RetrievalRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Smart retrieval: embed query → ANN → score → graph → assemble context."""
    redis_client = getattr(request.app.state, "redis", None)
    result = await retrieve(
        db,
        prompt=body.prompt,
        subject_id=body.subject_id,
        active_scope=body.active_scope,
        mode=body.mode,
        top_k=body.top_k,
        min_score=body.min_score,
        scope_filter=body.scope_filter,
        type_filter=body.type_filter,
        status_filter=body.status_filter,
        include_relations=body.include_relations,
        traverse_depth=body.traverse_depth,
        redis_client=redis_client,
    )
    return result

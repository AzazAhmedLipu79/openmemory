"""POST /memories/retrieve — Smart retrieval for AI context injection."""

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db
from api.services.retrieval import retrieve

router = APIRouter()


class RetrievalRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=5000, description="The query to search memories for")
    subject_id: str = Field(default="default", min_length=1, max_length=64)
    active_scope: str = Field(default="user", max_length=32)
    mode: str = Field(default="smart", max_length=16)
    top_k: int = Field(default=12, ge=1, le=100)
    min_score: float = Field(default=0.35, ge=0.0, le=1.0)
    scope_filter: list[str] | None = None
    type_filter: list[str] | None = None
    status_filter: list[str] | None = None
    include_relations: bool = True
    traverse_depth: int = Field(default=2, ge=0, le=5)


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

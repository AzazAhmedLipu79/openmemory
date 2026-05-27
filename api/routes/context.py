"""POST /memories/context — Assembled context string for a prompt."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db
from api.services.retrieval import retrieve

router = APIRouter()


class ContextRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=5000)
    subject_id: str = Field(default="default", min_length=1, max_length=64)
    project_id: str | None = None
    mode: str = Field(default="smart", max_length=16)
    top_k: int = Field(default=8, ge=1, le=100)


@router.post("/context")
async def get_context(
    body: ContextRequest,
    db: AsyncSession = Depends(get_db),
):
    """Returns assembled_context string — ready to inject into AI system prompt."""
    result = await retrieve(
        db,
        prompt=body.prompt,
        subject_id=body.subject_id,
        active_scope="project" if body.project_id else "user",
        mode=body.mode,
        top_k=body.top_k,
        include_relations=False,
        traverse_depth=0,
    )
    return {"assembled_context": result["assembled_context"]}

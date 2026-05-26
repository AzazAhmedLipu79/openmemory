"""POST /memories/context — Assembled context string for a prompt."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import get_db
from api.services.retrieval import retrieve

router = APIRouter()


class ContextRequest(BaseModel):
    prompt: str
    subject_id: str = "default"
    project_id: str | None = None
    mode: str = "smart"
    top_k: int = 8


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

"""Smart retrieval engine — multi-signal scoring + two-phase ANN pipeline."""

import math

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from api.config import settings
from api.models.memory import Memory, Subject
from api.services.embedding import get_provider
from api.services.graph import traverse_graph

MODE_WEIGHTS = {
    "smart":   {"sem": 0.40, "rec": 0.20, "imp": 0.20, "freq": 0.10},
    "focused": {"sem": 0.55, "rec": 0.15, "imp": 0.15, "freq": 0.15},
    "deep":    {"sem": 0.30, "rec": 0.10, "imp": 0.25, "freq": 0.05},
    "working": {"sem": 0.50, "rec": 0.40, "imp": 0.05, "freq": 0.05},
}

STATUS_MULTIPLIERS = {
    "active": 1.0,
    "stale": 0.4,
    "superseded": 0.1,
    "archived": 0.0,
}


def compute_score(
    memory: Memory,
    semantic_similarity: float,
    weights: dict,
    active_scope: str,
    subject_type: str | None = None,
) -> float:
    """Compute composite retrieval score for a single memory.

    subject_type enriches accuracy: known user subjects get personalized boosts,
    project subjects emphasize project-scoped memories, team subjects widen scope.
    """
    raw = (
        semantic_similarity * weights["sem"] +
        memory.recency_score * weights["rec"] +
        memory.importance * weights["imp"] +
        memory.frequency_score * weights["freq"]
    )

    scope_bonus = 1.0
    if memory.scope == active_scope:
        scope_bonus = 1.20
    elif active_scope in ("project", "team") and memory.scope in ("user", "project", "team"):
        scope_bonus = 1.10

    # Subject-type enrichment: known subjects get tuned scope bonuses
    if subject_type and subject_type != "unknown":
        if subject_type == "user" and memory.scope == "user":
            scope_bonus = max(scope_bonus, 1.15)  # personal memories matter more for users
        elif subject_type == "project" and memory.scope == "project":
            scope_bonus = max(scope_bonus, 1.15)  # project memories matter more for projects
        elif subject_type == "team" and memory.scope in ("team", "project"):
            scope_bonus = max(scope_bonus, 1.12)  # team scope gets wider relevance

    status_mult = STATUS_MULTIPLIERS.get(memory.status, 0.0)

    return raw * scope_bonus * status_mult


def compute_cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Cosine similarity between two vectors. Returns 0.0-1.0."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return max(0.0, min(1.0, (dot / (norm_a * norm_b) + 1.0) / 2.0))


async def retrieve(
    db: AsyncSession,
    *,
    prompt: str,
    subject_id: str,
    active_scope: str = "user",
    mode: str = "smart",
    top_k: int = 12,
    min_score: float = 0.35,
    scope_filter: list[str] | None = None,
    type_filter: list[str] | None = None,
    status_filter: list[str] | None = None,
    include_relations: bool = True,
    traverse_depth: int = 2,
    redis_client=None,
    use_cache: bool = True,
) -> dict:
    """Full retrieval pipeline: embed → ANN pre-filter → score → graph → assemble."""

    # Cache check
    if redis_client and use_cache:
        cached = await _try_cache(redis_client, prompt, subject_id, mode, top_k)
        if cached:
            return cached

    if mode not in MODE_WEIGHTS:
        mode = "smart"
    weights = MODE_WEIGHTS[mode]

    # Enrich retrieval with subject metadata (known subject types get scope boost)
    subject_type = None
    subject_result = await db.execute(select(Subject).where(Subject.id == subject_id))
    subject = subject_result.scalar_one_or_none()
    if subject and subject.type != "unknown":
        subject_type = subject.type

    if scope_filter is None:
        scope_filter = ["user", "project", "team", "session"]
    if status_filter is None:
        status_filter = ["active", "stale"] if mode == "deep" else ["active"]
    if mode == "working":
        scope_filter = ["session"]
    if mode == "focused":
        scope_filter = ["session"]

    # 1. Generate embedding for the prompt
    provider = await get_provider()
    query_embedding = await provider.embed(prompt)

    # 2. Phase A: ANN pre-filter — 3× top_k candidates
    ann_limit = top_k * 3
    ann_query = (
        select(Memory)
        .where(
            Memory.subject_id == subject_id,
            Memory.scope.in_(scope_filter),
            Memory.status.in_(status_filter),
        )
    )
    if type_filter:
        ann_query = ann_query.where(Memory.type.in_(type_filter))

    ann_query = ann_query.order_by(
        Memory.embedding.cosine_distance(query_embedding)
    ).limit(ann_limit)

    result = await db.execute(ann_query)
    candidates = result.scalars().all()

    # 3. Phase B: score + re-rank
    scored = []
    for mem in candidates:
        sem_sim = compute_cosine_similarity(
            query_embedding,
            list(mem.embedding) if mem.embedding is not None else [],
        )
        score = compute_score(mem, sem_sim, weights, active_scope, subject_type)
        if score >= min_score:
            scored.append((mem, score))

    scored.sort(key=lambda x: x[1], reverse=True)
    top_memories = scored[:top_k]

    # 4. Graph traversal on top_k only
    graph_nodes = []
    if include_relations and traverse_depth > 0:
        seen_ids = {m.id for m, _ in top_memories}
        for mem, parent_score in top_memories:
            related = await traverse_graph(db, mem.id, parent_score, traverse_depth, seen_ids)
            graph_nodes.extend(related)

    # 5. Deduplicate — keep higher score
    all_memories = {m.id: (m, s) for m, s in top_memories}
    for mem, score in graph_nodes:
        if mem.id not in all_memories or score > all_memories[mem.id][1]:
            all_memories[mem.id] = (mem, score)

    # 6. Sort final results
    final = sorted(all_memories.values(), key=lambda x: x[1], reverse=True)

    # 7. Assemble context string
    context_parts = []
    for mem, score in final:
        context_parts.append(mem.value)

    assembled_context = ". ".join(context_parts)
    if assembled_context and not assembled_context.endswith("."):
        assembled_context += "."

    result = {
        "memories": [
            {
                "id": m.id,
                "subject_id": m.subject_id,
                "scope": m.scope,
                "type": m.type,
                "status": m.status,
                "key": m.key,
                "value": m.value,
                "confidence": float(m.confidence),
                "importance": float(m.importance),
                "source": m.source,
                "score": float(round(s, 4)),
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m, s in final
        ],
        "assembled_context": assembled_context,
        "graph_nodes_traversed": len(graph_nodes),
        "conflicts_suppressed": sum(1 for m, _ in final if m.status == "superseded"),
    }

    # Cache result
    if redis_client and use_cache:
        from api.services.cache import set_cached_retrieval, increment_access_counter
        await set_cached_retrieval(redis_client, prompt, subject_id, mode, top_k, result)
        # Increment access counters for retrieved memories (deferred write via Redis)
        for m, _ in final[:top_k]:
            await increment_access_counter(redis_client, m.id)

    return result


async def _try_cache(redis_client, prompt: str, subject_id: str, mode: str, top_k: int) -> dict | None:
    """Try to get cached retrieval result. Returns None on miss."""
    try:
        from api.services.cache import get_cached_retrieval
        return await get_cached_retrieval(redis_client, prompt, subject_id, mode, top_k)
    except Exception:
        return None

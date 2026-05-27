"""OpenMemory MCP Server — exposes retrieve + write as tools for Claude/Cursor."""

import os
from typing import Annotated

import httpx
from mcp.server.fastmcp import FastMCP

API_URL = os.getenv("OPENMEMORY_API_URL", "http://localhost:8000")

mcp = FastMCP("OpenMemory", json_response=True)


@mcp.tool()
async def openmemory_retrieve(
    query: Annotated[str, "What to search for in stored memories"],
    subject_id: Annotated[str, "Your user/project ID"] = "default",
    mode: Annotated[str, "smart, focused, deep, or working"] = "smart",
    top_k: Annotated[int, "Max memories to return"] = 8,
) -> str:
    """Retrieve relevant memories for a given prompt. Returns assembled context
    string ready to inject into your system prompt. Use BEFORE reasoning on any
    non-trivial request involving tasks, preferences, or project knowledge."""
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"{API_URL}/memories/retrieve",
            json={
                "prompt": query,
                "subject_id": subject_id,
                "mode": mode,
                "top_k": top_k,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        return data.get("assembled_context", "No relevant memories found.")


@mcp.tool()
async def openmemory_write(
    content: Annotated[str, "The memory content to store"],
    key: Annotated[str, "Short unique identifier, e.g. 'preferred_language' or 'deploy_process'"],
    type: Annotated[str, "Type: preference, fact, belief, task, episodic, or procedural"] = "fact",
    subject_id: Annotated[str, "Owner ID. Use 'default' for personal, project name for shared"] = "default",
    confidence: Annotated[float, "Certainty (0.0-1.0). explicit source = 0.90-0.95. inferred = 0.50-0.65. facts/procedures should be higher than beliefs/episodic"] = 0.9,
    importance: Annotated[float, "Long-term relevance (0.0-1.0). prefs/procedures = 0.80-0.90, episodic = 0.20-0.40, facts = 0.70-0.85"] = 0.8,
    source: Annotated[str, "How you know: 'explicit' (user said directly), 'observed' (noticed pattern), 'inferred' (deduced)"] = "inferred",
    scope: Annotated[str, "Lifetime: 'user' (permanent personal), 'project' (shared), 'session' (24h TTL), 'team'"] = "user",
) -> dict:
    """Write a memory to shared storage. All agents can retrieve it later.

    CONFIDENCE GUIDE - use these numbers:
    - explicit source + fact type = 0.90 to 0.95 (near certain)
    - explicit source + preference = 0.85 to 0.90 (user stated)
    - observed source + fact = 0.70 to 0.85 (noticed a pattern)
    - inferred source + belief = 0.50 to 0.65 (educated guess)
    - episodic memories = 0.60 to 0.80 (events, memory fallible)

    IMPORTANCE GUIDE - use these numbers:
    - preferences and procedures = 0.80 to 0.90 (affects every decision)
    - project facts = 0.70 to 0.85 (core knowledge)
    - tasks = 0.50 to 0.70 (matters until done)
    - team conventions = 0.50 to 0.70
    - episodic and session memories = 0.20 to 0.40 (temporary context)

    Use AFTER meaningful interactions. Store preferences, facts,
    architecture decisions, workflows, repeated behaviors, tasks.
    Do NOT store one-off statements, emotional noise, or ambiguous guesses."""
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(
            f"{API_URL}/memories",
            params={"subject_id": subject_id, "actor": "mcp"},
            json={
                "type": type,
                "scope": scope,
                "key": key,
                "value": content,
                "confidence": confidence,
                "importance": importance,
                "source": source,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        return {"memory_id": data["id"], "status": "stored"}


@mcp.tool()
async def openmemory_health() -> dict:
    """Check if OpenMemory is reachable and healthy."""
    async with httpx.AsyncClient(timeout=5) as client:
        resp = await client.get(f"{API_URL}/health")
        return resp.json()


@mcp.tool()
async def openmemory_link(
    from_id: Annotated[str, "Source memory ID to link FROM"],
    to_id: Annotated[str, "Target memory ID to link TO"],
    relation: Annotated[str, "Relationship: 'depends_on', 'related_to', 'contradicts', 'supersedes'"] = "related_to",
    weight: Annotated[float, "Connection strength 0.0-1.0. Use 0.9+ for strong dependencies"] = 0.8,
) -> dict:
    """Link two memories together to build a knowledge graph.
    
    Use this when:
    - One memory depends on another (e.g., deploy process depends on tech stack)
    - Two memories are related (e.g., editor preference relates to language)
    - A contradiction was detected (use 'contradicts')
    - A memory supersedes an older one (use 'supersedes')
    
    These links power the graph traversal engine during retrieval,
    surfacing connected knowledge that pure vector search would miss."""
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(
            f"{API_URL}/memories/relations",
            json={
                "from_memory_id": from_id,
                "to_memory_id": to_id,
                "relation_type": relation,
                "weight": weight,
            },
        )
        resp.raise_for_status()
        return resp.json()


if __name__ == "__main__":
    mcp.run(transport="stdio")

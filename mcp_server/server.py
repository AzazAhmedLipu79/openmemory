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
    key: Annotated[str, "Short identifier (e.g., 'preferred_language')"],
    type: Annotated[str, "preference, fact, belief, task, episodic, or procedural"] = "fact",
    subject_id: Annotated[str, "Your user/project ID"] = "default",
    confidence: Annotated[float, "How certain this is (0.0-1.0)"] = 0.9,
    source: Annotated[str, "explicit (user stated) or inferred"] = "inferred",
    scope: Annotated[str, "user, project, session, or team"] = "user",
) -> dict:
    """Write a new memory to OpenMemory. Use AFTER meaningful interactions
    where stable knowledge is observed — preferences, facts, architecture
    decisions, workflows, repeated behaviors, long-term tasks."""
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


if __name__ == "__main__":
    mcp.run(transport="stdio")

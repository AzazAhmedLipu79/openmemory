"""Embedding provider abstraction — local-first, cloud-optional."""

import asyncio
from concurrent.futures import ThreadPoolExecutor

from api.config import settings

_executor = ThreadPoolExecutor(max_workers=2)


class EmbeddingProvider:
    """Base class for embedding providers."""

    async def embed(self, text: str) -> list[float]:
        raise NotImplementedError

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [await self.embed(t) for t in texts]


class LocalEmbeddingProvider(EmbeddingProvider):
    """sentence-transformers — Apache 2.0, runs on CPU."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(model_name)

    async def embed(self, text: str) -> list[float]:
        loop = asyncio.get_running_loop()
        result = await loop.run_in_executor(_executor, self.model.encode, text)
        return result.tolist()

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        loop = asyncio.get_running_loop()
        results = await loop.run_in_executor(_executor, self.model.encode, texts)
        return results.tolist()


class OpenAIEmbeddingProvider(EmbeddingProvider):
    """OpenAI text-embedding — proprietary, requires API key."""

    def __init__(self, api_key: str, model: str = "text-embedding-3-small"):
        from openai import AsyncOpenAI
        self.client = AsyncOpenAI(api_key=api_key)
        self.model = model

    async def embed(self, text: str) -> list[float]:
        resp = await self.client.embeddings.create(input=text, model=self.model)
        return resp.data[0].embedding

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        resp = await self.client.embeddings.create(input=texts, model=self.model)
        return [d.embedding for d in resp.data]


class OllamaEmbeddingProvider(EmbeddingProvider):
    """Ollama-hosted models — open models, local runtime."""

    def __init__(self, model: str = "nomic-embed-text", base_url: str = "http://localhost:11434"):
        self.model = model
        self.base_url = base_url

    async def embed(self, text: str) -> list[float]:
        import httpx
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self.base_url}/api/embeddings",
                json={"model": self.model, "prompt": text},
            )
            resp.raise_for_status()
            return resp.json()["embedding"]


def get_embedding_provider() -> EmbeddingProvider:
    """Factory: returns the configured embedding provider."""
    provider = settings.embedding_provider

    if provider == "local":
        return LocalEmbeddingProvider(model_name=settings.embedding_model)
    elif provider == "openai":
        if not settings.openai_api_key:
            raise ValueError("OPENAI_API_KEY is required for OpenAI embeddings")
        return OpenAIEmbeddingProvider(
            api_key=settings.openai_api_key,
            model=settings.embedding_model,
        )
    elif provider == "ollama":
        return OllamaEmbeddingProvider(model=settings.embedding_model)
    else:
        raise ValueError(f"Unknown embedding provider: {provider}")


_embedding_provider: EmbeddingProvider | None = None


async def get_provider() -> EmbeddingProvider:
    """Lazy singleton: returns the cached embedding provider."""
    global _embedding_provider
    if _embedding_provider is None:
        _embedding_provider = get_embedding_provider()
    return _embedding_provider

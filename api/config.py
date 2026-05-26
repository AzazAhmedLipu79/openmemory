"""Application configuration loaded from environment variables."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://openmemory:openmemory@db:5432/openmemory"
    db_pool_min_size: int = 5
    db_pool_max_size: int = 20
    db_pool_max_queries: int = 50000
    db_pool_max_idle: int = 300
    db_statement_timeout_ms: int = 5000

    redis_url: str = "redis://redis:6379/0"

    embedding_provider: str = "local"
    embedding_model: str = "all-MiniLM-L6-v2"
    embedding_dim: int = 384
    openai_api_key: str = ""

    api_host: str = "0.0.0.0"
    api_port: int = 8000
    debug: bool = True

    default_top_k: int = 12
    default_min_score: float = 0.35
    default_traverse_depth: int = 2
    recency_half_life_hours: float = 720.0

    rate_limit_retrieval_burst: int = 100
    rate_limit_retrieval_sustained: int = 50
    rate_limit_write_burst: int = 20
    rate_limit_write_sustained: int = 10

    access_flush_interval_sec: int = 60
    session_cleanup_hours: int = 24
    confidence_decay_rate: float = 0.95
    confidence_decay_days: int = 30
    confidence_stale_threshold: float = 0.2

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()

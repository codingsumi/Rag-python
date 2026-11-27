"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.constants import (
    EMBEDDING_DIMENSIONS,
    EMBEDDING_DISTANCE_METRIC,
    EMBEDDING_MODEL,
    EMBEDDING_PROVIDER,
    LLM_MAX_RETRIES,
    LLM_MODEL,
    LLM_TEMPERATURE,
    LLM_TIMEOUT,
    RAG_MAX_CONTEXT_TOKENS,
    RAG_MAX_QUESTION_LENGTH,
)


class Settings(BaseSettings):
    """Central settings for the FastAPI app.

    Values are read from environment variables / `.env`.
    Field names map to env vars automatically (e.g. `app_name` -> `APP_NAME`).
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "SumitRag"
    app_env: str = "development"
    debug: bool = True
    log_level: str = "INFO"
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Database (async SQLAlchemy URL — Step 2.2 will use this)
    # Default port 5433 = Docker Compose host mapping (system Postgres keeps 5432).
    postgres_user: str = "sumitrag"
    postgres_password: str = "sumitrag"
    postgres_host: str = "localhost"
    postgres_port: int = 5433
    postgres_db: str = "sumitrag"
    # Optional override. If empty, built from the fields above.
    database_url: str = ""

    # Embeddings (must stay aligned with VECTOR(n) / EMBEDDING_DIMENSIONS).
    embedding_provider: str = EMBEDDING_PROVIDER
    embedding_model: str = EMBEDDING_MODEL
    embedding_dimensions: int = EMBEDDING_DIMENSIONS
    embedding_distance_metric: str = EMBEDDING_DISTANCE_METRIC
    embedding_batch_size: int = 100
    embedding_timeout: float = 30.0
    embedding_max_retries: int = 3
    # Loaded from env — never hardcode secrets.
    openai_api_key: str = ""

    # Auth / JWT — set SECRET_KEY in .env (never commit real production secrets).
    secret_key: str = "change-me-use-a-long-random-secret"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    # Refresh tokens (opaque; stored as SHA-256 hashes only).
    refresh_token_expire_days: int = 7
    refresh_cookie_name: str = "refresh_token"
    refresh_cookie_path: str = "/api/v1/auth"
    # Local HTTP: false. Production HTTPS: true (required if SameSite=none).
    refresh_cookie_secure: bool = False
    refresh_cookie_samesite: str = "lax"  # lax | strict | none
    # Validate Origin on cookie-based refresh/logout (CSRF defense).
    csrf_protect_cookie_auth: bool = True

    # Document storage (local filesystem initially; S3 later via abstraction).
    storage_backend: str = "local"
    local_storage_dir: str = "storage/uploads"
    max_upload_bytes: int = 10 * 1024 * 1024  # 10 MiB

    # Text chunking (character-based; used before embeddings).
    chunk_size: int = 1000
    chunk_overlap: int = 150
    chunk_min_size: int = 50

    # Vector retrieval (cosine distance via pgvector <=> ).
    retrieval_default_top_k: int = 5
    retrieval_max_top_k: int = 50
    # Minimum cosine similarity (1 - distance). None = no threshold filter.
    retrieval_similarity_threshold: float | None = None
    retrieval_max_query_length: int = 2000

    # Chat LLM for RAG answer generation (not the embedding model).
    llm_model: str = LLM_MODEL
    llm_temperature: float = LLM_TEMPERATURE
    llm_timeout: float = LLM_TIMEOUT
    llm_max_retries: int = LLM_MAX_RETRIES
    # Context packing budget (tiktoken o200k_base tokens).
    rag_max_context_tokens: int = RAG_MAX_CONTEXT_TOKENS
    rag_max_question_length: int = RAG_MAX_QUESTION_LENGTH

    # Celery / Redis (background document ingestion).
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"
    ingestion_max_retries: int = 3
    # When true, tasks run inline (tests / local without a worker).
    celery_task_always_eager: bool = False

    @property
    def sqlalchemy_database_url(self) -> str:
        """Async SQLAlchemy URL for PostgreSQL + asyncpg."""
        if self.database_url:
            return self.database_url
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [
            origin.strip() for origin in self.cors_origins.split(",") if origin.strip()
        ]


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance (loaded once per process)."""
    return Settings()

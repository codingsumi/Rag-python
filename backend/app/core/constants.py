"""Shared application constants."""

# Versioned public API prefix. Future breaking changes can live under /api/v2.
API_V1_PREFIX = "/api/v1"

# Embedding schema (must match VECTOR column + future OpenAI calls).
# Change carefully — requires a DB migration if dimensions change.
EMBEDDING_PROVIDER = "openai"
EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSIONS = 1536
EMBEDDING_DISTANCE_METRIC = "cosine"

# Chat / RAG generation (separate from embedding model).
LLM_MODEL = "gpt-4o-mini"
LLM_TEMPERATURE = 0.0
LLM_TIMEOUT = 60.0
LLM_MAX_RETRIES = 3
RAG_MAX_CONTEXT_TOKENS = 6000
RAG_MAX_QUESTION_LENGTH = 2000

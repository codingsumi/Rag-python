"""Shared application constants."""

# Versioned public API prefix. Future breaking changes can live under /api/v2.
API_V1_PREFIX = "/api/v1"

# Embedding schema (must match VECTOR column + future OpenAI calls).
# Change carefully — requires a DB migration if dimensions change.
EMBEDDING_PROVIDER = "openai"
EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSIONS = 1536
EMBEDDING_DISTANCE_METRIC = "cosine"

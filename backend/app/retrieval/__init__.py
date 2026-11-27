"""Vector similarity search over Knowledge Base chunks."""

from app.retrieval.models import RetrievalHit, RetrievalResult
from app.retrieval.service import (
    cosine_distance_to_similarity,
    search_knowledge_base,
    validate_search_params,
)

__all__ = [
    "RetrievalHit",
    "RetrievalResult",
    "cosine_distance_to_similarity",
    "search_knowledge_base",
    "validate_search_params",
]

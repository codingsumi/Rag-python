"""Embedding generation (OpenAI provider; swappable via protocol)."""

from app.embeddings.models import EmbeddedChunk
from app.embeddings.service import create_embedding_provider, embed_text_chunks

__all__ = [
    "EmbeddedChunk",
    "create_embedding_provider",
    "embed_text_chunks",
]

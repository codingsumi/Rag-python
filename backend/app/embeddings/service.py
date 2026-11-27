"""Batch embedding of TextChunk collections."""

from __future__ import annotations

from collections.abc import Sequence

from app.core.config import Settings, get_settings
from app.document_processing.models import TextChunk
from app.embeddings.base import EmbeddingProvider
from app.embeddings.exceptions import EmptyChunkTextError
from app.embeddings.models import EmbeddedChunk
from app.embeddings.openai import OpenAIEmbeddingProvider


def create_embedding_provider(settings: Settings | None = None) -> EmbeddingProvider:
    """Build the configured embedding provider (OpenAI initially)."""
    resolved = settings or get_settings()
    if resolved.embedding_provider != "openai":
        raise RuntimeError(
            f"Unsupported embedding provider: {resolved.embedding_provider}"
        )
    return OpenAIEmbeddingProvider(resolved)


async def embed_text_chunks(
    chunks: Sequence[TextChunk],
    *,
    provider: EmbeddingProvider,
    settings: Settings | None = None,
) -> list[EmbeddedChunk]:
    """Embed chunks in ordered batches. Empty input returns [] without API calls."""
    if not chunks:
        return []

    for chunk in chunks:
        if not chunk.text or not chunk.text.strip():
            raise EmptyChunkTextError("Chunk text must not be empty")

    resolved = settings or get_settings()
    batch_size = resolved.embedding_batch_size
    if batch_size < 1:
        raise ValueError("embedding_batch_size must be >= 1")

    embedded: list[EmbeddedChunk] = []
    for start in range(0, len(chunks), batch_size):
        batch = list(chunks[start : start + batch_size])
        vectors = await provider.embed_texts([chunk.text for chunk in batch])
        if len(vectors) != len(batch):
            # Provider should already validate; belt-and-suspenders.
            raise RuntimeError("Embedding batch size mismatch")
        for chunk, vector in zip(batch, vectors, strict=True):
            embedded.append(EmbeddedChunk(chunk=chunk, embedding=vector))
    return embedded

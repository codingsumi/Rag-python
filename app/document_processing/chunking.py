"""High-level chunking entrypoint for ingestion workers."""

from __future__ import annotations

from app.core.config import Settings, get_settings
from app.document_processing.chunkers.character import CharacterChunker, ChunkingConfig
from app.document_processing.models import ExtractionResult, TextChunk


def chunk_extraction(
    extraction: ExtractionResult,
    settings: Settings | None = None,
    *,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
    min_chunk_size: int | None = None,
) -> tuple[TextChunk, ...]:
    """Chunk an ExtractionResult using Settings defaults (overridable).

    Independent of FastAPI routes and embedding providers. Suitable for
    future background ingestion workers.
    """
    resolved = settings or get_settings()
    config = ChunkingConfig(
        chunk_size=chunk_size if chunk_size is not None else resolved.chunk_size,
        chunk_overlap=(
            chunk_overlap if chunk_overlap is not None else resolved.chunk_overlap
        ),
        min_chunk_size=(
            min_chunk_size if min_chunk_size is not None else resolved.chunk_min_size
        ),
    )
    return CharacterChunker(config).chunk(extraction)

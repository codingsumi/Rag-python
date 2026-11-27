"""Reusable extract→chunk→embed→persist pipeline (no HTTP / workers)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.document_processing.chunking import chunk_extraction
from app.document_processing.models import ExtractionResult
from app.embeddings.base import EmbeddingProvider
from app.embeddings.service import embed_text_chunks
from app.services.chunk_persistence import PersistenceStats, replace_document_chunks


@dataclass(frozen=True, slots=True)
class IngestionResult:
    document_id: uuid.UUID
    chunk_count: int
    persistence: PersistenceStats


async def process_document_chunks(
    session: AsyncSession,
    *,
    document_id: uuid.UUID,
    extraction: ExtractionResult,
    provider: EmbeddingProvider,
    settings: Settings | None = None,
    knowledge_base_id: uuid.UUID | None = None,
    owner_id: uuid.UUID | None = None,
) -> IngestionResult:
    """Chunk extraction, embed all batches, then atomically replace DB chunks.

    Embedding failures leave existing persisted chunks untouched because
    ``replace_document_chunks`` is only called after successful embedding.
    """
    resolved = settings or get_settings()
    chunks = chunk_extraction(extraction, resolved)
    embedded = await embed_text_chunks(
        chunks,
        provider=provider,
        settings=resolved,
    )
    stats = await replace_document_chunks(
        session,
        document_id=document_id,
        embedded_chunks=embedded,
        knowledge_base_id=knowledge_base_id,
        owner_id=owner_id,
        settings=resolved,
    )
    return IngestionResult(
        document_id=document_id,
        chunk_count=len(embedded),
        persistence=stats,
    )

"""Persist embedded chunks into document_chunks with safe replacement."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.embeddings.models import EmbeddedChunk
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.knowledge_base import KnowledgeBase


class DocumentNotFoundError(Exception):
    """Document does not exist (or is not visible under ownership filters)."""


class DocumentAssociationError(Exception):
    """Document does not belong to the expected knowledge base / owner."""


@dataclass(frozen=True, slots=True)
class PersistenceStats:
    document_id: uuid.UUID
    chunks_written: int
    chunks_deleted: int


def _build_chunk_metadata(
    item: EmbeddedChunk,
    *,
    settings: Settings,
) -> dict[str, Any]:
    chunk = item.chunk
    metadata: dict[str, Any] = {
        **chunk.metadata,
        "source_filename": chunk.source_filename,
        "source_format": chunk.source_format,
        "start_char": chunk.start_char,
        "end_char": chunk.end_char,
        "page_numbers": list(chunk.page_numbers),
        "section_indexes": list(chunk.section_indexes),
        "embedding_model": settings.embedding_model,
        "embedding_dimensions": settings.embedding_dimensions,
        "embedding_provider": settings.embedding_provider,
    }
    return metadata


async def _load_document_for_write(
    session: AsyncSession,
    *,
    document_id: uuid.UUID,
    knowledge_base_id: uuid.UUID | None,
    owner_id: uuid.UUID | None,
) -> Document:
    stmt = select(Document).where(Document.id == document_id)
    if knowledge_base_id is not None:
        stmt = stmt.where(Document.knowledge_base_id == knowledge_base_id)
    if owner_id is not None:
        stmt = stmt.join(
            KnowledgeBase, KnowledgeBase.id == Document.knowledge_base_id
        ).where(KnowledgeBase.user_id == owner_id)

    result = await session.execute(stmt)
    document = result.scalar_one_or_none()
    if document is None:
        # Distinguish missing vs wrong association when we can.
        exists = await session.scalar(
            select(Document.id).where(Document.id == document_id)
        )
        if exists is None:
            raise DocumentNotFoundError("Document not found")
        raise DocumentAssociationError(
            "Document does not belong to the specified knowledge base or owner"
        )
    return document


async def replace_document_chunks(
    session: AsyncSession,
    *,
    document_id: uuid.UUID,
    embedded_chunks: list[EmbeddedChunk],
    knowledge_base_id: uuid.UUID | None = None,
    owner_id: uuid.UUID | None = None,
    settings: Settings | None = None,
) -> PersistenceStats:
    """Replace all chunks for a document atomically after embeddings succeed.

    Existing rows are deleted only inside the same transaction that inserts the
    new set. Callers must finish embedding generation before invoking this.
    """
    resolved = settings or get_settings()
    document = await _load_document_for_write(
        session,
        document_id=document_id,
        knowledge_base_id=knowledge_base_id,
        owner_id=owner_id,
    )

    # Validate indexes are unique and sequential-friendly.
    indexes = [item.chunk_index for item in embedded_chunks]
    if len(indexes) != len(set(indexes)):
        raise ValueError("Duplicate chunk_index values are not allowed")
    for item in embedded_chunks:
        if len(item.embedding) != resolved.embedding_dimensions:
            raise ValueError("Embedding dimension does not match configuration")

    delete_result = await session.execute(
        delete(DocumentChunk).where(DocumentChunk.document_id == document.id)
    )
    deleted = int(delete_result.rowcount or 0)

    for item in embedded_chunks:
        session.add(
            DocumentChunk(
                document_id=document.id,
                content=item.chunk.text,
                chunk_index=item.chunk_index,
                page_number=item.chunk.page_number,
                chunk_metadata=_build_chunk_metadata(item, settings=resolved),
                embedding=item.embedding,
            )
        )

    await session.commit()
    return PersistenceStats(
        document_id=document.id,
        chunks_written=len(embedded_chunks),
        chunks_deleted=deleted,
    )

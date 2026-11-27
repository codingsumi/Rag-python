"""Claim documents and run extract→chunk→embed→persist for workers."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.document_processing.exceptions import (
    ExtractionError,
    MissingStoredFileError,
    OversizedDocumentError,
)
from app.document_processing.service import extract_stored_document
from app.embeddings.exceptions import (
    EmbeddingAuthenticationError,
    EmbeddingError,
    EmbeddingRateLimitError,
    EmbeddingTimeoutError,
    EmbeddingTransientError,
)
from app.embeddings.service import create_embedding_provider
from app.models.document import Document
from app.models.enums import DocumentStatus
from app.services.chunk_persistence import (
    DocumentAssociationError,
    DocumentNotFoundError,
)
from app.services.document_ingestion import process_document_chunks
from app.storage import get_storage

logger = logging.getLogger("app.ingestion")


class IngestionSkipped(Exception):
    """Document was not claimed (already processing/completed or missing)."""


class IngestionPermanentError(Exception):
    """Non-retryable ingestion failure (status should become failed)."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class IngestionRetryableError(Exception):
    """Transient failure — Celery may retry without marking failed yet."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


def _safe_error_message(exc: BaseException) -> str:
    """Map internal exceptions to API-safe messages (no paths/secrets)."""
    if isinstance(exc, MissingStoredFileError):
        return "Stored document file not found"
    if isinstance(exc, OversizedDocumentError):
        return "Document exceeds maximum extraction size"
    if isinstance(exc, ExtractionError):
        return "Document text extraction failed"
    if isinstance(exc, EmbeddingAuthenticationError):
        return "Embedding provider authentication failed"
    if isinstance(
        exc, (EmbeddingRateLimitError, EmbeddingTimeoutError, EmbeddingTransientError)
    ):
        return "Embedding provider temporarily unavailable"
    if isinstance(exc, EmbeddingError):
        return "Embedding generation failed"
    if isinstance(exc, DocumentNotFoundError):
        return "Document not found"
    if isinstance(exc, DocumentAssociationError):
        return "Document association error"
    return "Document ingestion failed"


async def claim_document_for_processing(
    session: AsyncSession,
    *,
    document_id: uuid.UUID,
) -> Document | None:
    """Atomically claim a pending/failed document for processing.

    Returns ``None`` if the document is missing, already processing, or
    already completed (safe no-op for duplicate task delivery).
    """
    now = datetime.now(UTC)
    result = await session.execute(
        update(Document)
        .where(
            Document.id == document_id,
            Document.status.in_(
                [DocumentStatus.PENDING, DocumentStatus.FAILED],
            ),
        )
        .values(
            status=DocumentStatus.PROCESSING,
            processing_started_at=now,
            processing_completed_at=None,
            error_message=None,
            processing_attempts=Document.processing_attempts + 1,
            updated_at=now,
        )
        .returning(Document.id)
    )
    claimed_id = result.scalar_one_or_none()
    await session.commit()
    if claimed_id is None:
        return None

    loaded = await session.execute(select(Document).where(Document.id == document_id))
    return loaded.scalar_one_or_none()


async def mark_document_completed(
    session: AsyncSession,
    *,
    document_id: uuid.UUID,
) -> None:
    now = datetime.now(UTC)
    await session.execute(
        update(Document)
        .where(Document.id == document_id)
        .values(
            status=DocumentStatus.COMPLETED,
            processing_completed_at=now,
            error_message=None,
            updated_at=now,
        )
    )
    await session.commit()


async def mark_document_failed(
    session: AsyncSession,
    *,
    document_id: uuid.UUID,
    error_message: str,
) -> None:
    now = datetime.now(UTC)
    await session.execute(
        update(Document)
        .where(Document.id == document_id)
        .values(
            status=DocumentStatus.FAILED,
            processing_completed_at=now,
            error_message=error_message[:2000],
            updated_at=now,
        )
    )
    await session.commit()


async def run_document_ingestion(
    session: AsyncSession,
    *,
    document_id: uuid.UUID,
    settings: Settings | None = None,
) -> None:
    """Full ingestion for one document ID (worker entrypoint body)."""
    resolved = settings or get_settings()
    document = await claim_document_for_processing(session, document_id=document_id)
    if document is None:
        existing = await session.scalar(
            select(Document.id).where(Document.id == document_id)
        )
        if existing is None:
            logger.info("ingestion_skip missing document_id=%s", document_id)
            raise IngestionSkipped("Document not found")
        logger.info(
            "ingestion_skip already_claimed_or_done document_id=%s",
            document_id,
        )
        raise IngestionSkipped("Document not eligible for processing")

    storage = get_storage()
    provider = create_embedding_provider(resolved)

    try:
        try:
            extraction = extract_stored_document(
                storage=storage,
                storage_key=document.storage_path,
                source_filename=document.filename,
                max_bytes=resolved.max_upload_bytes,
            )
            await process_document_chunks(
                session,
                document_id=document.id,
                extraction=extraction,
                provider=provider,
                settings=resolved,
                knowledge_base_id=document.knowledge_base_id,
            )
            await mark_document_completed(session, document_id=document.id)
            logger.info(
                "ingestion_completed document_id=%s attempts=%s",
                document.id,
                document.processing_attempts,
            )
        except (
            EmbeddingRateLimitError,
            EmbeddingTimeoutError,
            EmbeddingTransientError,
        ) as exc:
            # Leave status as processing; Celery will retry. Reset to pending
            # so another claim can succeed after retry backoff.
            await session.execute(
                update(Document)
                .where(Document.id == document.id)
                .values(
                    status=DocumentStatus.PENDING,
                    error_message=None,
                    updated_at=datetime.now(UTC),
                )
            )
            await session.commit()
            raise IngestionRetryableError(_safe_error_message(exc)) from exc
        except (
            MissingStoredFileError,
            OversizedDocumentError,
            ExtractionError,
            EmbeddingAuthenticationError,
            EmbeddingError,
            DocumentNotFoundError,
            DocumentAssociationError,
        ) as exc:
            message = _safe_error_message(exc)
            await mark_document_failed(
                session,
                document_id=document.id,
                error_message=message,
            )
            raise IngestionPermanentError(message) from exc
        except Exception as exc:
            message = _safe_error_message(exc)
            await mark_document_failed(
                session,
                document_id=document.id,
                error_message=message,
            )
            logger.exception("ingestion_unexpected document_id=%s", document.id)
            raise IngestionPermanentError(message) from exc
    finally:
        close = getattr(provider, "aclose", None)
        if close is not None:
            await close()

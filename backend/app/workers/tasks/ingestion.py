"""Celery task: ingest one uploaded document by ID."""

from __future__ import annotations

import asyncio
import logging
import uuid

from app.core.config import get_settings
from app.db.session import create_db_engine, create_session_factory
from app.services.ingestion_runner import (
    IngestionPermanentError,
    IngestionRetryableError,
    IngestionSkipped,
    run_document_ingestion,
)
from app.workers.celery_app import celery_app

logger = logging.getLogger("app.workers.ingestion")


async def _run_ingestion(document_id: uuid.UUID) -> str:
    settings = get_settings()
    engine = create_db_engine(settings)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as session:
            await run_document_ingestion(
                session,
                document_id=document_id,
                settings=settings,
            )
        return "completed"
    finally:
        await engine.dispose()


@celery_app.task(
    bind=True,
    name="app.workers.tasks.ingestion.ingest_document",
    max_retries=None,  # controlled via Settings.ingestion_max_retries
    acks_late=True,
)
def ingest_document(self, document_id: str) -> str:
    """Process extract→chunk→embed→persist for ``document_id``.

    Passes only the document UUID — never file bytes. Safe to retry: claim
    is atomic and chunk replacement embeds before deleting prior rows.
    """
    settings = get_settings()
    max_retries = settings.ingestion_max_retries
    try:
        doc_uuid = uuid.UUID(str(document_id))
    except ValueError:
        logger.warning("ingestion_invalid_document_id value=%s", document_id)
        return "invalid_id"

    try:
        return asyncio.run(_run_ingestion(doc_uuid))
    except IngestionSkipped:
        return "skipped"
    except IngestionRetryableError as exc:
        retries = int(getattr(self.request, "retries", 0) or 0)
        if retries >= max_retries:
            logger.warning(
                "ingestion_retries_exhausted document_id=%s",
                document_id,
            )
            # Mark failed after exhausting retries.
            asyncio.run(_mark_failed_after_retries(doc_uuid, exc.message))
            return "failed"
        countdown = min(2**retries, 60)
        raise self.retry(exc=exc, countdown=countdown, max_retries=max_retries) from exc
    except IngestionPermanentError:
        return "failed"
    except Exception as exc:
        retries = int(getattr(self.request, "retries", 0) or 0)
        if retries >= max_retries:
            asyncio.run(
                _mark_failed_after_retries(doc_uuid, "Document ingestion failed")
            )
            return "failed"
        countdown = min(2**retries, 60)
        raise self.retry(exc=exc, countdown=countdown, max_retries=max_retries) from exc


async def _mark_failed_after_retries(document_id: uuid.UUID, message: str) -> None:
    from app.services.ingestion_runner import mark_document_failed

    settings = get_settings()
    engine = create_db_engine(settings)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as session:
            await mark_document_failed(
                session,
                document_id=document_id,
                error_message=message,
            )
    finally:
        await engine.dispose()

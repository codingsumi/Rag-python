"""Enqueue document ingestion without blocking HTTP handlers."""

from __future__ import annotations

import logging
import uuid

logger = logging.getLogger("app.ingestion")


def enqueue_document_ingestion(document_id: uuid.UUID) -> str | None:
    """Queue Celery ingestion for ``document_id``.

    Returns the Celery task id on success, or ``None`` if the broker is
    unavailable. Upload itself still succeeds — the document remains
    ``pending`` for a later retry/worker recovery.
    """
    try:
        # Import lazily so API startup does not require Redis.
        from app.workers.tasks.ingestion import ingest_document

        async_result = ingest_document.delay(str(document_id))
        task_id = getattr(async_result, "id", None)
        logger.info(
            "ingestion_enqueued document_id=%s task_id=%s",
            document_id,
            task_id,
        )
        return str(task_id) if task_id else None
    except Exception:
        logger.exception(
            "ingestion_enqueue_failed document_id=%s",
            document_id,
        )
        return None

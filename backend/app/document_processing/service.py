"""High-level extraction against the storage abstraction."""

from __future__ import annotations

from app.document_processing.exceptions import (
    MissingStoredFileError,
    OversizedDocumentError,
)
from app.document_processing.models import ExtractionResult
from app.document_processing.registry import get_extractor, resolve_format
from app.storage.base import StorageBackend
from app.storage.exceptions import StorageError, StorageQuotaExceededError


def extract_stored_document(
    *,
    storage: StorageBackend,
    storage_key: str,
    source_filename: str,
    file_format: str | None = None,
    max_bytes: int,
) -> ExtractionResult:
    """Read a stored object once and extract text via the format registry.

    Never accepts arbitrary filesystem paths from callers — only storage keys.
    """
    if not storage.exists(storage_key):
        raise MissingStoredFileError("Stored document file not found")

    try:
        data = storage.read_bytes(storage_key, max_bytes=max_bytes)
    except StorageQuotaExceededError as exc:
        raise OversizedDocumentError(
            "Document exceeds maximum extraction size"
        ) from exc
    except StorageError as exc:
        raise MissingStoredFileError("Stored document file not found") from exc

    resolved = resolve_format(filename=source_filename, file_format=file_format)
    extractor = get_extractor(resolved)
    return extractor.extract(data, source_filename=source_filename)

"""Common extractor protocol."""

from __future__ import annotations

from typing import Protocol

from app.document_processing.models import ExtractionResult


class TextExtractor(Protocol):
    """Extract plain text from raw file bytes for one format."""

    format_name: str

    def extract(self, data: bytes, *, source_filename: str) -> ExtractionResult:
        """Return structured text. Raise ExtractionError subclasses on failure."""

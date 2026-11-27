"""Chunker protocol."""

from __future__ import annotations

from typing import Protocol

from app.document_processing.models import ExtractionResult, TextChunk


class Chunker(Protocol):
    """Split an ExtractionResult into ordered TextChunk values."""

    def chunk(self, extraction: ExtractionResult) -> tuple[TextChunk, ...]:
        """Return zero or more chunks. Never returns empty-text chunks."""

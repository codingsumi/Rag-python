"""Structured extraction and chunking result models."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class ExtractedSegment:
    """A page/section of extracted text for citation-friendly chunking later."""

    text: str
    page_number: int | None = None
    section_index: int | None = None
    kind: str = "block"  # page | paragraph | table | block


@dataclass(frozen=True, slots=True)
class ExtractionResult:
    """Full extraction output — not intended for direct API response bodies."""

    text: str
    segments: tuple[ExtractedSegment, ...]
    source_filename: str
    file_format: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class TextChunk:
    """One embedding-ready chunk with citation metadata.

    `start_char` / `end_char` are offsets into the normalized
    ``ExtractionResult.text`` (end exclusive).
    """

    chunk_index: int
    text: str
    start_char: int
    end_char: int
    source_filename: str
    source_format: str
    page_number: int | None = None
    page_numbers: tuple[int, ...] = ()
    section_indexes: tuple[int, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

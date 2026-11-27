"""Structured vector search results (citation-friendly; no storage paths)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class RetrievalHit:
    """One chunk match from a Knowledge Base vector search."""

    chunk_id: uuid.UUID
    document_id: uuid.UUID
    chunk_index: int
    text: str
    cosine_distance: float
    similarity_score: float
    source_filename: str | None = None
    source_format: str | None = None
    page_number: int | None = None
    page_numbers: tuple[int, ...] = ()
    section_indexes: tuple[int, ...] = ()
    start_char: int | None = None
    end_char: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class RetrievalResult:
    """Ordered search results for a single query."""

    knowledge_base_id: uuid.UUID
    query: str
    hits: tuple[RetrievalHit, ...]
    top_k: int
    similarity_threshold: float | None

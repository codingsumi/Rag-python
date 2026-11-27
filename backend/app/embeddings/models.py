"""Structured embedding results paired with source chunks."""

from __future__ import annotations

from dataclasses import dataclass

from app.document_processing.models import TextChunk


@dataclass(frozen=True, slots=True)
class EmbeddedChunk:
    """A TextChunk with its embedding vector (same order as input chunks)."""

    chunk: TextChunk
    embedding: list[float]

    @property
    def chunk_index(self) -> int:
        return self.chunk.chunk_index

"""Structured RAG answer and citation models."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field


class LLMGroundedAnswer(BaseModel):
    """Structured chat completion payload (validated via OpenAI parse)."""

    answer: str = Field(min_length=1)
    citation_chunk_ids: list[str] = Field(default_factory=list)


class LLMCitationIds(BaseModel):
    """Structured citation-only payload used after streaming the answer."""

    citation_chunk_ids: list[str] = Field(default_factory=list)


@dataclass(frozen=True, slots=True)
class Citation:
    """Source citation derived from an actual retrieved chunk."""

    document_id: uuid.UUID
    chunk_id: uuid.UUID
    chunk_index: int
    source_filename: str | None = None
    source_format: str | None = None
    page_number: int | None = None
    page_numbers: tuple[int, ...] = ()
    section_indexes: tuple[int, ...] = ()
    start_char: int | None = None
    end_char: int | None = None


@dataclass(frozen=True, slots=True)
class TokenUsage:
    """Optional token usage reported by the chat provider."""

    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


@dataclass(frozen=True, slots=True)
class ContextChunk:
    """One chunk selected for the LLM context window."""

    chunk_id: uuid.UUID
    document_id: uuid.UUID
    chunk_index: int
    text: str
    similarity_score: float
    source_filename: str | None = None
    source_format: str | None = None
    page_number: int | None = None
    page_numbers: tuple[int, ...] = ()
    section_indexes: tuple[int, ...] = ()
    start_char: int | None = None
    end_char: int | None = None
    token_count: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class BuiltContext:
    """Token-budgeted context ready for prompting + citation mapping."""

    chunks: tuple[ContextChunk, ...]
    formatted_text: str
    token_count: int
    truncated: bool
    omitted_chunk_count: int


@dataclass(frozen=True, slots=True)
class RagAnswerResult:
    """Grounded answer plus citations from retrieved chunks only."""

    answer: str
    citations: tuple[Citation, ...]
    retrieved_chunks_count: int
    context_chunks_count: int
    model: str | None
    usage: TokenUsage | None = None
    finish_reason: str | None = None
    no_context: bool = False
    prompt_version: str | None = None


@dataclass(frozen=True, slots=True)
class RagStreamEvent:
    """Incremental event from ``stream_answer`` (chat maps these to SSE)."""

    type: str  # token | result
    text: str | None = None
    result: RagAnswerResult | None = None

"""Build a token-budgeted, citation-mapped context from retrieval hits.

Token counting uses ``tiktoken`` with the ``o200k_base`` encoding (covers
current OpenAI chat models such as gpt-4o / gpt-4o-mini). Chunks are selected
in retrieval rank order (highest similarity first). Identical ``chunk_id``
values are de-duplicated. Source text is never rewritten.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from functools import lru_cache

import tiktoken

from app.rag.exceptions import ContextBuildError
from app.rag.models import BuiltContext, ContextChunk
from app.retrieval.models import RetrievalHit

logger = logging.getLogger("app.rag")

# Encoding shared by gpt-4o / gpt-4o-mini families.
_TIKTOKEN_ENCODING = "o200k_base"
_SEPARATOR = "\n\n---\n\n"


@lru_cache(maxsize=1)
def _encoding() -> tiktoken.Encoding:
    return tiktoken.get_encoding(_TIKTOKEN_ENCODING)


def count_tokens(text: str) -> int:
    """Return token count for ``text`` using the configured encoding."""
    if not text:
        return 0
    return len(_encoding().encode(text))


def _format_chunk_block(chunk: ContextChunk) -> str:
    """Render one chunk with identity metadata; preserve original text."""
    parts = [
        f"chunk_id={chunk.chunk_id}",
        f"document_id={chunk.document_id}",
        f"chunk_index={chunk.chunk_index}",
    ]
    if chunk.source_filename:
        parts.append(f"source_filename={chunk.source_filename}")
    if chunk.source_format:
        parts.append(f"source_format={chunk.source_format}")
    if chunk.page_number is not None:
        parts.append(f"page_number={chunk.page_number}")
    if chunk.page_numbers:
        parts.append(f"page_numbers={list(chunk.page_numbers)}")
    if chunk.section_indexes:
        parts.append(f"section_indexes={list(chunk.section_indexes)}")
    if chunk.start_char is not None:
        parts.append(f"start_char={chunk.start_char}")
    if chunk.end_char is not None:
        parts.append(f"end_char={chunk.end_char}")
    header = "[" + " | ".join(parts) + "]"
    return f"{header}\n{chunk.text}"


def _hit_to_context_chunk(hit: RetrievalHit, *, block_tokens: int) -> ContextChunk:
    return ContextChunk(
        chunk_id=hit.chunk_id,
        document_id=hit.document_id,
        chunk_index=hit.chunk_index,
        text=hit.text,
        similarity_score=hit.similarity_score,
        source_filename=hit.source_filename,
        source_format=hit.source_format,
        page_number=hit.page_number,
        page_numbers=hit.page_numbers,
        section_indexes=hit.section_indexes,
        start_char=hit.start_char,
        end_char=hit.end_char,
        token_count=block_tokens,
        metadata=dict(hit.metadata),
    )


def build_context(
    hits: Sequence[RetrievalHit],
    *,
    max_context_tokens: int,
) -> BuiltContext:
    """Select highest-ranked unique chunks that fit the token budget.

    Raises ``ContextBuildError`` when ``max_context_tokens`` is invalid.
    Returns an empty ``BuiltContext`` when there are no usable hits or when
    even the first chunk exceeds the budget (nothing is silently oversized).
    """
    if max_context_tokens < 1:
        raise ContextBuildError("max_context_tokens must be >= 1")

    # Preserve rank order; drop duplicate chunk_ids and empty text.
    unique_hits: list[RetrievalHit] = []
    seen: set = set()
    duplicate_or_empty = 0
    for hit in hits:
        if hit.chunk_id in seen:
            duplicate_or_empty += 1
            continue
        seen.add(hit.chunk_id)
        if not (hit.text or "").strip():
            duplicate_or_empty += 1
            continue
        unique_hits.append(hit)

    selected: list[ContextChunk] = []
    blocks: list[str] = []
    used_tokens = 0
    separator_tokens = count_tokens(_SEPARATOR)
    truncated = False

    for hit in unique_hits:
        # Temporary chunk for formatting (token_count filled after sizing).
        draft = _hit_to_context_chunk(hit, block_tokens=0)
        block = _format_chunk_block(draft)
        block_tokens = count_tokens(block)
        extra = separator_tokens if blocks else 0
        needed = block_tokens + extra

        if used_tokens + needed > max_context_tokens:
            truncated = True
            break

        selected.append(_hit_to_context_chunk(hit, block_tokens=block_tokens))
        blocks.append(block)
        used_tokens += needed

    omitted = duplicate_or_empty + (len(unique_hits) - len(selected))
    formatted = _SEPARATOR.join(blocks)
    total = count_tokens(formatted) if formatted else 0
    if total > max_context_tokens:
        raise ContextBuildError("Built context exceeds configured token budget")

    logger.info(
        "context_built chunks=%s tokens=%s truncated=%s omitted=%s budget=%s",
        len(selected),
        total,
        truncated,
        omitted,
        max_context_tokens,
    )

    return BuiltContext(
        chunks=tuple(selected),
        formatted_text=formatted,
        token_count=total,
        truncated=truncated,
        omitted_chunk_count=omitted,
    )

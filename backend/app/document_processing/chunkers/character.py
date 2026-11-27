"""Deterministic character-based chunking with soft boundary preference."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.document_processing.exceptions import ChunkConfigError
from app.document_processing.models import (
    ExtractedSegment,
    ExtractionResult,
    TextChunk,
)

_SENTENCE_END = re.compile(r'[.!?…]["\')\]]?\s+')


@dataclass(frozen=True, slots=True)
class ChunkingConfig:
    """Validated chunking parameters (from Settings or explicit overrides)."""

    chunk_size: int = 1000
    chunk_overlap: int = 150
    min_chunk_size: int = 50

    def __post_init__(self) -> None:
        if self.chunk_size < 1:
            raise ChunkConfigError("chunk_size must be >= 1")
        if self.chunk_overlap < 0:
            raise ChunkConfigError("chunk_overlap must be >= 0")
        if self.chunk_overlap >= self.chunk_size:
            raise ChunkConfigError("chunk_overlap must be smaller than chunk_size")
        if self.min_chunk_size < 1:
            raise ChunkConfigError("min_chunk_size must be >= 1")
        if self.min_chunk_size > self.chunk_size:
            raise ChunkConfigError("min_chunk_size must be <= chunk_size")


@dataclass(frozen=True, slots=True)
class _SegmentSpan:
    start: int
    end: int
    segment: ExtractedSegment


class CharacterChunker:
    """Split ExtractionResult.text into overlapping character windows.

    Boundary preference (searching backward from the ideal end):
    1. Paragraph (``\\n\\n``)
    2. Sentence (``.!?…`` + whitespace)
    3. Word (whitespace)
    4. Hard character cut

    Offsets are into the normalized ``ExtractionResult.text`` (end exclusive).
    """

    def __init__(self, config: ChunkingConfig) -> None:
        self.config = config

    def chunk(self, extraction: ExtractionResult) -> tuple[TextChunk, ...]:
        text = extraction.text
        if not text or not text.strip():
            return ()

        spans = _map_segment_spans(text, extraction.segments)
        size = self.config.chunk_size
        overlap = self.config.chunk_overlap
        min_size = self.config.min_chunk_size
        length = len(text)

        raw: list[tuple[int, int]] = []
        start = 0
        guard = 0
        max_iterations = length + 2

        while start < length:
            guard += 1
            if guard > max_iterations:
                raise RuntimeError("Chunking failed to advance (infinite loop guard)")

            if not text[start:].strip():
                break

            ideal_end = min(start + size, length)
            end = (
                length
                if ideal_end >= length
                else _choose_end(
                    text=text, start=start, ideal_end=ideal_end, min_size=min_size
                )
            )
            if end <= start:
                end = min(start + size, length)
            if end <= start:
                break

            raw.append((start, end))
            if end >= length:
                break

            next_start = end - overlap
            if next_start <= start:
                next_start = end
            start = next_start

        chunks: list[TextChunk] = []
        for index, (start, end) in enumerate(raw):
            piece = text[start:end]
            if not piece.strip():
                continue
            # Drop tiny non-final leftovers that are only overlap noise.
            if (
                len(piece.strip()) < min_size
                and chunks
                and end < length
                and index == len(raw) - 1
            ):
                continue

            overlapping = [
                span for span in spans if span.start < end and span.end > start
            ]
            page_numbers = tuple(
                sorted(
                    {
                        span.segment.page_number
                        for span in overlapping
                        if span.segment.page_number is not None
                    }
                )
            )
            section_indexes = tuple(
                sorted(
                    {
                        span.segment.section_index
                        for span in overlapping
                        if span.segment.section_index is not None
                    }
                )
            )
            kinds = sorted({span.segment.kind for span in overlapping})
            page_number = page_numbers[0] if len(page_numbers) == 1 else None

            metadata: dict[str, Any] = {
                "chunker": "character",
                "chunk_size": size,
                "chunk_overlap": overlap,
                "char_count": len(piece),
                "segment_kinds": kinds,
                "multi_page": len(page_numbers) > 1,
            }
            if overlapping:
                metadata["segment_count"] = len(overlapping)

            chunks.append(
                TextChunk(
                    chunk_index=len(chunks),
                    text=piece,
                    start_char=start,
                    end_char=end,
                    source_filename=extraction.source_filename,
                    source_format=extraction.file_format,
                    page_number=page_number,
                    page_numbers=page_numbers,
                    section_indexes=section_indexes,
                    metadata=metadata,
                )
            )

        # Re-index sequentially after any drops.
        return tuple(
            TextChunk(
                chunk_index=i,
                text=chunk.text,
                start_char=chunk.start_char,
                end_char=chunk.end_char,
                source_filename=chunk.source_filename,
                source_format=chunk.source_format,
                page_number=chunk.page_number,
                page_numbers=chunk.page_numbers,
                section_indexes=chunk.section_indexes,
                metadata=chunk.metadata,
            )
            for i, chunk in enumerate(chunks)
        )


def _choose_end(*, text: str, start: int, ideal_end: int, min_size: int) -> int:
    """Pick the softest boundary at or before ideal_end without going under min_size."""
    # Prefer boundaries in the latter portion of the window.
    floor = start + min_size
    if floor >= ideal_end:
        return ideal_end

    window = text[start:ideal_end]

    para = window.rfind("\n\n")
    if para != -1:
        absolute = start + para
        if absolute >= floor:
            # End before the paragraph separator so the next chunk can start cleanly.
            return absolute

    sentence_end = _last_sentence_end(window)
    if sentence_end is not None:
        absolute = start + sentence_end
        if absolute >= floor:
            return absolute

    # Word boundary: last whitespace (keep whitespace with previous chunk end).
    for index in range(len(window) - 1, min_size - 1, -1):
        if window[index].isspace():
            absolute = start + index + 1
            if absolute > start:
                return min(absolute, ideal_end)

    return ideal_end


def _last_sentence_end(window: str) -> int | None:
    """Return end offset (exclusive) of the last sentence break in window."""
    last: int | None = None
    for match in _SENTENCE_END.finditer(window):
        last = match.end()
    return last


def _map_segment_spans(
    text: str,
    segments: tuple[ExtractedSegment, ...],
) -> list[_SegmentSpan]:
    """Locate each segment inside the normalized source text."""
    if not segments:
        return []

    joined = "\n\n".join(segment.text for segment in segments)
    if joined == text:
        spans: list[_SegmentSpan] = []
        cursor = 0
        for index, segment in enumerate(segments):
            start = cursor
            end = start + len(segment.text)
            spans.append(_SegmentSpan(start=start, end=end, segment=segment))
            cursor = end
            if index < len(segments) - 1:
                cursor += 2  # "\n\n"
        return spans

    # Fallback: sequential substring search (e.g. Markdown full text vs blocks).
    spans = []
    cursor = 0
    for segment in segments:
        needle = segment.text
        if not needle:
            continue
        found = text.find(needle, cursor)
        if found == -1:
            found = text.find(needle)
        if found == -1:
            continue
        start = found
        end = found + len(needle)
        spans.append(_SegmentSpan(start=start, end=end, segment=segment))
        cursor = end
    return spans

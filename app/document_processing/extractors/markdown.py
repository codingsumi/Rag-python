"""Markdown extraction — preserve source Markdown structure (no HTML render)."""

from __future__ import annotations

from app.document_processing.exceptions import (
    EmptyDocumentError,
    InvalidEncodingError,
)
from app.document_processing.models import ExtractedSegment, ExtractionResult


class MarkdownExtractor:
    """Decode Markdown as UTF-8 and keep headings/lists/content intact."""

    format_name = "md"

    def extract(self, data: bytes, *, source_filename: str) -> ExtractionResult:
        if not data:
            raise EmptyDocumentError("Markdown file is empty")
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise InvalidEncodingError("Markdown file is not valid UTF-8") from exc

        normalized = text.replace("\r\n", "\n").replace("\r", "\n")
        if not normalized.strip():
            raise EmptyDocumentError("Markdown file contains no extractable text")

        # Split into coarse blocks on blank lines for future chunking/citations.
        blocks = [block.strip() for block in normalized.split("\n\n") if block.strip()]
        segments = tuple(
            ExtractedSegment(
                text=block,
                page_number=None,
                section_index=index,
                kind="block",
            )
            for index, block in enumerate(blocks)
        )

        return ExtractionResult(
            text=normalized,
            segments=segments,
            source_filename=source_filename,
            file_format=self.format_name,
            metadata={
                "extractor": "utf-8-markdown",
                "had_bom": data.startswith(b"\xef\xbb\xbf"),
                "character_count": len(normalized),
                "block_count": len(segments),
                "preserves_markdown": True,
            },
        )

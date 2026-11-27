"""Plain-text extraction (UTF-8, BOM-aware)."""

from __future__ import annotations

from app.document_processing.exceptions import (
    EmptyDocumentError,
    InvalidEncodingError,
)
from app.document_processing.models import ExtractedSegment, ExtractionResult


class TxtExtractor:
    """Decode UTF-8 text files; strip BOM via utf-8-sig."""

    format_name = "txt"

    def extract(self, data: bytes, *, source_filename: str) -> ExtractionResult:
        if not data:
            raise EmptyDocumentError("Text file is empty")
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise InvalidEncodingError("Text file is not valid UTF-8") from exc

        normalized = text.replace("\r\n", "\n").replace("\r", "\n")
        if not normalized.strip():
            raise EmptyDocumentError("Text file contains no extractable text")

        segment = ExtractedSegment(
            text=normalized,
            page_number=None,
            section_index=0,
            kind="block",
        )
        return ExtractionResult(
            text=normalized,
            segments=(segment,),
            source_filename=source_filename,
            file_format=self.format_name,
            metadata={
                "extractor": "utf-8",
                "had_bom": data.startswith(b"\xef\xbb\xbf"),
                "character_count": len(normalized),
                "line_count": normalized.count("\n")
                + (0 if normalized.endswith("\n") else 1),
            },
        )

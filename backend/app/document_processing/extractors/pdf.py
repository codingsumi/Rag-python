"""PDF text extraction via PyMuPDF (no OCR)."""

from __future__ import annotations

import pymupdf

from app.document_processing.exceptions import (
    CorruptedDocumentError,
    EmptyDocumentError,
    ImageOnlyDocumentError,
)
from app.document_processing.models import ExtractedSegment, ExtractionResult


class PdfExtractor:
    """Extract text page-by-page, preserving page numbers and boundaries."""

    format_name = "pdf"

    def extract(self, data: bytes, *, source_filename: str) -> ExtractionResult:
        try:
            document = pymupdf.open(stream=data, filetype="pdf")
        except Exception as exc:
            raise CorruptedDocumentError("Corrupted or unreadable PDF") from exc

        try:
            if document.page_count == 0:
                raise EmptyDocumentError("PDF has no pages")

            segments: list[ExtractedSegment] = []
            page_texts: list[str] = []
            pages_with_images = 0
            pages_with_text = 0

            for index in range(document.page_count):
                page = document.load_page(index)
                raw = page.get_text("text") or ""
                text = raw.strip()
                page_number = index + 1
                if text:
                    pages_with_text += 1
                    page_texts.append(text)
                    segments.append(
                        ExtractedSegment(
                            text=text,
                            page_number=page_number,
                            section_index=index,
                            kind="page",
                        )
                    )
                else:
                    page_texts.append("")
                    if page.get_images():
                        pages_with_images += 1

            combined = "\n\n".join(part for part in page_texts if part).strip()
            metadata = {
                "extractor": "pymupdf",
                "page_count": document.page_count,
                "pages_with_text": pages_with_text,
                "pages_with_images_only": pages_with_images,
                "character_count": len(combined),
                "ocr_used": False,
            }

            if not combined:
                if pages_with_images > 0:
                    raise ImageOnlyDocumentError(
                        "PDF appears to be image-only or scanned; OCR is not enabled"
                    )
                raise EmptyDocumentError("PDF contains no extractable text")

            return ExtractionResult(
                text=combined,
                segments=tuple(segments),
                source_filename=source_filename,
                file_format=self.format_name,
                metadata=metadata,
            )
        finally:
            document.close()

"""DOCX text extraction via python-docx."""

from __future__ import annotations

import io
import zipfile

from docx import Document as DocxDocument

from app.document_processing.exceptions import (
    CorruptedDocumentError,
    EmptyDocumentError,
)
from app.document_processing.models import ExtractedSegment, ExtractionResult


class DocxExtractor:
    """Extract paragraphs and tables in document order."""

    format_name = "docx"

    def extract(self, data: bytes, *, source_filename: str) -> ExtractionResult:
        if not data:
            raise EmptyDocumentError("DOCX is empty")
        try:
            document = DocxDocument(io.BytesIO(data))
        except (zipfile.BadZipFile, ValueError, KeyError, OSError) as exc:
            raise CorruptedDocumentError("Corrupted or unreadable DOCX") from exc
        except Exception as exc:
            raise CorruptedDocumentError("Corrupted or unreadable DOCX") from exc

        segments: list[ExtractedSegment] = []
        section_index = 0
        paragraph_count = 0
        table_count = 0

        # Walk body elements in order (paragraphs and tables interleaved).
        body = document.element.body
        for child in body.iterchildren():
            tag = child.tag.rsplit("}", 1)[-1]
            if tag == "p":
                # Map element back to paragraph text via python-docx API.
                text = _paragraph_text_from_element(document, child)
                if text.strip():
                    segments.append(
                        ExtractedSegment(
                            text=text.strip(),
                            page_number=None,
                            section_index=section_index,
                            kind="paragraph",
                        )
                    )
                    paragraph_count += 1
                    section_index += 1
            elif tag == "tbl":
                table_text = _table_text_from_element(document, child)
                if table_text.strip():
                    segments.append(
                        ExtractedSegment(
                            text=table_text.strip(),
                            page_number=None,
                            section_index=section_index,
                            kind="table",
                        )
                    )
                    table_count += 1
                    section_index += 1

        combined = "\n\n".join(segment.text for segment in segments).strip()
        if not combined:
            raise EmptyDocumentError("DOCX contains no extractable text")

        return ExtractionResult(
            text=combined,
            segments=tuple(segments),
            source_filename=source_filename,
            file_format=self.format_name,
            metadata={
                "extractor": "python-docx",
                "paragraph_count": paragraph_count,
                "table_count": table_count,
                "character_count": len(combined),
            },
        )


def _paragraph_text_from_element(document: DocxDocument, element: object) -> str:
    for paragraph in document.paragraphs:
        if paragraph._element is element:
            return paragraph.text or ""
    # Fallback: join w:t nodes directly.
    texts: list[str] = []
    for node in element.iter():  # type: ignore[attr-defined]
        if node.tag.rsplit("}", 1)[-1] == "t" and node.text:
            texts.append(node.text)
    return "".join(texts)


def _table_text_from_element(document: DocxDocument, element: object) -> str:
    for table in document.tables:
        if table._element is element:
            rows: list[str] = []
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells]
                rows.append("\t".join(cells))
            return "\n".join(rows)
    return ""

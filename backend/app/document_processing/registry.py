"""Map file formats to extractor implementations."""

from __future__ import annotations

from pathlib import PurePosixPath

from app.document_processing.exceptions import UnsupportedFormatError
from app.document_processing.extractors.base import TextExtractor
from app.document_processing.extractors.docx import DocxExtractor
from app.document_processing.extractors.markdown import MarkdownExtractor
from app.document_processing.extractors.pdf import PdfExtractor
from app.document_processing.extractors.txt import TxtExtractor

_EXTRACTORS: dict[str, TextExtractor] = {
    "pdf": PdfExtractor(),
    "docx": DocxExtractor(),
    "txt": TxtExtractor(),
    "md": MarkdownExtractor(),
}

_EXTENSION_TO_FORMAT = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".txt": "txt",
    ".md": "md",
    ".markdown": "md",
}


def resolve_format(*, filename: str, file_format: str | None = None) -> str:
    """Resolve canonical format name from explicit format or filename extension."""
    if file_format:
        normalized = file_format.lower().lstrip(".")
        if normalized in _EXTRACTORS:
            return normalized
        raise UnsupportedFormatError(f"Unsupported format: {file_format}")

    extension = PurePosixPath(filename).suffix.lower()
    resolved = _EXTENSION_TO_FORMAT.get(extension)
    if resolved is None:
        raise UnsupportedFormatError(f"Unsupported format for file: {filename}")
    return resolved


def get_extractor(file_format: str) -> TextExtractor:
    """Return the extractor for a canonical format name."""
    extractor = _EXTRACTORS.get(file_format.lower())
    if extractor is None:
        raise UnsupportedFormatError(f"Unsupported format: {file_format}")
    return extractor

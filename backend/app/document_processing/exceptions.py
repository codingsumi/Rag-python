"""Extraction-layer errors (service/API map these later)."""


class ExtractionError(Exception):
    """Base extraction failure."""

    def __init__(self, message: str = "Extraction failed") -> None:
        self.message = message
        super().__init__(message)


class UnsupportedFormatError(ExtractionError):
    """File format is not supported for text extraction."""


class MissingStoredFileError(ExtractionError):
    """Storage key does not resolve to an object."""


class CorruptedDocumentError(ExtractionError):
    """File is unreadable or structurally invalid."""


class EmptyDocumentError(ExtractionError):
    """Document contains no extractable text."""


class ImageOnlyDocumentError(ExtractionError):
    """PDF (or similar) appears image/scanned-only; OCR not available."""


class InvalidEncodingError(ExtractionError):
    """Text document is not valid UTF-8."""


class OversizedDocumentError(ExtractionError):
    """Stored object exceeds the configured size limit."""


class ChunkConfigError(ValueError):
    """Invalid chunk size / overlap / min-size configuration."""

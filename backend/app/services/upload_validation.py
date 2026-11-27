"""Centralized upload validation (extension, MIME, signatures)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePosixPath

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}

ALLOWED_MIME_BY_EXTENSION: dict[str, set[str]] = {
    ".pdf": {"application/pdf"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",  # some browsers send zip for docx
    },
    ".txt": {"text/plain"},
    ".md": {"text/markdown", "text/plain", "text/x-markdown"},
}


class UploadValidationError(Exception):
    """Base validation error with HTTP-oriented attributes."""

    status_code: int = 422
    detail: str = "Invalid upload"

    def __init__(self, detail: str | None = None) -> None:
        self.detail = detail or self.detail
        super().__init__(self.detail)


class UnsupportedMediaTypeError(UploadValidationError):
    status_code = 415
    detail = "Unsupported media type"


class EmptyUploadError(UploadValidationError):
    status_code = 422
    detail = "Empty file"


@dataclass(frozen=True, slots=True)
class ValidatedUpload:
    extension: str
    content_type: str
    safe_filename: str


def sanitize_filename(filename: str | None) -> str:
    """Keep only the basename and strip unsafe characters."""
    raw = (filename or "upload").replace("\x00", "")
    name = PurePosixPath(raw.replace("\\", "/")).name.strip()
    name = re.sub(r"[^\w.\- ()\[\]]+", "_", name, flags=re.UNICODE).strip(" ._")
    if not name:
        name = "upload"
    return name[:200]


def _extension_of(filename: str) -> str:
    return PurePosixPath(filename).suffix.lower()


def validate_upload_metadata(
    *,
    filename: str | None,
    content_type: str | None,
) -> ValidatedUpload:
    """Validate declared filename/MIME before streaming body to disk."""
    safe_name = sanitize_filename(filename)
    extension = _extension_of(safe_name)
    if extension not in ALLOWED_EXTENSIONS:
        raise UnsupportedMediaTypeError("Unsupported file extension")

    declared = (content_type or "").split(";")[0].strip().lower()
    allowed_mimes = ALLOWED_MIME_BY_EXTENSION[extension]
    if (
        declared
        and declared not in allowed_mimes
        and declared != "application/octet-stream"
    ):
        raise UnsupportedMediaTypeError("MIME type does not match file extension")

    normalized_mime = (
        declared if declared in allowed_mimes else next(iter(allowed_mimes))
    )
    return ValidatedUpload(
        extension=extension,
        content_type=normalized_mime,
        safe_filename=safe_name,
    )


def validate_file_signature(*, extension: str, header: bytes) -> None:
    """Reject files whose magic bytes do not match the claimed extension."""
    if not header:
        raise EmptyUploadError

    if extension == ".pdf":
        if not header.startswith(b"%PDF"):
            raise UnsupportedMediaTypeError("Invalid PDF file signature")
        return

    if extension == ".docx":
        # DOCX is a ZIP package.
        if not header.startswith(b"PK\x03\x04"):
            raise UnsupportedMediaTypeError("Invalid DOCX file signature")
        return

    if extension in {".txt", ".md"}:
        # Reject obvious binary payloads for text formats.
        sample = header[:1024]
        if b"\x00" in sample:
            raise UnsupportedMediaTypeError("Invalid text file signature")
        try:
            sample.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise UnsupportedMediaTypeError("Invalid text encoding") from exc
        return

    raise UnsupportedMediaTypeError("Unsupported file extension")

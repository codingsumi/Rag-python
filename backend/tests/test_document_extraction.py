"""Unit tests for document text extraction (no API / chunking / embeddings)."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pymupdf
import pytest
from docx import Document as DocxDocument

from app.document_processing.exceptions import (
    CorruptedDocumentError,
    EmptyDocumentError,
    ImageOnlyDocumentError,
    InvalidEncodingError,
    MissingStoredFileError,
    UnsupportedFormatError,
)
from app.document_processing.extractors.docx import DocxExtractor
from app.document_processing.extractors.markdown import MarkdownExtractor
from app.document_processing.extractors.pdf import PdfExtractor
from app.document_processing.extractors.txt import TxtExtractor
from app.document_processing.service import extract_stored_document
from app.storage.local import LocalStorage


@pytest.fixture
def storage(tmp_path: Path) -> LocalStorage:
    return LocalStorage(tmp_path / "uploads")


def _put(storage: LocalStorage, key: str, data: bytes) -> str:
    storage.save_stream(key, io.BytesIO(data), max_bytes=5 * 1024 * 1024)
    return key


def _make_pdf(*pages: str) -> bytes:
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def _make_image_only_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 16, 16), 0)
    pix.set_rect(pix.irect, (200, 100, 50))
    page.insert_image(pymupdf.Rect(72, 72, 200, 200), pixmap=pix)
    data = doc.tobytes()
    doc.close()
    return data


def _make_docx(
    *, paragraphs: list[str] | None = None, table: list[list[str]] | None = None
) -> bytes:
    document = DocxDocument()
    for paragraph in paragraphs or []:
        document.add_paragraph(paragraph)
    if table:
        rows = len(table)
        cols = len(table[0]) if table else 0
        tbl = document.add_table(rows=rows, cols=cols)
        for r_index, row in enumerate(table):
            for c_index, value in enumerate(row):
                tbl.rows[r_index].cells[c_index].text = value
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


# --- Format extractors ---


def test_pdf_normal_and_multipage_extraction() -> None:
    data = _make_pdf("Page one content", "Page two content")
    result = PdfExtractor().extract(data, source_filename="multi.pdf")
    assert "Page one content" in result.text
    assert "Page two content" in result.text
    assert result.file_format == "pdf"
    assert result.source_filename == "multi.pdf"
    assert result.metadata["page_count"] == 2
    assert [seg.page_number for seg in result.segments] == [1, 2]
    assert result.segments[0].kind == "page"
    assert result.metadata["ocr_used"] is False


def test_docx_paragraphs_and_tables() -> None:
    data = _make_docx(
        paragraphs=["Intro paragraph", "Second paragraph"],
        table=[["Name", "Value"], ["alpha", "1"]],
    )
    result = DocxExtractor().extract(data, source_filename="notes.docx")
    assert "Intro paragraph" in result.text
    assert "Second paragraph" in result.text
    assert "Name" in result.text and "alpha" in result.text
    assert result.metadata["paragraph_count"] >= 2
    assert result.metadata["table_count"] == 1
    kinds = [seg.kind for seg in result.segments]
    assert "paragraph" in kinds
    assert "table" in kinds


def test_markdown_structure_preserved() -> None:
    md = "# Title\n\n- item one\n- item two\n\n## Section\n\nBody text.\n"
    result = MarkdownExtractor().extract(md.encode("utf-8"), source_filename="guide.md")
    assert result.text.startswith("# Title")
    assert "- item one" in result.text
    assert "## Section" in result.text
    assert result.metadata["preserves_markdown"] is True
    assert result.metadata["block_count"] >= 2


def test_txt_utf8_and_bom() -> None:
    plain = TxtExtractor().extract(b"hello world\n", source_filename="a.txt")
    assert plain.text.startswith("hello world")
    assert plain.metadata["had_bom"] is False

    bom = TxtExtractor().extract(b"\xef\xbb\xbfhello", source_filename="b.txt")
    assert bom.text == "hello"
    assert bom.metadata["had_bom"] is True


def test_empty_documents_raise() -> None:
    with pytest.raises(EmptyDocumentError):
        TxtExtractor().extract(b"   \n  ", source_filename="empty.txt")
    with pytest.raises(EmptyDocumentError):
        MarkdownExtractor().extract(b"\n\n", source_filename="empty.md")
    blank_pdf = _make_pdf("")
    with pytest.raises(EmptyDocumentError):
        PdfExtractor().extract(blank_pdf, source_filename="blank.pdf")
    with pytest.raises(EmptyDocumentError):
        DocxExtractor().extract(_make_docx(paragraphs=[]), source_filename="empty.docx")


def test_corrupted_pdf() -> None:
    with pytest.raises(CorruptedDocumentError):
        PdfExtractor().extract(b"%PDF-1.4\nnot-a-real-pdf", source_filename="bad.pdf")


def test_invalid_txt_encoding() -> None:
    with pytest.raises(InvalidEncodingError):
        TxtExtractor().extract(b"hello \xff\xfe world", source_filename="bad.txt")


def test_image_only_pdf_without_ocr() -> None:
    data = _make_image_only_pdf()
    with pytest.raises(ImageOnlyDocumentError):
        PdfExtractor().extract(data, source_filename="scan.pdf")


def test_unsupported_format(storage: LocalStorage) -> None:
    key = _put(storage, "kb/file.bin", b"binary")
    with pytest.raises(UnsupportedFormatError):
        extract_stored_document(
            storage=storage,
            storage_key=key,
            source_filename="file.bin",
            max_bytes=1024 * 1024,
        )


def test_missing_stored_file(storage: LocalStorage) -> None:
    with pytest.raises(MissingStoredFileError):
        extract_stored_document(
            storage=storage,
            storage_key="missing/key.txt",
            source_filename="missing.txt",
            max_bytes=1024 * 1024,
        )


def test_service_extracts_via_storage_key(storage: LocalStorage) -> None:
    pdf = _make_pdf("Stored PDF text")
    key = _put(storage, "kb/doc.pdf", pdf)
    result = extract_stored_document(
        storage=storage,
        storage_key=key,
        source_filename="report.pdf",
        max_bytes=1024 * 1024,
    )
    assert "Stored PDF text" in result.text
    assert result.metadata["character_count"] > 0


def test_extraction_metadata_for_all_formats(storage: LocalStorage) -> None:
    cases = [
        ("a.pdf", _make_pdf("pdf meta"), "pdf"),
        ("a.docx", _make_docx(paragraphs=["docx meta"]), "docx"),
        ("a.txt", b"txt meta\n", "txt"),
        ("a.md", b"# md meta\n", "md"),
    ]
    for filename, payload, fmt in cases:
        key = _put(storage, f"kb/{filename}", payload)
        result = extract_stored_document(
            storage=storage,
            storage_key=key,
            source_filename=filename,
            max_bytes=1024 * 1024,
        )
        assert result.file_format == fmt
        assert result.source_filename == filename
        assert "character_count" in result.metadata
        assert "extractor" in result.metadata


def test_corrupted_docx_zip() -> None:
    # Valid ZIP magic but not a DOCX package.
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("readme.txt", "not a docx")
    with pytest.raises(CorruptedDocumentError):
        DocxExtractor().extract(buffer.getvalue(), source_filename="fake.docx")

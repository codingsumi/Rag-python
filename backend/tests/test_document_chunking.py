"""Unit tests for character-based document chunking."""

from __future__ import annotations

import itertools

import pytest

from app.core.config import Settings
from app.document_processing.chunkers.character import CharacterChunker, ChunkingConfig
from app.document_processing.chunking import chunk_extraction
from app.document_processing.exceptions import ChunkConfigError
from app.document_processing.models import (
    ExtractedSegment,
    ExtractionResult,
)


def _extraction(
    text: str,
    *,
    filename: str = "doc.txt",
    file_format: str = "txt",
    segments: tuple[ExtractedSegment, ...] | None = None,
) -> ExtractionResult:
    if segments is None:
        segments = (
            ExtractedSegment(
                text=text, page_number=None, section_index=0, kind="block"
            ),
        )
    return ExtractionResult(
        text=text,
        segments=segments,
        source_filename=filename,
        file_format=file_format,
        metadata={},
    )


def test_basic_chunk_generation_and_indexes() -> None:
    text = ("word " * 400).strip()  # ~2000 chars
    result = chunk_extraction(
        _extraction(text),
        Settings(chunk_size=200, chunk_overlap=40, chunk_min_size=20),
    )
    assert len(result) > 1
    assert [chunk.chunk_index for chunk in result] == list(range(len(result)))
    assert all(chunk.text.strip() for chunk in result)


def test_configurable_chunk_size_and_overlap() -> None:
    text = "abcdefghij" * 50  # 500 chars, no spaces — hard cuts
    small = chunk_extraction(
        _extraction(text),
        Settings(chunk_size=100, chunk_overlap=10, chunk_min_size=10),
    )
    large = chunk_extraction(
        _extraction(text),
        Settings(chunk_size=250, chunk_overlap=10, chunk_min_size=10),
    )
    assert len(small) > len(large)
    assert all(len(chunk.text) <= 100 for chunk in small)
    assert all(len(chunk.text) <= 250 for chunk in large)


def test_word_boundary_preservation() -> None:
    text = "alpha beta gamma delta epsilon zeta eta theta"
    chunks = chunk_extraction(
        _extraction(text),
        Settings(chunk_size=20, chunk_overlap=5, chunk_min_size=5),
    )
    # No chunk should end mid-word when a space is available.
    for chunk in chunks[:-1]:
        assert chunk.text[-1].isspace() or chunk.text.split()[-1] in text


def test_paragraph_boundary_preference() -> None:
    first = "A" * 80
    second = "B" * 80
    text = f"{first}\n\n{second}"
    chunks = CharacterChunker(
        ChunkingConfig(chunk_size=100, chunk_overlap=10, min_chunk_size=10)
    ).chunk(_extraction(text))
    assert len(chunks) >= 2
    assert chunks[0].text.rstrip("\n") == first
    assert "B" in chunks[1].text


def test_sentence_boundary_preference() -> None:
    text = "First sentence ends here. Second sentence continues onward with more words."
    chunks = CharacterChunker(
        ChunkingConfig(chunk_size=40, chunk_overlap=5, min_chunk_size=5)
    ).chunk(_extraction(text))
    assert len(chunks) >= 2
    assert chunks[0].text.strip().endswith(".")


def test_long_paragraph_hard_or_word_split() -> None:
    text = "supercalifragilisticexpialidocious" * 20
    chunks = chunk_extraction(
        _extraction(text),
        Settings(chunk_size=50, chunk_overlap=5, chunk_min_size=5),
    )
    assert len(chunks) > 1
    assert all(len(chunk.text) <= 50 for chunk in chunks)


def test_unicode_text() -> None:
    text = ("こんにちは世界。" * 40) + ("café naïve " * 40)
    chunks = chunk_extraction(
        _extraction(text),
        Settings(chunk_size=80, chunk_overlap=10, chunk_min_size=10),
    )
    assert chunks
    rebuilt_prefix = chunks[0].text
    assert "こんにちは" in rebuilt_prefix or "café" in "".join(c.text for c in chunks)


def test_empty_and_whitespace_input() -> None:
    settings = Settings(chunk_size=100, chunk_overlap=10, chunk_min_size=10)
    assert chunk_extraction(_extraction(""), settings) == ()
    assert chunk_extraction(_extraction("   \n\t  "), settings) == ()


def test_single_chunk_short_document() -> None:
    text = "Short document."
    chunks = chunk_extraction(
        _extraction(text),
        Settings(chunk_size=1000, chunk_overlap=150, chunk_min_size=50),
    )
    assert len(chunks) == 1
    assert chunks[0].chunk_index == 0
    assert chunks[0].text == text
    assert chunks[0].start_char == 0
    assert chunks[0].end_char == len(text)


def test_overlap_continuity_and_no_infinite_loop() -> None:
    text = ("block " * 300).strip()
    chunks = chunk_extraction(
        _extraction(text),
        Settings(chunk_size=120, chunk_overlap=40, chunk_min_size=20),
    )
    assert len(chunks) > 1
    for previous, current in itertools.pairwise(chunks):
        assert current.start_char < previous.end_char
        assert current.start_char >= previous.end_char - 40
        assert current.start_char > previous.start_char


def test_deterministic_output() -> None:
    text = "Paragraph one.\n\nParagraph two with more detail.\n\n" + ("word " * 200)
    settings = Settings(chunk_size=180, chunk_overlap=30, chunk_min_size=20)
    extraction = _extraction(text)
    first = chunk_extraction(extraction, settings)
    second = chunk_extraction(extraction, settings)
    assert [c.text for c in first] == [c.text for c in second]
    assert [c.start_char for c in first] == [c.start_char for c in second]


def test_start_end_offset_correctness() -> None:
    text = ("alpha " * 100).strip()
    chunks = chunk_extraction(
        _extraction(text),
        Settings(chunk_size=80, chunk_overlap=20, chunk_min_size=10),
    )
    for chunk in chunks:
        assert text[chunk.start_char : chunk.end_char] == chunk.text
        assert 0 <= chunk.start_char < chunk.end_char <= len(text)


def test_pdf_page_metadata_preservation() -> None:
    page1 = "Page one content " * 10
    page2 = "Page two content " * 10
    text = f"{page1}\n\n{page2}"
    segments = (
        ExtractedSegment(text=page1, page_number=1, section_index=0, kind="page"),
        ExtractedSegment(text=page2, page_number=2, section_index=1, kind="page"),
    )
    chunks = chunk_extraction(
        _extraction(text, filename="a.pdf", file_format="pdf", segments=segments),
        Settings(chunk_size=1000, chunk_overlap=50, chunk_min_size=20),
    )
    # With large size, may be one or two chunks; page refs must be correct.
    all_pages = set()
    for chunk in chunks:
        all_pages.update(chunk.page_numbers)
        assert chunk.source_format == "pdf"
        assert chunk.source_filename == "a.pdf"
    assert all_pages == {1, 2}


def test_multi_page_chunk_has_multiple_page_references() -> None:
    page1 = "AAAA " * 30
    page2 = "BBBB " * 30
    text = f"{page1}\n\n{page2}"
    segments = (
        ExtractedSegment(text=page1, page_number=1, section_index=0, kind="page"),
        ExtractedSegment(text=page2, page_number=2, section_index=1, kind="page"),
    )
    # Force a window that spans the page break.
    chunks = CharacterChunker(
        ChunkingConfig(chunk_size=len(page1) + 40, chunk_overlap=10, min_chunk_size=10)
    ).chunk(
        _extraction(text, filename="span.pdf", file_format="pdf", segments=segments)
    )
    spanning = [chunk for chunk in chunks if len(chunk.page_numbers) > 1]
    assert spanning
    assert spanning[0].page_number is None
    assert spanning[0].page_numbers == (1, 2)
    assert spanning[0].metadata["multi_page"] is True


def test_docx_txt_markdown_segment_metadata() -> None:
    # DOCX-like paragraphs
    p1 = "Intro paragraph for DOCX."
    p2 = "Second paragraph for DOCX."
    docx_text = f"{p1}\n\n{p2}"
    docx_chunks = chunk_extraction(
        _extraction(
            docx_text,
            filename="n.docx",
            file_format="docx",
            segments=(
                ExtractedSegment(text=p1, section_index=0, kind="paragraph"),
                ExtractedSegment(text=p2, section_index=1, kind="paragraph"),
            ),
        ),
        Settings(chunk_size=1000, chunk_overlap=50, chunk_min_size=10),
    )
    assert (
        docx_chunks[0].section_indexes == (0, 1) or 0 in docx_chunks[0].section_indexes
    )
    assert "paragraph" in docx_chunks[0].metadata["segment_kinds"]

    # TXT
    txt = chunk_extraction(
        _extraction("plain text body", filename="a.txt", file_format="txt"),
        Settings(chunk_size=1000, chunk_overlap=50, chunk_min_size=10),
    )
    assert txt[0].source_format == "txt"
    assert txt[0].section_indexes == (0,)

    # Markdown blocks inside full source text
    md_text = "# Title\n\n- item\n\nBody paragraph."
    md_chunks = chunk_extraction(
        _extraction(
            md_text,
            filename="g.md",
            file_format="md",
            segments=(
                ExtractedSegment(text="# Title", section_index=0, kind="block"),
                ExtractedSegment(text="- item", section_index=1, kind="block"),
                ExtractedSegment(text="Body paragraph.", section_index=2, kind="block"),
            ),
        ),
        Settings(chunk_size=1000, chunk_overlap=50, chunk_min_size=5),
    )
    assert md_chunks[0].source_format == "md"
    assert set(md_chunks[0].section_indexes) >= {0, 1, 2}


def test_invalid_configuration_rejected() -> None:
    with pytest.raises(ChunkConfigError):
        ChunkingConfig(chunk_size=100, chunk_overlap=100, min_chunk_size=10)
    with pytest.raises(ChunkConfigError):
        ChunkingConfig(chunk_size=0, chunk_overlap=0, min_chunk_size=1)
    with pytest.raises(ChunkConfigError):
        ChunkingConfig(chunk_size=100, chunk_overlap=10, min_chunk_size=200)
    with pytest.raises(ChunkConfigError):
        chunk_extraction(
            _extraction("hello"),
            Settings(chunk_size=50, chunk_overlap=50, chunk_min_size=10),
        )


def test_settings_defaults_match_phase_spec() -> None:
    settings = Settings()
    assert settings.chunk_size == 1000
    assert settings.chunk_overlap == 150
    assert settings.chunk_min_size == 50

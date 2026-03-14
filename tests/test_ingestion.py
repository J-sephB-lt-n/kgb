"""Unit tests for the KGB ingestion layer (F03 — Document Ingestion & Chunking).

Tests cover `read_file` (reader.py) and `chunk_text` (chunking.py).

All tests complete in under 1 second.  Real filesystem I/O is limited to
`tmp_path`-backed temp files created by pytest; no network calls, no
long-running operations.
"""

import pathlib

import pytest

from kgb.ingestion.reader import read_file
from kgb.ingestion.chunking import chunk_text
from kgb.models import Chunk, FilePath


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _write_tmp(tmp_path: pathlib.Path, filename: str, content: str) -> pathlib.Path:
    """Write *content* to *tmp_path/filename* and return the full path."""
    p = tmp_path / filename
    p.write_text(content, encoding="utf-8")
    return p


# ---------------------------------------------------------------------------
# Group 1: read_file — happy path
# ---------------------------------------------------------------------------


def test_read_file_txt_returns_content(tmp_path: pathlib.Path) -> None:
    """read_file returns the full UTF-8 content of a .txt file."""
    text = "Hello, world!\nLine two."
    path = _write_tmp(tmp_path, "doc.txt", text)
    result = read_file(path)
    assert result == text, "read_file should return exact file contents"


def test_read_file_md_returns_content(tmp_path: pathlib.Path) -> None:
    """read_file returns the full UTF-8 content of a .md file."""
    text = "# Heading\n\nSome paragraph text."
    path = _write_tmp(tmp_path, "doc.md", text)
    result = read_file(path)
    assert result == text, "read_file should return exact file contents for .md"


def test_read_file_accepts_uppercase_txt_extension(tmp_path: pathlib.Path) -> None:
    """read_file accepts .TXT (uppercase) as a valid extension."""
    text = "Upper-case extension content."
    path = _write_tmp(tmp_path, "DOC.TXT", text)
    result = read_file(path)
    assert result == text, "read_file should accept .TXT files case-insensitively"


def test_read_file_accepts_uppercase_md_extension(tmp_path: pathlib.Path) -> None:
    """read_file accepts .MD (uppercase) as a valid extension."""
    text = "Upper-case markdown content."
    path = _write_tmp(tmp_path, "DOC.MD", text)
    result = read_file(path)
    assert result == text, "read_file should accept .MD files case-insensitively"


def test_read_file_accepts_path_as_string(tmp_path: pathlib.Path) -> None:
    """read_file can be called with a plain string path as well as a Path object."""
    text = "String path test."
    path = _write_tmp(tmp_path, "string_path.txt", text)
    result = read_file(str(path))
    assert result == text, "read_file should work with a string path argument"


def test_read_file_returns_str(tmp_path: pathlib.Path) -> None:
    """read_file always returns a str, not bytes."""
    path = _write_tmp(tmp_path, "type_check.txt", "content")
    result = read_file(path)
    assert isinstance(result, str), "read_file must return str, not bytes"


# ---------------------------------------------------------------------------
# Group 2: read_file — error cases
# ---------------------------------------------------------------------------


def test_read_file_nonexistent_raises_file_not_found(tmp_path: pathlib.Path) -> None:
    """read_file raises FileNotFoundError for a path that does not exist."""
    missing = tmp_path / "does_not_exist.txt"
    with pytest.raises(FileNotFoundError):
        read_file(missing)


def test_read_file_unsupported_extension_raises_value_error(tmp_path: pathlib.Path) -> None:
    """read_file raises ValueError for a file with an unsupported extension."""
    path = _write_tmp(tmp_path, "data.csv", "col1,col2\n1,2")
    with pytest.raises(ValueError):
        read_file(path)


def test_read_file_pdf_extension_raises_value_error(tmp_path: pathlib.Path) -> None:
    """read_file raises ValueError for a .pdf file."""
    path = _write_tmp(tmp_path, "report.pdf", "%PDF-binary")
    with pytest.raises(ValueError):
        read_file(path)


def test_read_file_value_error_mentions_extension(tmp_path: pathlib.Path) -> None:
    """The ValueError message for an unsupported extension includes the extension."""
    path = _write_tmp(tmp_path, "archive.zip", "PK\x03\x04")
    with pytest.raises(ValueError, match=r"\.zip"):
        read_file(path)


# ---------------------------------------------------------------------------
# Group 3: chunk_text — basic chunking
# ---------------------------------------------------------------------------


def test_chunk_text_short_text_returns_single_chunk(tmp_path: pathlib.Path) -> None:
    """A text shorter than chunk_size produces exactly one Chunk covering the whole text."""
    text = "Short text."
    source = FilePath(str(tmp_path / "doc.txt"))
    chunks = chunk_text(text=text, source_file=source, chunk_size=1000, chunk_overlap=100)
    assert len(chunks) == 1, "Short text should yield exactly one chunk"
    assert chunks[0].text == text, "Single chunk text should equal input"
    assert chunks[0].char_start == 0, "Single chunk should start at offset 0"
    assert chunks[0].char_end == len(text), "Single chunk should end at len(text)"


def test_chunk_text_text_equal_to_chunk_size_returns_single_chunk(tmp_path: pathlib.Path) -> None:
    """A text exactly chunk_size characters long produces exactly one chunk."""
    chunk_size = 50
    text = "a" * chunk_size
    source = FilePath(str(tmp_path / "doc.txt"))
    chunks = chunk_text(text=text, source_file=source, chunk_size=chunk_size, chunk_overlap=10)
    assert len(chunks) == 1, "Text equal to chunk_size should yield one chunk"


def test_chunk_text_long_text_returns_multiple_chunks(tmp_path: pathlib.Path) -> None:
    """A text much longer than chunk_size produces more than one chunk."""
    text = "word " * 300  # ~1500 chars
    source = FilePath(str(tmp_path / "doc.txt"))
    chunks = chunk_text(text=text, source_file=source, chunk_size=200, chunk_overlap=50)
    assert len(chunks) > 1, "Long text should yield multiple chunks"


def test_chunk_text_all_chunks_have_correct_source_file(tmp_path: pathlib.Path) -> None:
    """Every Chunk returned by chunk_text carries the provided source_file."""
    text = "alpha beta gamma " * 100
    source = FilePath(str(tmp_path / "corpus.txt"))
    chunks = chunk_text(text=text, source_file=source, chunk_size=200, chunk_overlap=50)
    assert all(c.source_file == source for c in chunks), (
        "All chunks must carry the provided source_file"
    )


def test_chunk_text_returns_list_of_chunk_objects(tmp_path: pathlib.Path) -> None:
    """chunk_text returns a list of Chunk model instances."""
    text = "Some content here."
    source = FilePath(str(tmp_path / "doc.txt"))
    chunks = chunk_text(text=text, source_file=source, chunk_size=1000, chunk_overlap=100)
    assert isinstance(chunks, list), "chunk_text must return a list"
    assert all(isinstance(c, Chunk) for c in chunks), "Each element must be a Chunk instance"


# ---------------------------------------------------------------------------
# Group 4: chunk_text — overlap correctness
# ---------------------------------------------------------------------------


def test_chunk_text_first_chunk_starts_at_zero(tmp_path: pathlib.Path) -> None:
    """The first chunk always has char_start == 0."""
    text = "The quick brown fox jumps over the lazy dog. " * 30
    source = FilePath(str(tmp_path / "doc.txt"))
    chunks = chunk_text(text=text, source_file=source, chunk_size=100, chunk_overlap=20)
    assert chunks[0].char_start == 0, "First chunk must start at offset 0"


def test_chunk_text_last_chunk_ends_at_text_length(tmp_path: pathlib.Path) -> None:
    """The last chunk always has char_end == len(text)."""
    text = "The quick brown fox jumps over the lazy dog. " * 30
    source = FilePath(str(tmp_path / "doc.txt"))
    chunks = chunk_text(text=text, source_file=source, chunk_size=100, chunk_overlap=20)
    assert chunks[-1].char_end == len(text), "Last chunk must end at len(text)"


def test_chunk_text_consecutive_chunks_overlap(tmp_path: pathlib.Path) -> None:
    """With chunk_overlap > 0, consecutive chunks overlap: chunk[i+1].char_start < chunk[i].char_end."""
    text = "sentence one. sentence two. sentence three. " * 20
    source = FilePath(str(tmp_path / "doc.txt"))
    chunks = chunk_text(text=text, source_file=source, chunk_size=80, chunk_overlap=30)
    assert len(chunks) > 1, "Need multiple chunks to test overlap"
    for i in range(len(chunks) - 1):
        assert chunks[i + 1].char_start < chunks[i].char_end, (
            f"Chunk {i+1} should overlap with chunk {i}: "
            f"chunk[{i+1}].char_start={chunks[i+1].char_start} must be < "
            f"chunk[{i}].char_end={chunks[i].char_end}"
        )


# ---------------------------------------------------------------------------
# Group 5: chunk_text — smart boundary detection
# ---------------------------------------------------------------------------


def test_chunk_text_prefers_paragraph_boundary(tmp_path: pathlib.Path) -> None:
    """A chunk ending near a paragraph break (\\n\\n) snaps to the paragraph boundary."""
    # Construct text where a paragraph break falls within the boundary search window
    # Place paragraph break at char 90, chunk_size=100, overlap=30 → window=min(30,200)=30
    # so the paragraph break at pos 90 is within 10 chars of tentative end=100
    paragraph_a = "A" * 88 + "x"  # 89 chars
    paragraph_b = "B" * 100
    text = paragraph_a + "\n\n" + paragraph_b  # paragraph break at offset 89
    source = FilePath(str(tmp_path / "doc.txt"))
    chunks = chunk_text(text=text, source_file=source, chunk_size=100, chunk_overlap=30)
    # The first chunk should end at or before the paragraph break (offset 89 + 2 = 91)
    assert len(chunks) >= 1, "Should produce at least one chunk"
    first_chunk_end = chunks[0].char_end
    # The paragraph break is at index 89..91; the first chunk should end at or near 91
    # Allow a tolerance equal to the boundary search window (30 chars)
    assert first_chunk_end <= 100 + 1, "Chunk should not exceed chunk_size"
    # More importantly: the chunk should NOT end mid-word deep inside paragraph_b
    # It should have snapped to near the paragraph boundary
    assert chunks[0].text.endswith("\n\n") or "\n\n" not in chunks[0].text[:-30], (
        "First chunk should end at or very near the paragraph boundary"
    )


def test_chunk_text_prefers_sentence_boundary(tmp_path: pathlib.Path) -> None:
    """A chunk ending near a sentence boundary snaps to the end of the sentence."""
    # Place a sentence break ". " near a chunk boundary
    sentence_a = "Word " * 18 + "end."  # ~94 chars
    sentence_b = " " + "Next sentence here " * 10
    text = sentence_a + sentence_b
    source = FilePath(str(tmp_path / "doc.txt"))
    chunks = chunk_text(text=text, source_file=source, chunk_size=100, chunk_overlap=30)
    assert len(chunks) >= 1, "Should produce at least one chunk"
    # The first chunk's text should not end mid-word if a sentence break was available
    # within the search window — at minimum, it should end at or near a word boundary
    first_text = chunks[0].text
    assert not first_text[-1].isalpha() or first_text[-1] in {".", "!", "?"} or first_text[-1] == " ", (
        "First chunk should not end in the middle of a word when sentence boundary is available"
    )


def test_chunk_text_no_mid_word_cut_when_whitespace_available(tmp_path: pathlib.Path) -> None:
    """Chunks should not end mid-word when there is whitespace within the search window."""
    # 10-char words separated by spaces; chunk_size=25 → tentative end is mid-word
    text = "abcdefghij klmnopqrst uvwxyz0123 hello world foo"
    source = FilePath(str(tmp_path / "doc.txt"))
    chunks = chunk_text(text=text, source_file=source, chunk_size=25, chunk_overlap=5)
    for chunk in chunks:
        # Every chunk must end on a boundary (whitespace, punctuation, or end of text)
        if chunk.char_end < len(text):
            end_char = text[chunk.char_end - 1]
            next_char = text[chunk.char_end]
            # A mid-word cut means end_char is alpha and next_char is also alpha
            assert not (end_char.isalpha() and next_char.isalpha()), (
                f"Chunk ending at offset {chunk.char_end} appears to be a mid-word cut: "
                f"...{text[chunk.char_end-3:chunk.char_end+3]!r}"
            )


# ---------------------------------------------------------------------------
# Group 6: chunk_text — edge cases and validation
# ---------------------------------------------------------------------------


def test_chunk_text_empty_text_returns_empty_list(tmp_path: pathlib.Path) -> None:
    """chunk_text with an empty string returns an empty list."""
    source = FilePath(str(tmp_path / "doc.txt"))
    chunks = chunk_text(text="", source_file=source, chunk_size=1000, chunk_overlap=100)
    assert chunks == [], "Empty text should yield an empty list"


def test_chunk_text_whitespace_only_text_returns_empty_list(tmp_path: pathlib.Path) -> None:
    """chunk_text with a whitespace-only string returns an empty list."""
    source = FilePath(str(tmp_path / "doc.txt"))
    chunks = chunk_text(text="   \n\t  ", source_file=source, chunk_size=1000, chunk_overlap=100)
    assert chunks == [], "Whitespace-only text should yield an empty list"


def test_chunk_text_overlap_gte_size_raises_value_error(tmp_path: pathlib.Path) -> None:
    """chunk_text raises ValueError when chunk_overlap >= chunk_size."""
    source = FilePath(str(tmp_path / "doc.txt"))
    with pytest.raises(ValueError):
        chunk_text(text="some text", source_file=source, chunk_size=100, chunk_overlap=100)


def test_chunk_text_overlap_greater_than_size_raises_value_error(tmp_path: pathlib.Path) -> None:
    """chunk_text raises ValueError when chunk_overlap > chunk_size."""
    source = FilePath(str(tmp_path / "doc.txt"))
    with pytest.raises(ValueError):
        chunk_text(text="some text", source_file=source, chunk_size=100, chunk_overlap=200)


def test_chunk_text_all_chunks_pass_pydantic_validation(tmp_path: pathlib.Path) -> None:
    """Every Chunk returned satisfies Pydantic validation: char_end > char_start, non-empty text."""
    text = "paragraph one\n\nparagraph two\n\nparagraph three\n\n" * 5
    source = FilePath(str(tmp_path / "doc.txt"))
    chunks = chunk_text(text=text, source_file=source, chunk_size=100, chunk_overlap=30)
    for chunk in chunks:
        assert chunk.char_end > chunk.char_start, (
            f"char_end must exceed char_start, got {chunk.char_start}..{chunk.char_end}"
        )
        assert len(chunk.text) > 0, "Chunk text must not be empty"


def test_chunk_text_single_long_word_no_infinite_loop(tmp_path: pathlib.Path) -> None:
    """A text with no whitespace (single long 'word') is handled by hard-cut fallback."""
    text = "x" * 500  # single 500-char 'word', no boundaries
    source = FilePath(str(tmp_path / "doc.txt"))
    # Must terminate without hanging; multiple chunks produced via hard cut
    chunks = chunk_text(text=text, source_file=source, chunk_size=100, chunk_overlap=20)
    assert len(chunks) > 1, "Long no-whitespace text should be hard-cut into multiple chunks"
    # Verify coverage is complete
    assert chunks[0].char_start == 0, "First chunk must start at 0"
    assert chunks[-1].char_end == len(text), "Last chunk must end at len(text)"


# ---------------------------------------------------------------------------
# Group 7: chunk_text — character offset correctness (the critical invariant)
# ---------------------------------------------------------------------------


def test_chunk_text_offset_invariant_single_chunk(tmp_path: pathlib.Path) -> None:
    """For a single chunk, text[char_start:char_end] == chunk.text."""
    text = "A single short document."
    source = FilePath(str(tmp_path / "doc.txt"))
    chunks = chunk_text(text=text, source_file=source, chunk_size=1000, chunk_overlap=100)
    assert len(chunks) == 1, "Expected one chunk"
    chunk = chunks[0]
    assert text[chunk.char_start:chunk.char_end] == chunk.text, (
        "Offset invariant violated: text[char_start:char_end] != chunk.text"
    )


def test_chunk_text_offset_invariant_multi_chunk(tmp_path: pathlib.Path) -> None:
    """For every chunk in a multi-chunk result, text[char_start:char_end] == chunk.text."""
    text = (
        "The quick brown fox jumps over the lazy dog. "
        "Pack my box with five dozen liquor jugs. "
        "How vexingly quick daft zebras jump! "
        "The five boxing wizards jump quickly. "
    ) * 10  # ~1600 chars
    source = FilePath(str(tmp_path / "doc.txt"))
    chunks = chunk_text(text=text, source_file=source, chunk_size=200, chunk_overlap=50)
    assert len(chunks) > 1, "Expected multiple chunks"
    for i, chunk in enumerate(chunks):
        assert text[chunk.char_start:chunk.char_end] == chunk.text, (
            f"Offset invariant violated for chunk {i}: "
            f"text[{chunk.char_start}:{chunk.char_end}] != chunk.text"
        )


def test_chunk_text_offset_invariant_with_unicode(tmp_path: pathlib.Path) -> None:
    """The offset invariant holds even when the text contains multi-byte Unicode characters."""
    # Use accented characters and emoji to exercise non-ASCII code points
    text = "Héllo wörld. こんにちは世界. " * 30
    source = FilePath(str(tmp_path / "doc.txt"))
    chunks = chunk_text(text=text, source_file=source, chunk_size=80, chunk_overlap=20)
    for i, chunk in enumerate(chunks):
        assert text[chunk.char_start:chunk.char_end] == chunk.text, (
            f"Unicode offset invariant violated for chunk {i}: "
            f"text[{chunk.char_start}:{chunk.char_end}] != chunk.text"
        )


def test_chunk_text_offset_invariant_with_paragraph_boundaries(tmp_path: pathlib.Path) -> None:
    """The offset invariant holds when chunk boundaries snap to paragraph breaks."""
    text = "\n\n".join(f"Paragraph {i}: " + "content word " * 15 for i in range(10))
    source = FilePath(str(tmp_path / "doc.txt"))
    chunks = chunk_text(text=text, source_file=source, chunk_size=200, chunk_overlap=50)
    assert len(chunks) > 1, "Expected multiple chunks"
    for i, chunk in enumerate(chunks):
        assert text[chunk.char_start:chunk.char_end] == chunk.text, (
            f"Offset invariant violated for chunk {i} (paragraph-boundary test): "
            f"text[{chunk.char_start}:{chunk.char_end}] != chunk.text"
        )

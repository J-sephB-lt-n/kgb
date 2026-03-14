"""Focused unit tests for the KGB chunking algorithm (F08 — Testing & Documentation).

These tests complement the chunking coverage already in ``test_ingestion.py``
(Groups 3–7).  Rather than repeating existing tests, the groups here focus on:

- **Group A**: Direct unit tests of the private ``_snap_to_boundary`` helper,
  verifying boundary priority ordering (paragraph > sentence > whitespace > hard
  cut) and edge-case inputs.
- **Group B**: Observable boundary-snapping effects through the public
  ``chunk_text`` API that are not covered in ``test_ingestion.py``.
- **Group C**: ``chunk_text`` input-validation stress cases (very small
  chunk_size, maximum valid overlap).
- **Group D**: ``source_file`` propagation behaviour (``FilePath`` typing
  preserved across multiple chunks).

All tests complete in well under 1 second; no network calls, no disk I/O
(``tmp_path`` is not required since these tests work purely with in-memory
strings and the ``FilePath`` NewType).
"""

import pathlib

import pytest

from kgb.ingestion.chunking import chunk_text, _snap_to_boundary
from kgb.models import FilePath

# A convenient source-file value reused across tests where the exact path is
# irrelevant to the behaviour under test.
_SOURCE: FilePath = FilePath("test_doc.txt")


# ---------------------------------------------------------------------------
# Group A — _snap_to_boundary unit tests (direct algorithm tests)
# ---------------------------------------------------------------------------


def test_snap_paragraph_boundary_within_window() -> None:
    """A \\n\\n within the search window causes snap to just after the \\n\\n."""
    # "aaaa\n\nbbbb" — paragraph break at index 4..6
    text = "aaaa\n\nbbbb"
    # end=10 (full text), window=10 → search region is the whole text
    result = _snap_to_boundary(text=text, end=10, window=10)
    # Should snap to just after "\n\n", i.e. index 6
    assert result == 6, f"Expected 6 (after \\n\\n), got {result}"


def test_snap_sentence_boundary_dot_space_within_window() -> None:
    """A '. ' within the search window snaps to just after '.' (space in next chunk)."""
    text = "Hello world. Next sentence."
    # end=13 (up to and including first '.'), window=13 → search whole prefix
    # '. ' is at index 11..13
    result = _snap_to_boundary(text=text, end=13, window=13)
    # Should snap to index 12 (just after '.')
    assert result == 12, f"Expected 12 (after '.'), got {result}"


def test_snap_sentence_boundary_exclamation_space_within_window() -> None:
    """A '! ' within the search window snaps to just after '!'."""
    text = "Great job! Next part here."
    # "! " is at index 9..11; end=11, window=11
    result = _snap_to_boundary(text=text, end=11, window=11)
    assert result == 10, f"Expected 10 (after '!'), got {result}"


def test_snap_sentence_boundary_question_space_within_window() -> None:
    """A '? ' within the search window snaps to just after '?'."""
    text = "Is it done? Yes it is."
    # "? " is at index 10..12; end=12, window=12
    result = _snap_to_boundary(text=text, end=12, window=12)
    assert result == 11, f"Expected 11 (after '?'), got {result}"


def test_snap_paragraph_takes_priority_over_sentence() -> None:
    """Paragraph boundary (\\n\\n) takes priority over a sentence boundary ('. ')."""
    # "aaa. bbb\n\nccc" — sentence '. ' at index 3, paragraph '\n\n' at index 8..10
    text = "aaa. bbb\n\nccc"
    result = _snap_to_boundary(text=text, end=len(text), window=len(text))
    # Paragraph break at index 8, so result should be 10 (after \n\n)
    assert result == 10, (
        f"Paragraph boundary should win over sentence boundary; expected 10, got {result}"
    )


def test_snap_sentence_takes_priority_over_whitespace() -> None:
    """Sentence boundary takes priority over a plain whitespace boundary."""
    # "aaa bbb. ccc" — whitespace at index 3, sentence '. ' at index 7..9
    text = "aaa bbb. ccc"
    result = _snap_to_boundary(text=text, end=len(text), window=len(text))
    # Sentence break at index 7, so result should be 8 (after '.')
    assert result == 8, (
        f"Sentence boundary should win over whitespace; expected 8, got {result}"
    )


def test_snap_whitespace_only_boundary_in_window() -> None:
    """When only whitespace is available in the window, snaps to just after it."""
    text = "aaaaa bbbbb"  # single space at index 5
    result = _snap_to_boundary(text=text, end=len(text), window=len(text))
    # Should snap to index 6 (just after the space)
    assert result == 6, f"Expected 6 (after whitespace), got {result}"


def test_snap_no_boundary_in_window_returns_original_end() -> None:
    """When no boundary is found within the window, the original end is returned."""
    text = "abcdefghij"  # no whitespace or punctuation
    end = 10
    result = _snap_to_boundary(text=text, end=end, window=5)
    # Search region is text[5:10] = "fghij" — no boundaries
    assert result == end, f"Expected original end {end}, got {result}"


def test_snap_window_zero_returns_original_end() -> None:
    """With window=0 the search region is empty; original end is always returned."""
    text = "aaa. bbb\n\nccc"
    end = len(text)
    result = _snap_to_boundary(text=text, end=end, window=0)
    assert result == end, f"window=0 should always return original end; got {result}"


def test_snap_boundary_at_start_of_window_still_found() -> None:
    """A boundary located exactly at end - window (inclusive edge) is found."""
    # text[0:2] = "\n\n", so if end=12 and window=12, search_start=0 and '\n\n' is at idx 0
    text = "\n\naaaaaaaaaa"  # paragraph break at index 0
    end = 12
    window = 12
    result = _snap_to_boundary(text=text, end=end, window=window)
    # "\n\n" is at search_region index 0 → result = 0 + 0 + 2 = 2
    assert result == 2, f"Boundary at start of window should be found; got {result}"


# ---------------------------------------------------------------------------
# Group B — chunk_text additional boundary behaviour
# ---------------------------------------------------------------------------


def test_chunk_text_large_overlap_boundary_window_capped_at_200() -> None:
    """When chunk_overlap > 200, the boundary search window is capped at 200."""
    # Build a text with a paragraph break exactly 150 chars before a tentative
    # chunk boundary (within the 200-char cap, but outside a 100-char window).
    # chunk_size=500, chunk_overlap=300 → window = min(300, 200) = 200
    # Place '\n\n' at offset 350 in a 500-char text.
    prefix = "A" * 350
    suffix = "B" * 150
    text = prefix + "\n\n" + suffix  # total: 502 chars; '\n\n' at index 350
    chunks = chunk_text(
        text=text,
        source_file=_SOURCE,
        chunk_size=500,
        chunk_overlap=300,
    )
    assert len(chunks) >= 1, "Should produce at least one chunk"
    # The paragraph break at offset 350 is 502-352=150 chars before tentative end=500
    # (< 200-char cap), so the first chunk should end at 352 (just after '\n\n').
    first_end = chunks[0].char_end
    assert first_end == 352, (
        f"Expected first chunk to end at 352 (after \\n\\n), got {first_end}"
    )


def test_chunk_text_paragraph_separated_text_boundaries_at_paragraph_breaks() -> None:
    """Text split into \\n\\n-separated paragraphs: chunk boundaries fall at paragraph breaks."""
    # Build 6 equal-length paragraphs; chunk_size fits ~2 paragraphs so multiple chunks occur
    para = "X" * 80 + "\n\n"  # 82 chars per paragraph + separator = 82 chars
    text = para * 6  # 492 chars total; last paragraph ends with "\n\n"
    chunks = chunk_text(
        text=text,
        source_file=_SOURCE,
        chunk_size=170,  # fits ~2 paragraphs; boundary should snap to paragraph end
        chunk_overlap=20,
    )
    assert len(chunks) > 1, "Expected multiple chunks"
    # Offset invariant must hold for all chunks
    for i, chunk in enumerate(chunks):
        assert text[chunk.char_start:chunk.char_end] == chunk.text, (
            f"Offset invariant violated for chunk {i}"
        )
    # At least one chunk boundary should land exactly at a paragraph break
    paragraph_ends = {82 * k for k in range(1, 7)}  # 82, 164, 246, ...
    chunk_ends = {c.char_end for c in chunks}
    assert chunk_ends & paragraph_ends, (
        f"No chunk end coincides with a paragraph break. "
        f"chunk_ends={sorted(chunk_ends)}, paragraph_ends={sorted(paragraph_ends)}"
    )


def test_chunk_text_sentence_snap_chunk_ends_with_period_not_space() -> None:
    """After sentence-boundary snap, the chunk text ends with '.' (not the trailing space)."""
    # Construct a text where a '. ' falls near the chunk boundary
    # "W"*85 + ". " + "Y"*200 — sentence break at index 85..87, chunk_size=100, overlap=20
    text = "W" * 85 + ". " + "Y" * 200
    chunks = chunk_text(
        text=text,
        source_file=_SOURCE,
        chunk_size=100,
        chunk_overlap=20,
    )
    assert len(chunks) >= 1, "Expected at least one chunk"
    first = chunks[0]
    assert first.text.endswith("."), (
        f"Sentence-snapped chunk should end with '.', got last char {first.text[-1]!r}"
    )


def test_chunk_text_zero_overlap_consecutive_chunks_are_contiguous() -> None:
    """With chunk_overlap=0, consecutive chunks are contiguous: chunks[i+1].char_start == chunks[i].char_end."""
    text = "abcdefghijklmnopqrstuvwxyz" * 10  # 260 chars
    chunks = chunk_text(
        text=text,
        source_file=_SOURCE,
        chunk_size=50,
        chunk_overlap=0,
    )
    assert len(chunks) > 1, "Expected multiple chunks"
    for i in range(len(chunks) - 1):
        assert chunks[i + 1].char_start == chunks[i].char_end, (
            f"Gap or overlap at boundary between chunk {i} and {i+1}: "
            f"chunks[{i}].char_end={chunks[i].char_end}, "
            f"chunks[{i+1}].char_start={chunks[i+1].char_start}"
        )


def test_chunk_text_is_deterministic() -> None:
    """chunk_text returns the same number of chunks on repeated calls with identical args."""
    text = "The quick brown fox. " * 40
    first = chunk_text(text=text, source_file=_SOURCE, chunk_size=100, chunk_overlap=30)
    second = chunk_text(text=text, source_file=_SOURCE, chunk_size=100, chunk_overlap=30)
    assert len(first) == len(second), (
        f"chunk_text is not deterministic: got {len(first)} then {len(second)} chunks"
    )
    for i, (a, b) in enumerate(zip(first, second)):
        assert a.char_start == b.char_start and a.char_end == b.char_end, (
            f"Chunk {i} differs between calls: "
            f"first={a.char_start}..{a.char_end}, second={b.char_start}..{b.char_end}"
        )


# ---------------------------------------------------------------------------
# Group C — chunk_text input-validation stress cases
# ---------------------------------------------------------------------------


def test_chunk_text_chunk_size_one_each_char_is_its_own_chunk() -> None:
    """With chunk_size=1 and chunk_overlap=0, each character becomes its own chunk."""
    text = "abc"
    chunks = chunk_text(text=text, source_file=_SOURCE, chunk_size=1, chunk_overlap=0)
    assert len(chunks) == len(text), (
        f"Expected {len(text)} chunks (one per character), got {len(chunks)}"
    )
    for i, chunk in enumerate(chunks):
        assert chunk.text == text[i], (
            f"Chunk {i} text should be {text[i]!r}, got {chunk.text!r}"
        )
        assert text[chunk.char_start:chunk.char_end] == chunk.text, (
            f"Offset invariant violated for chunk {i}"
        )


def test_chunk_text_maximum_valid_overlap_does_not_raise_and_offset_invariant_holds() -> None:
    """chunk_overlap == chunk_size - 1 is valid; terminates and offset invariant holds."""
    text = "abcdefghij" * 5  # 50 chars
    chunk_size = 10
    chunk_overlap = chunk_size - 1  # 9 — maximum valid overlap
    chunks = chunk_text(
        text=text,
        source_file=_SOURCE,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    assert len(chunks) > 0, "Expected at least one chunk"
    for i, chunk in enumerate(chunks):
        assert text[chunk.char_start:chunk.char_end] == chunk.text, (
            f"Offset invariant violated for chunk {i} with max overlap"
        )


# ---------------------------------------------------------------------------
# Group D — source_file propagation
# ---------------------------------------------------------------------------


def test_chunk_text_source_file_on_every_chunk_with_multiple_chunks() -> None:
    """source_file is present on every chunk when multiple chunks are produced."""
    text = "hello world foo bar baz " * 20  # 480 chars
    source = FilePath("my/special/path.txt")
    chunks = chunk_text(
        text=text,
        source_file=source,
        chunk_size=100,
        chunk_overlap=20,
    )
    assert len(chunks) > 1, "Expected multiple chunks to exercise the invariant"
    for i, chunk in enumerate(chunks):
        assert chunk.source_file == source, (
            f"Chunk {i} has source_file={chunk.source_file!r}, expected {source!r}"
        )


def test_chunk_text_source_file_value_is_not_altered() -> None:
    """source_file on each chunk is exactly the value passed in, not normalised."""
    # Use a path with mixed case and unusual separators to verify no normalisation occurs
    source = FilePath("Docs/SubDir/../File With Spaces.txt")
    text = "Some content. " * 20
    chunks = chunk_text(
        text=text,
        source_file=source,
        chunk_size=50,
        chunk_overlap=10,
    )
    assert len(chunks) >= 1, "Expected at least one chunk"
    for chunk in chunks:
        assert chunk.source_file == source, (
            f"source_file was altered: expected {source!r}, got {chunk.source_file!r}"
        )

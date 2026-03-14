"""Rolling-window text chunker for the KGB ingestion layer.

Splits an arbitrary text string into overlapping :class:`~kgb.models.Chunk`
objects using a configurable window size and overlap.  Chunk boundaries are
snapped to paragraph breaks, sentence breaks, or whitespace where possible to
avoid mid-word cuts.
"""

from kgb.models import Chunk, FilePath

# Maximum characters to search backwards from the tentative chunk end when
# looking for a smart boundary.
_MAX_BOUNDARY_SEARCH: int = 200


def chunk_text(
    text: str,
    source_file: FilePath,
    chunk_size: int,
    chunk_overlap: int,
) -> list[Chunk]:
    """Split *text* into overlapping :class:`~kgb.models.Chunk` objects.

    The algorithm uses a rolling-window strategy:

    1. Start at ``pos = 0``.
    2. Tentatively set ``end = min(pos + chunk_size, len(text))``.
    3. If not at the end of the text, search backwards from ``end`` for the
       nearest clean boundary (paragraph → sentence → whitespace → hard cut).
    4. Emit a :class:`~kgb.models.Chunk` for ``text[pos:end]``.
    5. Advance ``pos = max(pos + 1, end - chunk_overlap)`` to guarantee
       forward progress while preserving the requested overlap.
    6. Repeat until ``pos >= len(text)``.

    The critical invariant is: ``text[chunk.char_start:chunk.char_end] == chunk.text``
    for every returned chunk.

    Args:
        text: The full document text to split.
        source_file: :data:`~kgb.models.FilePath` identifying the originating
            document, attached to every emitted chunk.
        chunk_size: Target maximum length (in characters) of each chunk.
        chunk_overlap: Number of characters that consecutive chunks share.
            Must be strictly less than *chunk_size*.

    Returns:
        A list of :class:`~kgb.models.Chunk` objects ordered by ``char_start``.
        Returns an empty list if *text* is empty or whitespace-only.

    Raises:
        ValueError: If ``chunk_overlap >= chunk_size``.
    """
    if chunk_overlap >= chunk_size:
        raise ValueError(
            f"chunk_overlap ({chunk_overlap}) must be less than "
            f"chunk_size ({chunk_size})."
        )

    if not text.strip():
        return []

    boundary_search_window: int = min(chunk_overlap, _MAX_BOUNDARY_SEARCH)
    chunks: list[Chunk] = []
    pos: int = 0
    text_length: int = len(text)

    while pos < text_length:
        end: int = min(pos + chunk_size, text_length)

        # Only attempt smart boundary detection when we are not already at the
        # end of the text (no need to snap a final trailing chunk).
        if end < text_length:
            end = _snap_to_boundary(text=text, end=end, window=boundary_search_window)

        assert end > pos, f"Chunker made no forward progress at pos={pos}"
        assert end <= text_length, f"end={end} exceeded text_length={text_length}"

        chunks.append(
            Chunk(
                text=text[pos:end],
                source_file=source_file,
                char_start=pos,
                char_end=end,
            )
        )

        # If this chunk reached the end of the text, we are done.
        if end == text_length:
            break

        next_pos: int = end - chunk_overlap
        # Guarantee at least one character of forward progress to prevent
        # infinite loops when boundary snapping shrinks the chunk to nothing.
        pos = max(pos + 1, next_pos)

    return chunks


def _snap_to_boundary(text: str, end: int, window: int) -> int:
    """Return the nearest clean boundary at or before *end* within *window* chars.

    Priority order:
    1. Paragraph boundary (``\\n\\n``) — snaps *end* to just after the ``\\n\\n``.
    2. Sentence boundary (``'. '``, ``'! '``, ``'? '``) — snaps to just after the
       terminator (``'.'``, ``'!'``, ``'?'``); the trailing space becomes the first
       character of the next chunk.
    3. Any whitespace character — snaps to just after the whitespace.
    4. Hard cut at *end* (fallback — no boundary found within *window*).

    Args:
        text: The full source text string.
        end: Tentative end position (exclusive index into *text*).
        window: Maximum number of characters to search backwards.

    Returns:
        Adjusted end position, guaranteed to be in the range
        ``[end - window, end]`` and always > 0.
    """
    search_start: int = max(0, end - window)
    search_region: str = text[search_start:end]

    # 1. Paragraph boundary: "\n\n"
    idx = search_region.rfind("\n\n")
    if idx != -1:
        # Snap end to just *after* the double newline so the newlines belong to
        # the current chunk, not the next one.
        return search_start + idx + 2

    # 2. Sentence boundary: ". ", "! ", "? "
    best_sentence: int = -1
    for terminator in (". ", "! ", "? "):
        idx = search_region.rfind(terminator)
        if idx != -1 and idx > best_sentence:
            best_sentence = idx
    if best_sentence != -1:
        # Include the terminator punctuation in the current chunk; the space
        # after it will be the first character of the next chunk.
        return search_start + best_sentence + 1

    # 3. Whitespace boundary: any whitespace character
    for i in range(len(search_region) - 1, -1, -1):
        if search_region[i].isspace():
            # Include the whitespace in the current chunk.
            return search_start + i + 1

    # 4. Hard cut fallback — no boundary found.
    return end

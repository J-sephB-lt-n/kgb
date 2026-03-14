# F03 — Document Ingestion & Chunking: Implementation Plan

## Goal

Implement two modules in `src/kgb/ingestion/`:

1. **`reader.py`** — reads one or more `.txt` / `.md` files as UTF-8 text, crashing with a clear error if a file does not exist or is unreadable.
2. **`chunking.py`** — splits a text string into overlapping `Chunk` objects using a rolling-window strategy, with smart boundary detection that prefers paragraph or sentence boundaries over mid-word cuts.

Both modules must integrate with the `Chunk` domain model already defined in `src/kgb/models.py`.

---

## Files to Create or Modify

| File | Action |
|---|---|
| `src/kgb/ingestion/__init__.py` | Populate with package docstring and public re-exports (`read_file`, `chunk_text`) |
| `src/kgb/ingestion/reader.py` | **Create** — `read_file(path: str | Path) -> str` function |
| `src/kgb/ingestion/chunking.py` | **Create** — `chunk_text(text: str, source_file: FilePath, chunk_size: int, chunk_overlap: int) -> list[Chunk]` function |
| `tests/test_ingestion.py` | **Create** (by test-writer agent) — unit tests for both modules |

No other files need modification for this feature.

---

## Design Decisions

### 1. `read_file` raises `FileNotFoundError` / `OSError` on failure

Per FR-1 and the PRD's "crash with a clear error message" requirement, file-read failures must propagate as exceptions (not be swallowed or converted to empty strings). The CLI layer (F07) will handle formatting these for the end user. At this stage `read_file` should let the natural `FileNotFoundError` / `PermissionError` from `Path.read_text()` propagate unchanged.

**Rationale**: AGENTS.md mandates fail-fast exception handling. No silent failures.

### 2. Only `.txt` and `.md` extensions are accepted

`read_file` should raise a `ValueError` if the file extension is not `.txt` or `.md`. This prevents silent misuse on binary or unsupported formats.

**Assumption**: Extension check is case-insensitive (`.TXT`, `.MD` are accepted).

### 3. `chunk_text` returns `list[Chunk]`

The return type is `list[Chunk]` (from `kgb.models`). Each `Chunk` carries `text`, `source_file`, `char_start`, and `char_end` — the character offsets within the **original full text** (not relative to any prior chunk).

### 4. Rolling-window chunking algorithm

The algorithm is:

1. Start at position `pos = 0`.
2. Tentatively set `end = min(pos + chunk_size, len(text))`.
3. If `end < len(text)`, look backwards from `end` for the nearest paragraph boundary (`\n\n`). If found within the last `boundary_search_window` characters, snap `end` to that position + 2. Otherwise, look for a sentence boundary (`. `, `! `, `? `). If that also fails, look for any whitespace. If nothing is found, fall back to the hard character cut.
4. Emit `Chunk(text=text[pos:end], source_file=source_file, char_start=pos, char_end=end)`.
5. Advance: `pos = end - chunk_overlap` (but no less than `pos + 1` to guarantee forward progress).
6. Continue until `pos >= len(text)`.

**Boundary search window**: `min(chunk_overlap, 200)` characters — searching backwards from `end` by at most this many characters. This avoids very short chunks when `chunk_overlap` is large.

**Rationale**: This matches FR-2's requirement for "smart boundary detection" while remaining simple, deterministic, and parameter-free beyond `chunk_size` and `chunk_overlap`.

### 5. Empty input handling

- If `text` is empty (or whitespace-only), `chunk_text` returns an empty list.
- `read_file` returning an empty string is valid; `chunk_text` will simply return `[]`.

### 6. `chunk_overlap` must be less than `chunk_size`

A `ValueError` should be raised by `chunk_text` if `chunk_overlap >= chunk_size`, since this would either cause infinite loops or produce no useful chunks.

### 7. `FilePath` NewType usage

Per F02 dev notes, callers must pass `FilePath(path_str)` when constructing `Chunk` objects to keep `uv run ty check src/kgb/` clean. `chunk_text` should accept `source_file: FilePath` directly (not `str`).

For `read_file`, the signature accepts `pathlib.Path | str` for ergonomics but internally converts to `Path` for all I/O operations — following the AGENTS.md guideline that code must not be platform-specific.

### 8. Module structure and imports

All imports at the top of each file (AGENTS.md). No relative pathing hacks. `chunking.py` imports `Chunk` and `FilePath` from `kgb.models`. `reader.py` has no dependency on `kgb.models`.

---

## Tests to Write

Tests live in `tests/test_ingestion.py`. The test-writer agent should create this file. Existing test files must not be modified.

### Group 1: `read_file` — happy path

- Given a `.txt` file containing known UTF-8 content, `read_file` returns that content as a string.
- Given a `.md` file containing known UTF-8 content, `read_file` returns that content as a string.
- Extensions are case-insensitive: `.TXT` and `.MD` files are accepted.

### Group 2: `read_file` — error cases

- Given a path to a non-existent file, `read_file` raises `FileNotFoundError`.
- Given a path with an unsupported extension (e.g. `.csv`, `.pdf`), `read_file` raises `ValueError`.
- The error message from `ValueError` should include the file extension so the user knows what was wrong.

### Group 3: `chunk_text` — basic chunking

- Given a short text (shorter than `chunk_size`), `chunk_text` returns exactly one `Chunk` whose `text` equals the full input, `char_start == 0`, and `char_end == len(text)`.
- Given a text exactly equal to `chunk_size` characters, a single chunk is returned.
- Given a text longer than `chunk_size`, multiple chunks are returned.
- All returned `Chunk` objects have the correct `source_file`.

### Group 4: `chunk_text` — overlap correctness

- With `chunk_overlap > 0`, consecutive chunks overlap: the end of chunk N and the start of chunk N+1 share at least `chunk_overlap - boundary_search_window` characters (allowing for boundary snapping).
- More precisely: `chunk[i+1].char_start < chunk[i].char_end` (overlap exists).
- The `char_start` of the first chunk is always 0.
- The `char_end` of the last chunk equals `len(text)`.

### Group 5: `chunk_text` — smart boundary detection

- Given a text with paragraph breaks (`\n\n`) near a chunk boundary, the resulting chunk should end at (or very near) the paragraph break rather than mid-sentence.
- Given a text with sentence boundaries (`. `) near a chunk boundary, the chunk ends at or near the sentence boundary.
- Chunks never end mid-word (unless there is no whitespace at all in the text).

### Group 6: `chunk_text` — edge cases and validation

- Empty text returns an empty list.
- Whitespace-only text returns an empty list.
- `chunk_overlap >= chunk_size` raises `ValueError`.
- Each returned `Chunk` passes Pydantic model validation (i.e., `char_end > char_start`, `text` is non-empty).
- A text consisting of a single word longer than `chunk_size` characters is handled without infinite loop (hard-cut fallback).

### Group 7: `chunk_text` — character offset correctness

- For every chunk, `text[chunk.char_start:chunk.char_end]` applied to the original text equals `chunk.text`. This is the most important invariant.
- This should be verified for all chunks in a multi-chunk scenario.

---

## Risks and Ambiguities

### Ambiguity 1: What does "smart boundary detection" mean exactly?

The PRD says "chunk boundaries should prefer splitting at paragraph or sentence boundaries where possible". This is intentionally vague.

**Possible interpretations**:
1. Use `\n\n` as paragraph break, and `. `/`! `/`? ` as sentence break (simple heuristics).
2. Use a full NLP sentence tokenizer (e.g. `nltk`).
3. Only paragraph breaks, not sentence breaks.

**Assumption**: Interpretation 1 — simple heuristics (paragraph > sentence > whitespace > hard cut), without any NLP library dependency. This keeps the implementation lightweight and dependency-free. The boundary search window prevents excessively short chunks. This is documented above in Design Decision 4.

### Ambiguity 2: What `char_start`/`char_end` represent for overlapping chunks?

Are the offsets relative to the original file content or relative to the previous chunk?

**Assumption**: Offsets are always relative to the **original full text** string (as read from the file). This is required for provenance correctness in the final output (FR-6) and is consistent with the `Chunk` model's field names (`char_start`, `char_end`). The test in Group 7 explicitly verifies this invariant.

### Ambiguity 3: Should `chunk_text` accept `str` or `pathlib.Path` for `source_file`?

The `Chunk` model uses `FilePath` (a `NewType(str)`). Passing `Path` objects directly would fail `ty` checking.

**Assumption**: `chunk_text` accepts `source_file: FilePath` (already a `str` subtype) and passes it directly to `Chunk`. Callers are responsible for constructing `FilePath(str(path))` before calling `chunk_text`. This is consistent with F02's NewType patterns.

### Ambiguity 4: Multi-file reading — is it in scope for F03?

The PRD says `--input` accepts multiple files. F03's description says "implement reader.py to read `.txt` and `.md` files". The CLI (F07) will call `read_file` once per file in a loop.

**Assumption**: `read_file` reads a single file. There is no `read_files` bulk function in F03. The multi-file iteration is F07's concern.

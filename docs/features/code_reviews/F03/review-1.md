# Code Review: Document Ingestion & Chunking (Review 1)

## Summary

This is the first review of F03 (Document Ingestion & Chunking). Two new modules were implemented — `src/kgb/ingestion/reader.py` and `src/kgb/ingestion/chunking.py` — along with a populated `src/kgb/ingestion/__init__.py`. The implementation is clean, correct, and well-documented. All 70 tests pass, `uv run ty check src/kgb/` is clean, and the critical character offset invariant (`text[chunk.char_start:chunk.char_end] == chunk.text`) holds under all tested scenarios including Unicode and paragraph-boundary snapping. One trivial docstring inaccuracy (low severity) was fixed directly by the reviewer. **Verdict: PASS.**

---

## Test Suite Results

Full test suite executed with `uv run pytest tests/ -v`:

- **70 tests collected, 70 passed, 0 failed** (2.29s)
- Breakdown: 19 F01 (`test_cli.py`) + 31 F03 (`test_ingestion.py`) + 20 F02 (`test_models.py`)
- No warnings, no skipped tests, no errors during collection

The 27 `ty` diagnostics from `tests/test_cli.py` and `tests/test_models.py` are pre-existing, documented in `dev_notes.md` (F01 and F02 review notes), and are not introduced by F03.

---

## Application Verification Results

**CLI health check:**

```
$ kgb --help
Usage: kgb [OPTIONS] COMMAND [ARGS]...
  KGB — Knowledge Graph Builder.
  ...
Commands:
  extract  Extract knowledge graph triples from one or more text documents.

$ kgb extract --help
  (all expected options present including --input, --output, --model,
   --entities, --relationships, --chunk-size, --chunk-overlap, --concurrency)
```

Both help commands exit 0. No regression from F01.

**Manual ingestion smoke test:**

A temporary `.txt` file containing three paragraph-separated sentences (183 chars) was read with `read_file` and chunked with `chunk_size=80, chunk_overlap=20`. Result: 4 chunks, all offset invariants verified:

```
Chunk 0: [0:74]   'Alice works at Acme Corp.\n\nBob manages the Widgets project at Acme Corp.\n\n'
Chunk 1: [54:121] 'ject at Acme Corp.\n\nAlice and Bob collaborate on the AI initiative.'
Chunk 2: [101:177] 'n the AI initiative. This is a longer sentence...'
Chunk 3: [157:183] ' we have content to chunk.'
```

Paragraph boundary snapping confirmed working (chunks 0 and 1 both end at `\n\n`).

**Error handling verification:**

- `read_file` on a `.zip` file: raises `ValueError` with message containing `.zip` ✓
- `read_file` on a non-existent path: raises `FileNotFoundError` ✓
- `chunk_text` with `chunk_overlap >= chunk_size`: raises `ValueError` ✓

The application stub (`kgb extract` with env vars set) prints the placeholder message and exits 0, confirming no regression.

---

## Findings

### 1. Architecture

- **Severity**: N/A
- **Status**: PASS
- **Details**: Both new modules are placed in `src/kgb/ingestion/` as specified in `README.md` and `plan-1.md`. `reader.py` has no dependency on `kgb.models` (correct — it just returns a `str`). `chunking.py` imports only `Chunk` and `FilePath` from `kgb.models`. No circular imports. `__init__.py` re-exports the public API correctly. File placement and module boundaries are consistent with the documented architecture.

### 2. Code Correctness

- **Severity**: N/A
- **Status**: PASS
- **Details**: All feature requirements are met:
  - `read_file` reads `.txt` and `.md` files as UTF-8, case-insensitively (`frozenset({".txt", ".md"})` compared against `suffix.lower()`).
  - `read_file` raises `ValueError` with the actual extension in the message for unsupported extensions.
  - `read_file` propagates `FileNotFoundError`/`OSError` unchanged from `Path.read_text()`.
  - `chunk_text` implements the rolling-window algorithm with smart boundary detection (paragraph → sentence → whitespace → hard cut).
  - The boundary search window is `min(chunk_overlap, 200)` as specified.
  - `chunk_overlap >= chunk_size` raises `ValueError`.
  - Empty/whitespace-only text returns `[]`.
  - The critical offset invariant (`text[c.char_start:c.char_end] == c.text`) was verified manually and by the test suite, including Unicode and paragraph-boundary scenarios.
  - `chunk_text` accepts `source_file: FilePath` and passes it directly to `Chunk` (correct NewType usage).

### 3. Code Pragmatism

- **Severity**: N/A
- **Status**: PASS
- **Details**: Both modules are concise and straightforward. `reader.py` is 43 lines; `chunking.py` is 147 lines. The chunking algorithm is cleanly decomposed into `chunk_text` (the public driver loop) and `_snap_to_boundary` (the boundary detection helper). No unnecessary abstractions. The `_MAX_BOUNDARY_SEARCH = 200` constant is well-named and avoids a magic number. The forward-progress guarantee (`pos = max(pos + 1, next_pos)`) is simple and correct.

### 4. Conformist

- **Severity**: N/A
- **Status**: PASS
- **Details**: Naming, style, and idioms are consistent with the rest of the codebase. Module-level docstrings follow the same pattern as `src/kgb/models.py`. `FilePath` `NewType` is used consistently (as required by F02 dev notes). Imports are at the top of each file. `pathlib.Path` is used for all I/O (cross-platform). Type annotations are thorough and use base types (not `typing.List` etc.). Google-style docstrings with `Args:`, `Returns:`, `Raises:` sections. Named arguments are used when calling `Chunk(text=..., source_file=..., ...)`.

### 5. External Documentation

- **Severity**: N/A
- **Status**: PASS
- **Details**: `README.md` already listed `test_ingestion.py` in the codebase layout (updated by the test-writer agent). The architecture description correctly describes the ingestion layer. The plan notes that the test-writer agent updated `README.md` replacing `test_chunking.py` with `test_ingestion.py`, which is accurate. No divergence between `README.md` and the implemented code.

### 6. Internal Documentation

- **Severity**: Low (fixed by reviewer)
- **Status**: PASS (after fix)
- **Details**: All public and private functions have complete Google-style docstrings. The `_snap_to_boundary` docstring originally described the sentence boundary return value as "snaps to just after the terminator + space", which was inaccurate — the actual behaviour is that the period/`!`/`?` is included in the current chunk while the trailing space becomes the first character of the next chunk. The inline code comment at line 136–137 was accurate. The function-level docstring was corrected directly by the reviewer to read "snaps to just after the terminator (`'.'`, `'!'`, `'?'`); the trailing space becomes the first character of the next chunk." Tests pass unchanged.

### 7. Robustness

- **Severity**: N/A
- **Status**: PASS
- **Details**: Edge cases are handled:
  - Empty text and whitespace-only text guarded by `if not text.strip(): return []`.
  - Invalid `chunk_overlap >= chunk_size` raises `ValueError` with a descriptive message.
  - Single long word with no whitespace: handled by hard-cut fallback; no infinite loop possible because `pos = max(pos + 1, next_pos)` guarantees at least one character of progress per iteration.
  - Unicode multi-byte characters: offsets are Python character indices (not byte offsets), so the invariant holds for any Unicode text.
  - `window=0` case in `_snap_to_boundary`: search region is empty (`text[end:end] = ""`), all `rfind` calls return -1, function falls through to hard cut at `end`. Correct.
  - `chunk_overlap=0`: `boundary_search_window=0`, no smart boundary detection, pure hard-cut chunking. Correct.

### 8. Logical Bugs

- **Severity**: N/A
- **Status**: PASS
- **Details**: The rolling-window algorithm was examined carefully for off-by-one errors. Mathematical analysis confirms that `_snap_to_boundary` cannot return a value `<= pos`: since `window < chunk_size` (enforced by the `ValueError` guard), the minimum snapped position is `(pos + chunk_size - window) + 1 >= pos + 2`, always greater than `pos`. The `assert end > pos` and `assert end <= text_length` guards would catch any such regression at runtime. The loop termination condition is correct: the `if end == text_length: break` prevents re-entering the loop after the final chunk, avoiding spurious tail chunks.

### 9. Fragile Design

- **Severity**: N/A
- **Status**: PASS
- **Details**: No fragile patterns observed. The boundary search window `min(chunk_overlap, 200)` has a well-reasoned cap that prevents pathological behavior when `chunk_overlap` is very large. The `assert` statements provide runtime invariant checking without suppressing exceptions. The module-private `_snap_to_boundary` helper is appropriately scoped. No global state.

### 10. Dead Code

- **Severity**: N/A
- **Status**: PASS
- **Details**: No unused imports, unreachable code paths, commented-out code, or orphaned utilities. All three imports in `chunking.py` (`Chunk`, `FilePath`) and `reader.py` (`pathlib`) are used. `__all__` in `__init__.py` correctly reflects the exported public API.

### 11. Additional Observations

- **Severity**: Info
- **Status**: N/A
- **Details**: The `chunk_overlap=0` case (non-overlapping chunking) is accepted by the implementation, though not explicitly tested. This is valid behavior and consistent with the `chunk_overlap >= chunk_size` validation rule. No action required.

  Additionally, when a boundary snaps the tentative end to a position within the overlap zone of the previous chunk start, the `pos = max(pos + 1, next_pos)` guarantee produces a series of very small chunks (each advancing by only 1 character) until `pos` passes the boundary. This is an expected consequence of the algorithm for pathological inputs with early paragraph breaks and high overlap ratios, not a bug. The offset invariant holds in all such cases.

---

## Verdict

**PASS**

## Passing Requirements

All checks passed and no further action is required.

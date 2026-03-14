# Code Review: CLI Interface & User Experience (Review 1)

## Summary

This review covers F07 (CLI Interface & User Experience), which wires together the full KGB extraction pipeline inside `kgb extract` via a new `src/kgb/pipeline.py` module. The overall implementation is clean, well-structured, and passes all 202 tests with `uv run ty check src/kgb/` fully clean. However, one Medium-severity finding causes an automatic review failure: the Rich progress bar displays a static `"Extracting triples..."` description throughout the extraction run, never updating with per-chunk contextual text as explicitly required by the feature description and PRD FR-8 ("Progress text shows current position: e.g. `chunk 3/12 in document 1/5`"). The `doc_idx` parameter accepted by `_extract_with_progress` is unused, confirming the contextual update was not implemented.

**Verdict: FAIL**

---

## Test Suite Results

Command: `uv run pytest tests/`

- **202 tests collected, 202 passed, 0 failed** in 12.54 s
- All 19 new F07 tests pass.
- All 183 pre-existing tests (F01–F06) continue to pass (no regressions).

Type checks: `uv run ty check src/kgb/` — **All checks passed!**

---

## Application Verification Results

All verifications performed with the editable install (`uv run kgb ...`):

| Check | Result |
|---|---|
| `kgb --help` | PASS — shows `extract` subcommand correctly |
| `kgb extract --help` | PASS — all required options listed (`--input`, `--output`, `--model`, `--entities`, `--relationships`, `--chunk-size`, `--chunk-overlap`, `--concurrency`, `--verbose`) |
| Missing `OPENAI_API_KEY` | PASS — exits non-zero with clear error "Environment variable OPENAI_API_KEY is not set." |
| Missing `OPENAI_BASE_URL` | PASS — exits non-zero with clear error "Environment variable OPENAI_BASE_URL is not set." |
| Missing input file (file not found) | PASS — crashes with `FileNotFoundError` (fail-fast, full stack trace) |

No regressions observed in the application's previously completed features (all 202 tests pass).

---

## Findings

### 1. Architecture

- **Severity**: Info
- **Status**: PASS
- **Details**: `pipeline.py` is correctly placed at `src/kgb/pipeline.py` as specified in the plan. `cli.py` remains thin: it validates env vars, constructs the `AsyncOpenAI` client, sets logging level, and delegates to `asyncio.run(run_pipeline(...))`. The module boundary is clean and consistent with the codebase's existing layering (thin CLI + async pipeline module).

### 2. Code Correctness

- **Severity**: Medium
- **Status**: FAIL
- **Details**: The Rich progress bar initialises with a static description `"Extracting triples..."` (pipeline.py:139) and **never updates** it per chunk or per document. The feature description requires "Rich progress bar with contextual text (chunk X/Y in document A/B)" and PRD FR-8 states: "Progress text shows current position: e.g. `chunk 3/12 in document 1/5`."

  The `_extract_with_progress` inner function at pipeline.py:142 accepts a `doc_idx: int` parameter but never uses it. There is also no per-chunk index counter tracked, so neither the "chunk X/Y" nor "in document A/B" text can be generated. The progress bar does correctly advance once per completed chunk (the bar itself works), but the contextual description text is missing entirely.

  All other correctness requirements are met: multi-file ingestion works, async concurrency via `asyncio.Semaphore` is correct, normalization + deduplication are applied in the right order, graph construction and serialisation work, confirmation prompt with `confirm=False` bypass works, error propagation is fail-fast, summary output is printed.

### 3. Code Pragmatism

- **Severity**: Info
- **Status**: PASS
- **Details**: The implementation is clean and non-convoluted. `asyncio.gather` with a list comprehension of coroutines is the idiomatic approach. `contextlib.nullcontext()` as a no-op context manager for `progress=False` is the standard pattern. No unnecessary abstractions.

### 4. Conformist

- **Severity**: Info
- **Status**: PASS
- **Details**: The new files follow all established conventions: Google-style docstrings, named arguments, `from __future__ import annotations` absent (per AGENTS.md), `FilePath(str(Path(f)))` NewType constructor pattern, `typing.NewType` imports from `kgb.models`, async/await usage consistent with F04. `logging.basicConfig(force=True)` follows the pattern documented in dev_notes.md.

### 5. External Documentation

- **Severity**: Info
- **Status**: PASS
- **Details**: `README.md` was updated to include `pipeline.py` in the codebase layout (line 48) and `test_pipeline.py` in the test layout (line 81). The architecture section still accurately mentions `--verbose` (line 98). The usage example is unchanged and still valid. No contradictions introduced.

### 6. Internal Documentation

- **Severity**: Info
- **Status**: PASS
- **Details**: `pipeline.py` has a comprehensive module-level docstring listing all six pipeline stages, and `run_pipeline()` has a complete Google-style docstring with `Args:` and `Raises:` sections. `cli.py`'s module docstring and the `extract` command docstring are accurate. The inline stage comments (Stage 1 through Stage 6) are clear and well-placed.

### 7. Robustness

- **Severity**: Info
- **Status**: PASS
- **Details**: Environment variables are validated at invocation time (not import time), so `--help` works without them. `FileNotFoundError` from `read_file` propagates uncaught per the fail-fast policy. `openai.APIError` propagates uncaught from `asyncio.gather`. The empty-input case (no triples) exits cleanly and writes an empty graph. No sentinel values or silent error swallowing detected.

### 8. Logical Bugs

- **Severity**: Info
- **Status**: PASS
- **Details**: `asyncio.gather` preserves ordering of results (matching the `all_chunks` order), so provenance can be correlated correctly. The flatten step (`[t for chunk_triples in results for t in chunk_triples]`) is correct. `normalize_triples` is called before `deduplicate_triples`, matching the contract documented in dev_notes.md. `entity_types = list(entities) if entities else None` correctly converts empty tuple to `None` (unconstrained) as required by F04's `build_extraction_prompt`.

  One minor concern: `task_id` is defined at pipeline.py:138 inside `if progress and rich_progress is not None:`, and referenced at pipeline.py:153 inside the same condition. This is logically safe (same guard), but if those conditions diverged, `task_id` would be referenced before assignment. No real bug in current code.

### 9. Fragile Design

- **Severity**: Info
- **Status**: PASS
- **Details**: The `if progress and rich_progress is not None:` pattern is used twice (lines 137 and 152) with the same semantics. It would be slightly cleaner to define `task_id` unconditionally (or use `Optional[TaskID]`) and guard on it directly, but this is not a significant fragility concern.

### 10. Dead Code

- **Severity**: Low
- **Status**: FAIL
- **Details**: The `doc_idx: int` parameter in `_extract_with_progress` (pipeline.py:142) is accepted but never referenced inside the function body. This parameter was presumably added to support contextual progress text updates but was not implemented. It is dead code and an accurate signal of the incomplete FR-8 contextual text feature.

  In `tests/test_pipeline.py:776`, `original_run_pipeline = None` is assigned but never read. This is dead code in the test file. (Per AGENTS.md, existing tests cannot be modified, so this is noted but not fixable in this review.)

### 11. FR-8 Contextual Progress Text (Missing Feature)

- **Severity**: Medium
- **Status**: FAIL
- **Details**: To be explicit about the scope of the FR-8 gap:
  - The `Progress` widget is set up correctly with `SpinnerColumn`, `TextColumn`, and `BarColumn`.
  - The task advances once per completed chunk (progress bar works).
  - What is missing: the description is never updated from `"Extracting triples..."` to contextual text like `"chunk 3/12 in document 1/5"`.
  - Implementing this requires: (a) tracking the per-chunk index within each document (or a global chunk counter), (b) calling `rich_progress.update(task_id, description=f"chunk {chunk_num}/{total_chunks} in document {doc_idx}/{num_files}")` inside `_extract_with_progress` after each completion.
  - Note: since chunks are dispatched concurrently via `asyncio.gather`, the "current" chunk number shown during extraction may not be perfectly monotonic when multiple chunks complete simultaneously, but the advance/update approach still gives meaningful feedback.

---

## Verdict

**FAIL**

---

## Passing Requirements

The following requirements must **all** be met for the next review to pass:

1. **Rich progress bar contextual text (FR-8)**: The `_extract_with_progress` helper in `src/kgb/pipeline.py` must update the Rich progress task's description after each chunk completes to show a string in the format `"chunk X/Y in document A/B"` (or equivalent), where X is the 1-based index of the completed chunk across all files, Y is the total chunk count, A is the 1-based document index, and B is the total number of input files. The `rich_progress.update(task_id, description=...)` method (or equivalent Rich API) must be used for this purpose.

2. **Remove dead code — unused `doc_idx` parameter**: The `doc_idx: int` parameter in the `_extract_with_progress` inner function (pipeline.py:142) must either be used (to implement requirement 1 above) or removed. It must not remain as a declared-but-unused parameter.

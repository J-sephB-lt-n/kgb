# Code Review: CLI Interface & User Experience (Review 2)

## Summary

This is a targeted re-review of F07 (CLI Interface & User Experience) following a
failed first review. The only failing requirement from review-1 was the missing
FR-8 contextual Rich progress text: the progress bar was initialised with a static
`"Extracting triples..."` description and never updated per chunk, and the `doc_idx`
parameter in `_extract_with_progress` was unused dead code. The Code agent addressed
both issues in `src/kgb/pipeline.py` by adding a `chunk_num` parameter and calling
`rich_progress.update(task_id, description=...)` with the required
`"chunk X/Y in document A/B"` format after each chunk completes. All 202 tests pass
and `uv run ty check src/kgb/` is clean. Both passing requirements from review-1 are
fully met. No new issues were introduced.

**Verdict: PASS**

---

## Test Suite Results

Command: `uv run pytest tests/`

- **202 tests collected, 202 passed, 0 failed** in 8.24 s
- All 19 F07 tests pass.
- All 183 pre-existing tests (F01–F06) continue to pass — no regressions.

Type checks: `uv run ty check src/kgb/` — **All checks passed!**

---

## Application Verification Results

All verifications performed with the editable install (`uv run kgb ...`):

| Check | Result |
|---|---|
| `kgb --help` | PASS — shows `extract` subcommand correctly |
| `kgb extract --help` | PASS — all required options listed (`--input`, `--output`, `--model`, `--entities`, `--relationships`, `--chunk-size`, `--chunk-overlap`, `--concurrency`, `--verbose`) |
| Missing `OPENAI_API_KEY` (set to `""`) | PASS — exits non-zero with clear error "Environment variable OPENAI_API_KEY is not set." |
| Missing `OPENAI_BASE_URL` (set to `""`) | PASS — exits non-zero with clear error "Environment variable OPENAI_BASE_URL is not set." |

No regressions observed in the application's previously completed features (all 202 tests pass).

---

## Findings

### Requirement 1: Rich progress bar contextual text (FR-8)

- **Severity**: Medium (from review-1)
- **Status**: PASS
- **Details**: `_extract_with_progress` in `pipeline.py:142–159` now accepts
  `chunk_num: int, doc_idx: int, chunk: Chunk`. After `extract_triples` returns,
  if `progress and rich_progress is not None`, it constructs the description string:

  ```python
  f"chunk {chunk_num}/{total_chunks} in document {doc_idx}/{num_files}"
  ```

  and calls `rich_progress.update(task_id, description=description)` followed by
  `rich_progress.advance(task_id)`. This matches the exact format required by PRD
  FR-8 (`"chunk 3/12 in document 1/5"` example) and the review-1 passing requirement.

  The call site (`pipeline.py:162–165`) uses
  `enumerate(all_chunks, start=1)` to supply a 1-based `chunk_num` for each
  `(doc_idx, chunk)` pair, which is correct.

  The guard `if progress and rich_progress is not None:` ensures the update call
  is only made when Rich is active, so `progress=False` tests are unaffected.

### Requirement 2: Remove dead code — unused `doc_idx` parameter

- **Severity**: Low (from review-1)
- **Status**: PASS
- **Details**: `doc_idx` is now used in the description string at `pipeline.py:156`:
  `f"chunk {chunk_num}/{total_chunks} in document {doc_idx}/{num_files}"`. It is
  no longer a declared-but-unused parameter. No dead code remains in
  `_extract_with_progress`.

---

## Verdict

**PASS**

---

## Passing Requirements

All checks passed and no further action is required. F07 is marked COMPLETE.

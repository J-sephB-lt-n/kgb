# F08 — Testing & Documentation: plan-1.md

## Goal

Bring the testing and documentation of the KGB project to a complete, polished
state now that all pipeline stages (F01–F07) are implemented and passing.

Concretely, this means:

1. **Populate `tests/test_chunking.py`** with focused unit tests for the
   `chunk_text` function (currently an empty stub). Prior agents wrote chunking
   tests in `test_ingestion.py` (which also covers `read_file`), but
   `test_chunking.py` is an explicitly-named test file that should be
   substantive. The new tests must not duplicate any test that already exists
   in `test_ingestion.py`.

2. **Review and update `README.md`** to ensure it accurately reflects the
   current implementation: all CLI flags (including `--verbose`), the correct
   default for `--concurrency`, the Python version requirement, and the complete
   codebase layout (including `pipeline.py`).

3. **Verify the full test suite passes** (`uv run pytest tests/`) and that
   `uv run ty check src/kgb/` is clean after all changes.

---

## Files to Create or Modify

| File | Action |
|---|---|
| `tests/test_chunking.py` | **Populate** (currently empty) — add focused `chunk_text` unit tests |
| `README.md` | **Update** — fix outdated CLI usage block and codebase layout |

No source (`src/kgb/`) files need to change for this feature.

---

## Design Decisions

### D1 — Why populate `test_chunking.py` rather than leave it empty?

`dev_notes.md` (F03 test-writer notes) states "The empty `test_chunking.py`
stub was pre-scaffolded and can be left empty". However, the F08 feature
description explicitly requires "unit tests for chunking". The right resolution
is to populate the file with tests that are **genuinely additive** — covering
aspects of `chunk_text` not already in `test_ingestion.py` — while not
duplicating existing coverage. This satisfies the F08 spec without violating the
AGENTS.md rule against modifying existing tests.

### D2 — Do not duplicate `test_ingestion.py` coverage

`test_ingestion.py` (Groups 3–7) already has 23 tests directly covering
`chunk_text`. The new tests in `test_chunking.py` must cover **different**
behavioural scenarios: internal algorithm logic (the `_snap_to_boundary` helper,
boundary priority ordering), stress / combinatorial cases, and any edge cases
not covered in `test_ingestion.py`.

### D3 — `_snap_to_boundary` is a module-private function

`_snap_to_boundary` is defined in `kgb.ingestion.chunking` with a leading
underscore. It is accessible via `from kgb.ingestion.chunking import
_snap_to_boundary` but is not part of the public API. Directly testing it is
acceptable here because it encapsulates a non-trivial algorithm, and direct
unit tests give more precise feedback than testing it only through `chunk_text`.
The Code agent should import it with the leading underscore convention
understood.

### D4 — README `--verbose` flag gap

`README.md` line 86 mentions `--verbose` in the Architecture section as "DEBUG
via `--verbose` flag" but the CLI usage block (line 24–30) does not show the
flag. The CLI was fully implemented in F07 (`cli.py` line 82–88). The README
usage block should be updated to show `--verbose` as an optional flag so the
documentation matches the implementation.

### D5 — README Python version vs. PRD discrepancy

`README.md` states "Python 3.13+" but `PRD.md` says "Python 3.14" and
`pyproject.toml` says `requires-python = ">=3.13"`. The `pyproject.toml` is the
authoritative build artifact; `README.md` should align with it (`3.13+`). No
change is required for this discrepancy — `README.md` already matches
`pyproject.toml`.

### D6 — Click version pin

`pyproject.toml` pins `click>=8.1.0,<8.2` (changed from `>=8.3.1` in F07 due
to `CliRunner(mix_stderr=False)` removal in 8.2+). The README does not need to
document the exact click constraint — it only needs to reflect the user-visible
interface.

### D7 — `pipeline.py` already in README

The F07 test-writer agent updated `README.md` to include `pipeline.py` in the
codebase layout (confirmed by the F07 commit message). The README codebase
layout section already includes `pipeline.py` and `test_pipeline.py`. No change
is required here beyond verification.

---

## Tests to Write

All tests go into `tests/test_chunking.py`. They import directly from
`kgb.ingestion.chunking` (both the public `chunk_text` and the private
`_snap_to_boundary`).

### Group A — `_snap_to_boundary` unit tests (direct algorithm tests)

These test the private helper in isolation, without going through `chunk_text`.

| # | Behaviour |
|---|---|
| A1 | Paragraph boundary (`\n\n`) within window → snaps to just after `\n\n` |
| A2 | Sentence boundary (`. `) within window → snaps to just after `.` (space stays in next chunk) |
| A3 | Sentence boundary (`! `) within window → snaps to just after `!` |
| A4 | Sentence boundary (`? `) within window → snaps to just after `?` |
| A5 | Paragraph boundary takes priority over sentence boundary when both are present in window |
| A6 | Sentence boundary takes priority over whitespace boundary when both are present |
| A7 | Whitespace-only boundary in window → snaps to just after the whitespace |
| A8 | No boundary in window → returns original `end` (hard cut fallback) |
| A9 | `window=0` → always returns original `end` (no search possible) |
| A10 | Boundary exactly at `end - window` → still found (inclusive start of search) |

### Group B — `chunk_text` additional boundary behaviour

These test observable effects of boundary snapping through the public API,
covering cases not present in `test_ingestion.py`.

| # | Behaviour |
|---|---|
| B1 | When chunk_overlap > 200, boundary search window is capped at 200 (not the full overlap) |
| B2 | A text consisting entirely of `\n\n`-separated paragraphs: every chunk boundary falls at a paragraph break (offset invariant still holds) |
| B3 | Sentence-boundary snap: chunk text ends with `.` (not with the space after it) |
| B4 | With `chunk_overlap=0`, consecutive chunks are contiguous (no overlap, no gap): `chunks[i+1].char_start == chunks[i].char_end` |
| B5 | Chunk count is deterministic: calling `chunk_text` twice with the same arguments returns the same number of chunks |

### Group C — `chunk_text` input validation

| # | Behaviour |
|---|---|
| C1 | `chunk_size=1` with `chunk_overlap=0`: every character becomes its own chunk; `len(chunks) == len(text)` |
| C2 | `chunk_overlap=chunk_size - 1` (maximum valid overlap): does not raise, terminates, and the offset invariant holds |

### Group D — `chunk_text` `source_file` propagation (FilePath typing)

| # | Behaviour |
|---|---|
| D1 | `source_file` appears on every chunk even with multiple chunks |
| D2 | `source_file` is exactly the value passed in (not normalised or altered) |

> **Note**: Groups A–D collectively add ~18 tests. Together with the existing 23
> chunking tests in `test_ingestion.py` (Groups 3–7), this brings focused
> `chunk_text` coverage to ~41 tests without any duplication.

---

## README Changes

Update `README.md` — specifically the **Usage** section — to:

1. Add `--verbose` / `-v` flag to the example `kgb extract` invocation (as an
   optional flag in the usage block, clearly marked as optional with `[]`).
2. Verify the `--concurrency` default shown in the usage block matches the
   implementation (currently shows `5` in the README example which matches
   `cli.py` default of `5` — no change needed).
3. No other changes are required: `pipeline.py` is already listed in the
   codebase layout, `test_pipeline.py` is already listed in tests, and the
   Python version `3.13+` already matches `pyproject.toml`.

---

## Risks and Ambiguities

### R1 — Testing `_snap_to_boundary` as a private function

**Ambiguity**: Should a test file import and directly test a private helper
(`_snap_to_boundary`)?

**Interpretation A**: No — private functions should only be tested through the
public API. Tests in `test_ingestion.py` already cover boundary snapping
indirectly through `chunk_text`.

**Interpretation B**: Yes, when the private function encapsulates non-trivial
standalone logic that is hard to isolate through the public API. The boundary
priority ordering (paragraph > sentence > whitespace > hard cut) is best
verified with direct unit tests.

**Assumption**: Interpretation B. The boundary priority logic is a meaningful
algorithm with 4 priority levels and edge cases. Direct testing produces much
clearer feedback on failures than inferring it from `chunk_text` output. This
is acceptable per AGENTS.md (which prohibits deleting/modifying tests, not
importing private symbols).

### R2 — Overlap with `test_ingestion.py`

**Risk**: The Code agent might accidentally write tests in `test_chunking.py`
that duplicate existing tests in `test_ingestion.py`, reducing the signal-to-
noise ratio of the test suite.

**Mitigation**: The plan explicitly lists which test groups/behaviours are
covered in `test_ingestion.py` (Groups 3–7: basic chunking, overlap
correctness, boundary detection, edge cases, offset invariant). The new tests
in `test_chunking.py` must cover the **named groups above only** (A–D), which
are distinct from all existing tests.

### R3 — `test_chunking.py` is currently empty (0 bytes)

The file exists (it was pre-scaffolded) but has 0 content. The Code agent
should add a module docstring and the imports before writing the tests. This is
not a risk but should be noted to prevent confusion.

### R4 — README `--verbose` omission

The README usage block omits `--verbose`. This is a documentation gap
introduced in F07 (the CLI added the flag but did not update the usage block).
The fix is straightforward: add `[--verbose]` or `[-v]` to the example
invocation. The Code agent should do this in the same commit as the test
changes.

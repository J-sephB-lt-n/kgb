# Code Review: Normalization & Deduplication (Review 1)

## Summary

This review covers the F05 implementation of the `postprocessing` pipeline stage, comprising
`src/kgb/postprocessing/normalization.py`, `src/kgb/postprocessing/deduplication.py`, and
`src/kgb/postprocessing/__init__.py`. The implementation is clean, correct, and fully consistent
with the plan and the project's design principles. All 148 tests pass, `uv run ty check src/kgb/`
is clean, and the application CLI starts without errors. One trivial low-severity issue was
identified (an unused `import pytest` in `tests/test_normalization.py`) and fixed directly by the
reviewer before writing this document.

**Verdict: PASS**

## Test Suite Results

Command: `uv run pytest tests/ -v`

- **148 passed**, 0 failed, 0 errors
- Breakdown: 19 F01 (test_cli.py) + 20 F02 (test_models.py) + 31 F03 (test_ingestion.py) +
  33 F04 (test_extraction.py) + 16 F05-normalization (test_normalization.py) +
  29 F05-deduplication (test_deduplication.py)
- No regressions in any pre-existing tests.
- `uv run ty check src/kgb/` → `All checks passed!`

## Application Verification Results

The following were verified manually:

1. **Application starts without errors**: `uv run kgb --help` exits 0 and displays the expected
   `extract` subcommand listing.
2. **`kgb extract --help`** exits 0 and lists all expected options (--input, --output, --model,
   --entities, --relationships, --chunk-size, --chunk-overlap, --concurrency). No changes from
   the F04-reviewed state.
3. **Regression check**: Env-var validation, help output, and all 103 pre-F05 tests pass
   unchanged — no regressions introduced.
4. **F05 functionality via Python API**:
   - `normalize_text("  HELLO  WORLD  ")` → `'hello world'` ✓
   - `normalize_text("")` → `''` (no crash) ✓
   - NFC normalization: `normalize_text("e\u0301")` → `'é'` (same as `normalize_text("\u00e9")`) ✓
   - All public API imports from `kgb.postprocessing` resolve correctly ✓

The pipeline stage is not yet wired into the CLI (that is F07's responsibility), so end-to-end
CLI verification is out of scope for F05.

## Findings

### 1. Architecture

- **Severity**: N/A
- **Status**: PASS
- **Details**: All three files are placed exactly where the plan specifies —
  `src/kgb/postprocessing/normalization.py`, `src/kgb/postprocessing/deduplication.py`, and
  `src/kgb/postprocessing/__init__.py`. No cross-layer imports or misplaced logic. The
  `normalization.py` module imports only from `kgb.models` (correct domain types); the
  `deduplication.py` module imports only `Triple` from `kgb.models`. The `__init__.py` re-exports
  the full public API. Architecture is fully compliant.

### 2. Code Correctness

- **Severity**: N/A
- **Status**: PASS
- **Details**: The four normalization steps in `normalize_text` are applied in exactly the order
  specified in the plan (NFC → strip → collapse → lowercase). `normalize_triple` correctly
  normalizes `subject.name`, `object_entity.name`, and `predicate` while preserving
  `entity_type` (on both subject and object) and `provenance` unchanged. `normalize_triples`
  is a correct batch wrapper using a list comprehension. `deduplicate_triples` uses
  `(subject.name, predicate, object_entity.name)` as the key and retains the first occurrence
  using a `dict`-as-seen-set pattern. All cases described in the requirements are covered and
  verified by the test suite.

### 3. Code Pragmatism

- **Severity**: N/A
- **Status**: PASS
- **Details**: Both modules are concise and direct. `normalization.py` is 102 lines (including
  module docstring and blank lines). `deduplication.py` is 46 lines. No unnecessary abstraction
  layers. The `dict[tuple[str, str, str], None]` seen-set pattern in `deduplicate_triples` is
  a well-known Python idiom for order-preserving deduplication and is preferable to `set` because
  it avoids constructing a separate set. No over-engineering detected.

### 4. Conformist

- **Severity**: N/A
- **Status**: PASS
- **Details**: `NewType` constructors (`EntityName`, `RelationshipLabel`) are used consistently
  when building `Entity` and `Triple` instances, matching the F02 review guidance documented in
  `dev_notes.md`. Google-style docstrings are present on all functions. Type annotations are
  complete and use base collection types (`list[Triple]`, `dict[tuple[str, str, str], None]`)
  as required by AGENTS.md. Naming conventions and file organization are consistent with F03 and
  F04.

### 5. External Documentation

- **Severity**: N/A
- **Status**: PASS
- **Details**: The `README.md` describes `postprocessing/` as containing `normalization.py`
  (whitespace, case, Unicode NFC) and `deduplication.py` (exact deduplication) — both already
  existed as stubs when the README was written and the descriptions remain accurate after this
  implementation. No new documentation discrepancies were introduced.

### 6. Internal Documentation

- **Severity**: N/A
- **Status**: PASS
- **Details**: All three modules have meaningful top-level docstrings. The `normalization.py`
  module docstring lists the four normalization steps and explicitly documents the fail-fast
  behaviour for blank entity names. The `deduplication.py` module docstring includes a clear
  `.. important::` warning about the pre-normalization contract and shows the correct pipeline
  invocation pattern in code form. All three public functions (`normalize_text`,
  `normalize_triple`, `normalize_triples`, `deduplicate_triples`) have complete Args/Returns
  (and Raises where relevant) sections. No undocumented public interface.

### 7. Robustness

- **Severity**: N/A
- **Status**: PASS
- **Details**: Edge cases are all handled: empty list input (both functions return `[]`), empty
  string input to `normalize_text` returns `""` without raising. The fail-fast contract for
  blank entity names (when `normalize_text` would return `""` for a name, Pydantic validation
  raises) is correctly documented and deliberately not suppressed, consistent with AGENTS.md
  error-handling policy. The `re.sub(r"\s+", " ", text)` regex is safe on empty strings.

### 8. Logical Bugs

- **Severity**: N/A
- **Status**: PASS
- **Details**: The normalization step ordering was verified: NFC is applied before `strip()` so
  any NFC transformation that could introduce whitespace (very unlikely in practice but
  theoretically possible) is covered by the subsequent strip. `strip()` is applied before the
  `re.sub` collapse, so no edge case with a trailing space from a prior substitution can arise.
  Lowercase is applied last, which is correct since none of the earlier transformations are
  case-sensitive. The deduplication key uses `.name` attributes (strings) which are guaranteed
  non-empty by Pydantic validation, so the key is always a valid 3-tuple of non-empty strings.

### 9. Fragile Design

- **Severity**: N/A
- **Status**: PASS
- **Details**: Both modules are pure stateless functions with no shared mutable state. The
  separation between normalization and deduplication (caller responsibility) is well-documented
  and enforced by tests. No global state, no caches, no side effects. The `dict`-as-seen-set
  approach in `deduplicate_triples` has stable, predictable complexity (O(n) time, O(k) space
  where k is the number of unique keys).

### 10. Dead Code

- **Severity**: Low
- **Status**: PASS (fixed by reviewer)
- **Details**: `tests/test_normalization.py` imported `pytest` (line 14) but never referenced
  it — no `pytest.raises`, `pytest.mark`, or other `pytest.*` usage appears anywhere in the
  file. This unused import was removed directly by the reviewer. The `uv run pytest tests/ -q`
  run after the fix confirmed all 148 tests still pass.

### 11. Additional Observations

- **Severity**: Info
- **Status**: PASS
- **Details**: The `__init__.py` re-exports `normalize_text` in addition to `normalize_triple`,
  `normalize_triples`, and `deduplicate_triples`. While `normalize_text` is primarily a helper
  for the other functions, exposing it in the public API is reasonable (the plan notes it could
  be useful to F07 for normalizing `--entities` CLI input). No issue.

## Verdict

**PASS**

## Passing Requirements

All checks passed and no further action is required.

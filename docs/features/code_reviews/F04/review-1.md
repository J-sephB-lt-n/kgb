# Code Review: LLM Triple Extraction (Review 1)

## Summary

This is the first review of F04 (LLM Triple Extraction). Three new modules were implemented in `src/kgb/extraction/`: `schemas.py` (Pydantic models for structured LLM output), `prompts.py` (prompt template builder), and `extractor.py` (async extractor with concurrency control). The `__init__.py` was also updated with a package docstring and public re-exports. The implementation is correct, well-structured, fully documented, and consistent with the project's architecture and conventions. All 103 tests pass and `uv run ty check src/kgb/` is clean. Two low/info issues in `tests/test_extraction.py` (written by the test-writer agent) were fixed directly by the reviewer. The verdict is **PASS**.

## Test Suite Results

Command: `uv run pytest tests/`

- **103 passed, 0 failed** in 15.58s
- Breakdown: 19 F01 (`test_cli.py`) + 33 F04 (`test_extraction.py`) + 31 F03 (`test_ingestion.py`) + 20 F02 (`test_models.py`)
- No warnings, no errors.

## Application Verification Results

The following was verified manually:

1. **`uv run kgb --help`**: Exits 0. Output mentions `extract` subcommand. ✅
2. **`uv run kgb extract --help`**: Exits 0. All expected options listed (`--input`, `--output`, `--model`, `--entities`, `--relationships`, `--chunk-size`, `--chunk-overlap`, `--concurrency`). ✅
3. **`uv run kgb extract` (no args)**: Exits non-zero with `Error: Missing option '--input'.` ✅
4. **Missing env vars**: `OPENAI_API_KEY=""` causes immediate non-zero exit with `Error: Environment variable OPENAI_API_KEY is not set.` ✅
5. **Stub pipeline with valid env vars**: `OPENAI_API_KEY=fake OPENAI_BASE_URL=fake uv run kgb extract --input doc.txt --output out.json --model test-model` prints stub message and exits 0 (expected — full pipeline is F07). ✅
6. **Previously completed features (F01, F02, F03)**: All tests pass unchanged; CLI behaviour unaffected. ✅

F04-specific functionality (direct Python verification):

- `build_extraction_prompt(chunk_text, None, None)` returns two messages with correct roles and no constraint language. ✅
- `build_extraction_prompt(chunk_text, ('person', 'org'), ('works-at',))` injects constraint clauses (tuple input from click also works via truthiness check). ✅
- Semaphore is released on normal return and on exception (verified with `asyncio.Semaphore(1)` test). ✅

## Findings

### 1. Architecture

- **Severity**: Info
- **Status**: PASS
- **Details**: All three new modules are placed in `src/kgb/extraction/` as specified by the plan and the codebase layout in `README.md`. The separation between LLM output schema (`schemas.py`) and domain models (`models.py`) is correctly maintained. The extractor imports from `kgb.models` for domain types and from `kgb.extraction.schemas` for LLM types — no cross-layer contamination. The `__init__.py` exports match the plan's specified public surface (`extract_triples`, `LLMEntity`, `LLMTriple`, `LLMExtractionResult`).

### 2. Code Correctness

- **Severity**: Info
- **Status**: PASS
- **Details**: All requirements from the feature description and plan are met:
  - `schemas.py`: `LLMEntity`, `LLMTriple`, `LLMExtractionResult` are implemented exactly as specified.
  - `prompts.py`: `build_extraction_prompt` returns a `[system, user]` message pair. Entity-type and relationship-type constraints are injected only when non-empty/non-None. Empty list and `None` behave identically (both falsy). The user message content equals the chunk text exactly.
  - `extractor.py`: `extract_triples` acquires the semaphore before the API call (via `async with semaphore:`), uses `client.beta.chat.completions.parse()` with `response_format=LLMExtractionResult` and `temperature=0`, maps each `LLMTriple` to a domain `Triple` with `Provenance` derived from the input `Chunk`, and propagates exceptions uncaught.
  - All 33 F04 tests pass.

### 3. Code Pragmatism

- **Severity**: Info
- **Status**: PASS
- **Details**: The implementation is straightforward with no over-engineering. Each module has a single clear responsibility. The extractor function is a thin mapping layer with no unnecessary abstraction. The prompt builder uses a simple list-join approach rather than a templating library — appropriate for the complexity level.

### 4. Conformist

- **Severity**: Info
- **Status**: PASS
- **Details**: The new code follows established patterns throughout:
  - Pydantic `BaseModel` (without `frozen=True` — correct, as LLM schema models are transient parsing intermediaries, not immutable DTOs).
  - Google-style docstrings with `Attributes:`, `Args:`, `Returns:`, and `Raises:` sections.
  - `NewType` constructors (`EntityName(...)`, `RelationshipLabel(...)`, `FilePath(...)`) used consistently when constructing domain models in `extractor.py` (`extractor.py:96-103`), consistent with the F02 and F03 conventions.
  - `assert` statement with a descriptive message (`extractor.py:81-84`) per AGENTS.md guidelines.
  - No relative path logic, no platform-specific code.

### 5. External Documentation

- **Severity**: Info
- **Status**: PASS
- **Details**: The `README.md` codebase layout section already correctly lists `schemas.py`, `prompts.py`, and `extractor.py` with accurate descriptions. No README updates were needed and none were made. The `docs/PRD.md` and `docs/features/plans/F04/plan-1.md` are not contradicted by the implementation.

### 6. Internal Documentation

- **Severity**: Info
- **Status**: PASS
- **Details**: All three new modules have module-level docstrings explaining their purpose and relationship to other modules. All public functions and classes have Google-style docstrings. `schemas.py` documents the `Attributes:` of each model. `prompts.py` documents `Args:` and `Returns:` including the format of the returned list. `extractor.py` documents the `Args:`, `Returns:`, and `Raises:` sections. The design notes in the module docstrings (e.g. client injection, fail-fast policy) provide useful context for future maintainers. Type annotations are complete and correct throughout (`uv run ty check src/kgb/` passes cleanly).

### 7. Robustness

- **Severity**: Info
- **Status**: PASS
- **Details**: The implementation is robust for its intended scope:
  - Empty or `None` entity/relationship type constraints are handled via truthiness checks in `prompts.py:43,49`.
  - Tuple inputs from click (e.g. `('person', 'org')`) work correctly at runtime due to `str.join()` and truthiness semantics, even though the annotation says `list[str] | None`.
  - The `async with semaphore:` context manager in `extractor.py:72` ensures the semaphore is released even when an exception propagates — verified empirically.
  - The `assert parsed is not None` guard (`extractor.py:81`) catches the (theoretically possible) case where the OpenAI API returns an unparsed response, failing loudly rather than silently passing `None` to downstream code.
  - Empty `triples` list from LLM is a valid, expected case and returns `[]` correctly.

### 8. Logical Bugs

- **Severity**: Info
- **Status**: PASS
- **Details**: No logical bugs found. The mapping from `LLMTriple` to domain `Triple` is correct: subject name → `EntityName(llm_triple.subject.name)`, predicate → `RelationshipLabel(llm_triple.predicate)`, object → `EntityName(llm_triple.object.name)`, and provenance is constructed once and shared across all triples from the same chunk (correct, since they all originate from the same chunk). The `FilePath(chunk.source_file)` call in `extractor.py:88` is redundant (the value is already a `FilePath`) but harmless — `NewType` constructors are identity functions at runtime.

### 9. Fragile Design

- **Severity**: Info
- **Status**: PASS
- **Details**: No fragile patterns identified. The client injection pattern (rather than global state) makes the extractor testable and avoids shared mutable state. The semaphore ownership at the caller level is the correct design for flexibility. The separation of LLM schema from domain models avoids coupling that would be hard to unwind later.

### 10. Dead Code

- **Severity**: Low
- **Status**: PASS (fixed by reviewer)
- **Details**: `tests/test_extraction.py` (written by the test-writer agent) contained two issues that were fixed directly during review:
  1. `from __future__ import annotations` on line 13 — violates AGENTS.md rule ("Never use `from __future__ import annotations`"). Removed.
  2. `patch` imported from `unittest.mock` on line 16 — never used anywhere in the file. Removed.
  All 103 tests pass after the fix. No production code dead-code issues were found.

### 11. Type Annotation Precision (Additional Check)

- **Severity**: Info
- **Status**: PASS
- **Details**: The `entity_types` and `relationship_types` parameters in `build_extraction_prompt` (`prompts.py:12-13`) and `extract_triples` (`extractor.py:38-39`) are annotated as `list[str] | None`. At runtime, these also correctly handle `tuple[str, ...]` (which click produces for `nargs=-1` arguments). The annotation is slightly narrower than the actual accepted input. This is a known and documented trade-off (see plan Ambiguity 3 and `dev_notes.md`). A `Sequence[str] | None` annotation would be more accurate, but this is a minor style point with no practical impact since `uv run ty check` is clean (it doesn't see tuple inputs here) and the F07 wiring agent's document already acknowledges both `()` and `None` are valid inputs.

## Verdict

**PASS**

## Passing Requirements

All checks passed and no further action is required.

# Code Review: Core Domain Models (Review 1)

## Summary

Reviewed the F02 implementation (Core Domain Models) against the feature description in `features_list.json` and the plan at `docs/features/plans/F02/plan-1.md`. The implementation in `src/kgb/models.py` is clean, correct, and well-documented. All 39 tests pass (19 F01 + 20 F02). The four domain models (`Provenance`, `Entity`, `Triple`, `Chunk`) are implemented exactly as specified: correct field names, correct validation semantics, `frozen=True` immutability, and `NewType` aliases applied throughout. The review agent performed minor cleanup on `tests/test_models.py` (removed a stale docstring line and unused `type: ignore` comments). The only remaining notable issue is a systemic `ty` type-checking pattern where `NewType`-annotated fields in the models require callers to use explicit `NewType` constructors (e.g. `FilePath("doc.txt")`) — downstream test code passes plain `str` literals, producing 19 `invalid-argument-type` diagnostics from `ty`. This is a low-severity, known tradeoff of `NewType` with Pydantic and does not affect runtime correctness. **Verdict: PASS.**

---

## Test Suite Results

Command: `uv run pytest tests/ -v`

```
============================= test session starts ==============================
platform linux -- Python 3.14.3, pytest-9.0.2, pluggy-1.6.0
asyncio: mode=Mode.STRICT

tests/test_cli.py::test_help_exits_zero PASSED
tests/test_cli.py::test_help_output_mentions_extract PASSED
tests/test_cli.py::test_extract_help_exits_zero PASSED
tests/test_cli.py::test_extract_help_contains_option[--input] PASSED
tests/test_cli.py::test_extract_help_contains_option[--output] PASSED
tests/test_cli.py::test_extract_help_contains_option[--model] PASSED
tests/test_cli.py::test_extract_help_contains_option[--entities] PASSED
tests/test_cli.py::test_extract_help_contains_option[--relationships] PASSED
tests/test_cli.py::test_extract_help_contains_option[--chunk-size] PASSED
tests/test_cli.py::test_extract_help_contains_option[--chunk-overlap] PASSED
tests/test_cli.py::test_extract_help_contains_option[--concurrency] PASSED
tests/test_cli.py::test_extract_missing_openai_api_key_gives_nonzero_exit PASSED
tests/test_cli.py::test_extract_missing_openai_api_key_mentions_key_name PASSED
tests/test_cli.py::test_extract_missing_openai_base_url_gives_nonzero_exit PASSED
tests/test_cli.py::test_extract_missing_openai_base_url_mentions_key_name PASSED
tests/test_cli.py::test_extract_default_chunk_size PASSED
tests/test_cli.py::test_extract_default_chunk_overlap PASSED
tests/test_cli.py::test_extract_default_concurrency PASSED
tests/test_cli.py::test_extract_explicit_defaults_do_not_cause_parse_error PASSED
tests/test_models.py::test_provenance_valid_instantiation PASSED
tests/test_models.py::test_provenance_chunk_end_must_be_greater_than_chunk_start PASSED
tests/test_models.py::test_provenance_chunk_start_must_be_non_negative PASSED
tests/test_models.py::test_provenance_equal_chunk_start_and_end_is_invalid PASSED
tests/test_models.py::test_entity_with_name_only PASSED
tests/test_models.py::test_entity_with_name_and_type PASSED
tests/test_models.py::test_entity_empty_name_raises_validation_error PASSED
tests/test_models.py::test_triple_valid_instantiation PASSED
tests/test_models.py::test_triple_empty_predicate_raises_validation_error PASSED
tests/test_models.py::test_triple_field_accessors_return_correct_values PASSED
tests/test_models.py::test_chunk_valid_instantiation PASSED
tests/test_models.py::test_chunk_char_end_must_be_greater_than_char_start PASSED
tests/test_models.py::test_chunk_char_start_must_be_non_negative PASSED
tests/test_models.py::test_chunk_empty_text_raises_validation_error PASSED
tests/test_models.py::test_provenance_is_immutable PASSED
tests/test_models.py::test_entity_is_immutable PASSED
tests/test_models.py::test_triple_is_immutable PASSED
tests/test_models.py::test_chunk_is_immutable PASSED
tests/test_models.py::test_triple_model_dump_returns_expected_dict_structure PASSED
tests/test_models.py::test_triple_model_validate_from_model_dump_reconstructs_original PASSED

============================== 39 passed in 1.93s ==============================
```

**Result: 39 passed, 0 failed.**

Type checker (`uv run ty check src/kgb/`): **All checks passed.** (Production source only; test files have pre-existing and NewType-related issues discussed in findings below.)

---

## Application Verification Results

All verification performed using `uv run kgb`.

| Test | Command | Expected | Result |
|---|---|---|---|
| `kgb --help` | `uv run kgb --help` | Exit 0, output contains "extract" | PASS |
| `kgb extract --help` | `uv run kgb extract --help` | Exit 0, all options listed | PASS |
| Regression: env var validation | `OPENAI_API_KEY="" OPENAI_BASE_URL="" uv run kgb extract --input README.md --output /tmp/out.json --model gpt-4o` | Non-zero exit, error message | PASS |
| Stub pipeline (F01 regression) | `OPENAI_API_KEY="dummy" OPENAI_BASE_URL="http://localhost" uv run kgb extract --input README.md --output /tmp/out.json --model gpt-4o` | Exit 0, stub message | PASS |

F02 adds no CLI-visible behavior (it is a pure library module). The existing F01 functionality is fully unaffected. The `src/kgb/models.py` file is importable and the four domain models instantiate correctly at the Python REPL:

```
$ uv run python3 -c "
from kgb.models import Chunk, Entity, Provenance, Triple, EntityName, RelationshipLabel, FilePath
p = Provenance(source_file=FilePath('doc.txt'), chunk_start=0, chunk_end=100)
e = Entity(name=EntityName('Alice'), entity_type='person')
t = Triple(subject=e, predicate=RelationshipLabel('knows'), object_entity=Entity(name=EntityName('Bob')), provenance=p)
print(t.model_dump())
"
# Output: {'subject': {'name': 'Alice', 'entity_type': 'person'}, 'predicate': 'knows',
#          'object_entity': {'name': 'Bob', 'entity_type': None},
#          'provenance': {'source_file': 'doc.txt', 'chunk_start': 0, 'chunk_end': 100}}
```

---

## Findings

### 1. Architecture

- **Severity**: Info
- **Status**: PASS
- **Details**: `src/kgb/models.py` is the correct location per the plan and README architecture documentation. All four domain models live in a single file, correctly avoiding potential circular imports between subpackages. No other files were created or modified outside the specified scope.

### 2. Code Correctness

- **Severity**: Info
- **Status**: PASS
- **Details**: All requirements from the feature description and plan are met:
  - `Provenance` (line 31): `source_file: FilePath`, `chunk_start: int`, `chunk_end: int`; `@model_validator` enforces `chunk_start >= 0` and `chunk_end > chunk_start`.
  - `Entity` (line 61): `name: EntityName` (non-empty via `@field_validator`), `entity_type: str | None = None`.
  - `Triple` (line 83): `subject: Entity`, `predicate: RelationshipLabel` (non-empty via `@field_validator`), `object_entity: Entity`, `provenance: Provenance`.
  - `Chunk` (line 109): `text: str` (non-empty via `@field_validator`), `source_file: FilePath`, `char_start: int`, `char_end: int`; `@model_validator` enforces `char_start >= 0` and `char_end > char_start`.
  - All 20 F02 tests pass, covering the full test matrix from the plan.

### 3. Code Pragmatism

- **Severity**: Info
- **Status**: PASS
- **Details**: The implementation is 146 lines and uses only what is needed. Validation logic is minimal, direct, and uses Pydantic's idiomatic `@model_validator` / `@field_validator` decorators. No unnecessary abstractions. The `frozen=True` config is applied consistently and correctly for immutable DTOs.

### 4. Conformity

- **Severity**: Info
- **Status**: PASS
- **Details**: Code style is consistent with `cli.py` (F01): Google-style docstrings with `Attributes:` sections, imports at module top, private method names prefixed with `_`, `ConfigDict(frozen=True)` as module-level pattern. The `NewType` aliases follow the AGENTS.md directive. No deviations from project conventions.

### 5. External Documentation

- **Severity**: Info
- **Status**: PASS
- **Details**: `README.md` already accurately describes `models.py` as "Core Pydantic domain models (Chunk, Triple, Provenance, etc.)" in the codebase layout. The four models implemented match this description. No documentation changes were needed.

### 6. Internal Documentation

- **Severity**: Info
- **Status**: PASS
- **Details**: The module-level docstring explains the centralisation rationale. Each model class has a complete Google-style docstring with an `Attributes:` section describing every field. Each validator method has a one-line docstring. The three `NewType` aliases have inline docstrings. The section separator comments ("`# Semantic type aliases`", "`# Domain models`") aid readability. Type annotations are complete on all functions.

### 7. Robustness

- **Severity**: Info
- **Status**: PASS
- **Details**: All boundary cases are validated:
  - Negative `chunk_start` / `char_start` → `ValueError` via `@model_validator`.
  - `chunk_end == chunk_start` (empty range) → rejected (uses strict `>` comparison).
  - `chunk_end < chunk_start` → rejected.
  - Empty `name` string → rejected via `@field_validator`.
  - Empty `predicate` string → rejected via `@field_validator`.
  - Empty `text` string → rejected via `@field_validator`.
  - `entity_type` is `str | None` with `None` default — correct handling of optional field.

### 8. Logical Bugs

- **Severity**: Info
- **Status**: PASS
- **Details**: No logical bugs found. The `@model_validator(mode="after")` runs after field assignment, ensuring `self.chunk_start` and `self.chunk_end` are already int-validated when the range check runs. The `@field_validator` on `name` and `predicate` uses `not value` which correctly catches both `""` and any falsy string. Pydantic will reject non-string inputs for `str`-annotated fields before the validators run.

### 9. Fragile Design — NewType caller friction

- **Severity**: Low
- **Status**: PASS (noted for downstream agents)
- **Details**: Using `NewType` for `FilePath`, `EntityName`, and `RelationshipLabel` is correct per AGENTS.md, but it creates a type-checker friction point for callers: passing a plain `str` literal where a `NewType(str)` is expected produces an `invalid-argument-type` diagnostic from `ty`. At runtime Pydantic coerces successfully, so tests and application code work, but `uv run ty check tests/` reports 19 such errors in `tests/test_models.py` (all introduced by the F02 test-writer passing bare string literals instead of `FilePath("…")`, `EntityName("…")`, etc.). The pattern is correct and the same limitation exists in any project using `NewType` with Pydantic. Future agents writing code that constructs these models should use the explicit `NewType` constructors to keep `ty` clean.

### 10. Dead Code

- **Severity**: Info (fixed by reviewer)
- **Status**: PASS (after cleanup)
- **Details**: `tests/test_models.py` contained a stale docstring phrase "All tests are in the red phase — they describe behaviour that has not yet been implemented by the Code agent." This was written by the test-writer agent and is no longer accurate post-implementation. Removed by the reviewer. Two unused `# type: ignore[misc]` comments (`prov.chunk_start = 999` and `chunk.text = "Modified"`) were also removed — `ty` no longer flags those assignment attempts as errors on their own. The remaining two `# type: ignore[misc]` comments (`entity.name = "Eve"` and `triple.predicate = "hates"`) are still needed since `ty` does flag those specific `NewType` assignments.

### 11. Type-Checker Accuracy (commit message claim)

- **Severity**: Low
- **Status**: PASS (production code; acknowledged limitation in tests)
- **Details**: The Code agent's commit message states "uv run ty check: all checks passed." Running `uv run ty check src/kgb/` does indeed pass with no errors. However, `uv run ty check tests/` (which the commit message implies was checked) produces 27 errors: 8 pre-existing from F01's `test_cli.py` (noted in the F01 review) and 19 new `invalid-argument-type` errors in `test_models.py` (see finding 9 above). The commit message overstates the ty result. This is a low-severity documentation inaccuracy; the production code quality is unaffected.

---

## Verdict

**PASS**

## Passing Requirements

All checks passed. No further action is required for F02. The feature is marked `COMPLETE`.

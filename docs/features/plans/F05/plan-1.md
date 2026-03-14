# F05 — Normalization & Deduplication: Implementation Plan

## Goal

Implement the postprocessing pipeline stage that transforms raw extracted triples
into a clean, consistent set suitable for graph construction. This involves two
passes:

1. **Normalization** (`normalization.py`): Apply rule-based text transformations to
   every `Triple`'s entity names and predicate labels to produce a canonical form.
2. **Deduplication** (`deduplication.py`): Remove triples that are identical after
   normalization, keeping one representative triple (with its provenance).

Both modules live in `src/kgb/postprocessing/` and together form the bridge between
the raw output of F04 (LLM extraction) and the input to F06 (graph construction).

## Files to Create or Modify

| File | Action | Description |
|---|---|---|
| `src/kgb/postprocessing/normalization.py` | **Create** (currently empty stub) | `normalize_triple()` + `normalize_text()` helpers |
| `src/kgb/postprocessing/deduplication.py` | **Create** (currently empty stub) | `deduplicate_triples()` function |
| `src/kgb/postprocessing/__init__.py` | **Create** (currently empty stub) | Package docstring and public re-exports |
| `tests/test_normalization.py` | Exists (empty stub) — written by Test-Writer agent | Unit tests for normalization |
| `tests/test_deduplication.py` | Exists (empty stub) — written by Test-Writer agent | Unit tests for deduplication |

No other files need modification. The `models.py` types (`Triple`, `Entity`,
`Provenance`, `EntityName`, `RelationshipLabel`) are already defined and are the
correct types to use throughout.

## Design Decisions

### 1. `normalize_triple()` returns a new `Triple` with normalized fields

`Triple` is a frozen Pydantic model (immutable DTO). Normalization must produce a
**new** `Triple` instance with normalized entity names and predicate. The provenance
is **preserved unchanged** — it references the original source location regardless
of how the text is normalized.

This is the only viable approach given `frozen=True` on all domain models. Creating
a new instance is cheap and keeps the data flow purely functional (no mutations).

### 2. Normalization is applied to entity names and the predicate only

Fields normalized:
- `Triple.subject.name` (via `EntityName`)
- `Triple.object_entity.name` (via `EntityName`)
- `Triple.predicate` (via `RelationshipLabel`)
- `Triple.subject.entity_type` — **not normalized** (preserved as-is from the user's
  `--entities` CLI input; normalizing it would diverge from what the user typed)
- `Triple.object_entity.entity_type` — **not normalized** (same reason)
- `Triple.provenance` — **not normalized** (source offsets, not user-facing text)

### 3. Normalization steps (applied in this order)

Per PRD FR-5:

1. **Unicode NFC**: `unicodedata.normalize("NFC", text)` — canonicalizes multi-codepoint
   sequences (e.g. `é` as `e` + combining accent → single codepoint `é`).
2. **Strip leading/trailing whitespace**: `text.strip()`
3. **Collapse internal whitespace**: `re.sub(r'\s+', ' ', text)` — multiple spaces/
   tabs/newlines become a single space.
4. **Lowercase**: `text.lower()` — produces a single canonical case.

Steps are applied in the order above to avoid interactions (e.g. stripping before
collapsing ensures no edge cases with trailing newlines).

### 4. `normalize_text()` is a pure helper function

A standalone `normalize_text(text: str) -> str` function applies the four steps
above. `normalize_triple()` delegates to it. This decomposition makes `normalize_text`
independently testable and reusable (e.g. F07 could normalize user-supplied
`--entities` input before passing it to the extractor).

### 5. Deduplication key is `(subject.name, predicate, object_entity.name)`

Two triples are considered duplicates if and only if their normalized
`(subject.name, predicate, object_entity.name)` tuple is identical. Entity types
and provenance are **not** part of the key.

Rationale:
- Entity type may differ between two otherwise-identical triples (e.g. one LLM call
  labelled the subject as "person", another as "individual") — these should still
  be deduplicated.
- Provenance always differs (different chunks) — including it would prevent dedup.
- This matches the PRD FR-5 "exact deduplication of normalized triples" requirement.

### 6. Which triple is kept when deduplicating?

The **first occurrence** is kept. Input order is preserved (stable deduplication).
This is deterministic and simple to reason about.

The returned list maintains the relative order of the first occurrences from the
input list. This is an implementation of `dict.fromkeys`-style dedup using the
normalized key as the dict key.

### 7. `deduplicate_triples()` takes and returns `list[Triple]`

The input triples are assumed to have **already been normalized** (i.e. callers
should call `normalize_triples()` / `normalize_triple()` first, then
`deduplicate_triples()`). This separation of concerns makes each function simpler
and independently testable.

The wiring in F07 will call: `normalize → deduplicate`.

### 8. Batch normalization helper `normalize_triples()`

A `normalize_triples(triples: list[Triple]) -> list[Triple]` convenience function
applies `normalize_triple()` to every element. This is the function F07 will call.
It avoids callers needing to write a list comprehension.

### 9. Duplicate count reporting

`deduplicate_triples()` returns only the deduplicated list. The caller (F07) can
compute `duplicates_removed = len(input) - len(output)` for the summary line.
There is no need to return a count from `deduplicate_triples()` itself — keeping
the return type simple (`list[Triple]`) makes it easier to test and chain.

## Tests to Write

The Test-Writer agent should write tests in `tests/test_normalization.py` and
`tests/test_deduplication.py`. All tests should import from the public API:
`from kgb.postprocessing.normalization import normalize_text, normalize_triple, normalize_triples`
and `from kgb.postprocessing.deduplication import deduplicate_triples`.

### Group 1: `normalize_text()` — basic transformations

- Lowercase: `"Alice"` → `"alice"`, `"BOB SMITH"` → `"bob smith"`
- Strip: `"  alice  "` → `"alice"`, `"\talice\n"` → `"alice"`
- Collapse internal whitespace: `"alice  bob"` → `"alice bob"`, `"alice\t\ncharlie"` → `"alice charlie"`
- Unicode NFC: a composed `é` (pre-composed) and a decomposed `é` (e + combining accent) should normalize to the same string
- Idempotency: `normalize_text(normalize_text(x)) == normalize_text(x)` for several inputs
- Empty string: `normalize_text("")` → `""` (no crash)

### Group 2: `normalize_triple()` — field-level normalization

- Subject name is lowercased and stripped
- Object entity name is lowercased and stripped
- Predicate is lowercased and stripped
- Provenance is preserved unchanged (same `source_file`, `chunk_start`, `chunk_end`)
- Entity types are preserved unchanged (not lowercased or stripped)
- Return type is `Triple` (not a mutation of input)

### Group 3: `normalize_triples()` — batch normalization

- Empty input → empty output
- Single triple → single normalized triple
- Multiple triples → all normalized, order preserved

### Group 4: `deduplicate_triples()` — basic deduplication

- Empty input → empty output
- No duplicates → same list returned (order preserved)
- Single duplicate pair → one triple returned (the first occurrence)
- Multiple duplicates → each unique key appears exactly once

### Group 5: `deduplicate_triples()` — key equality semantics

- Two triples with same `(subject.name, predicate, object_entity.name)` but different
  entity types are considered duplicates → only the first is kept
- Two triples with same `(subject.name, predicate, object_entity.name)` but different
  provenance (different source files or offsets) are considered duplicates → only
  the first is kept
- Two triples with different `predicate` but same subject/object are NOT duplicates
- Two triples with same `predicate` and `subject` but different `object` are NOT duplicates

### Group 6: `deduplicate_triples()` — ordering and stability

- The output list is a subsequence of the input list (preserves relative order)
- First occurrence is always the one retained, not the last

### Group 7: Normalization-then-deduplication integration

- Two triples that differ only in case (e.g. `"Alice"` vs `"alice"` as subject name)
  should be considered duplicates after normalization + deduplication
- Two triples that differ only in whitespace (e.g. `"  alice  "` vs `"alice"`)
  should be considered duplicates after normalization + deduplication
- Verify count: `len(normalize_triples(raw)) - len(deduplicate_triples(normalize_triples(raw))) == expected_removed`

## Risks and Ambiguities

### Ambiguity 1: Should `normalize_triple()` produce a new `Triple` or mutate in place?

All domain models use `frozen=True`. Mutation is impossible without reconstructing.
**Resolution**: Always return a new `Triple` instance. This is the only option.

### Ambiguity 2: Should entity types be normalized?

The PRD FR-5 says to normalize "entity names and relationship labels". Entity types
come from the user's `--entities` CLI input and are passed through verbatim to the
prompt and then to the LLM response. The LLM echoes back whatever entity type it
assigns.

**Two interpretations**:
a) Normalize entity types too (lowercase/strip) for consistency.
b) Leave entity types as-is (they are user-provided labels, not knowledge graph content).

**Resolution**: Leave entity types un-normalized. They are metadata labels assigned
by the LLM based on user input, not the knowledge content being normalized. Lowercasing
them could silently diverge from what the user typed in the CLI (e.g. user typed
`Person`, graph shows `person`). F07 can normalize them at the CLI boundary if desired.

### Ambiguity 3: What happens if `normalize_text()` returns an empty string?

If an entity name or predicate normalizes to `""` (e.g. input was `"   "`), constructing
a `Triple` will raise a `ValidationError` because `Entity.name` and `Triple.predicate`
reject empty strings.

**Resolution**: This is a fail-fast behaviour, consistent with project conventions
(AGENTS.md: "Unexpected program behaviour must raise an exception"). The upstream
LLM should not produce blank entity names, but if it does, the crash is the correct
outcome. No special handling is needed in `normalize_triple()`. Document this in the
module docstring.

### Ambiguity 4: Should `deduplicate_triples()` assume pre-normalized input?

If callers pass un-normalized triples, two triples with `"Alice"` and `"alice"` as
subject names would not be considered duplicates (key mismatch), producing incorrect
results.

**Resolution**: `deduplicate_triples()` documents that it expects pre-normalized
input. It does not normalize internally — that is the caller's responsibility. The
F07 pipeline wiring must call `normalize_triples()` before `deduplicate_triples()`.
This keeps both functions pure and independently testable.

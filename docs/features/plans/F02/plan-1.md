# F02 — Core Domain Models: Implementation Plan

## Goal

Define the canonical Pydantic domain models in `src/kgb/models.py` that serve as the shared data contract across the entire KGB pipeline:

- `ingestion` produces `Chunk` objects
- `extraction` receives `Chunk` objects and produces `Triple` objects (with `Provenance`)
- `postprocessing` consumes and emits `Triple` objects
- `output` consumes `Triple` objects to build the graph

All downstream features (F03–F07) depend on these models being stable, well-typed, and accurately representing the domain described in the PRD.

---

## Files to Create or Modify

| Path | Action |
|---|---|
| `src/kgb/models.py` | **Create** — all domain models live here |
| `tests/test_models.py` | **Create** — unit tests for model instantiation and validation |

No other files require modification. All other modules (`reader.py`, `chunking.py`, etc.) are currently empty stubs and will be filled in by later features.

---

## Design Decisions

### 1. Single `models.py` for all domain models

All domain models live in one file (`src/kgb/models.py`). This avoids circular imports between subpackages: `extraction` needs `Chunk` and `Triple`; `postprocessing` needs `Triple`; `output` needs `Triple`. A single models file is the simplest architecture for a project of this scale and is the pattern already established by the scaffolding (the file exists and is referenced in the README).

### 2. Pydantic `BaseModel` for all domain objects

The PRD mandates Pydantic for structured output (`chat.completions.parse()`). Consistent use of Pydantic for all models means uniform validation, easy serialization, and good interoperability with OpenAI's library. Pydantic v2 is already installed (`pydantic>=2.12.5`).

### 3. `NewType` for semantic type aliases

Per the AGENTS.md guidelines, use `typing.NewType` where it makes complex annotations self-documenting. Examples:
- `EntityName = NewType("EntityName", str)` — a normalized entity name string
- `RelationshipLabel = NewType("RelationshipLabel", str)` — a normalized predicate string
- `FilePath = NewType("FilePath", str)` — an absolute or relative file path string

This makes function signatures like `dict[EntityName, list[Triple]]` self-documenting without changing runtime behavior.

### 4. `Provenance` as a nested model on `Triple`

The PRD specifies that every triple carries `source_file`, `chunk_start`, and `chunk_end`. Encapsulating these in a `Provenance` model:
- Keeps `Triple` clean
- Makes provenance independently reusable
- Maps directly to the `provenance` key in the JSON output schema (FR-7)

### 5. `Entity` model

The PRD describes entities as having a name and an optional type (e.g. "person", "organization"). A dedicated `Entity` model (rather than a bare string) allows downstream code to distinguish typed vs. untyped extractions and to attach metadata if needed. This is the cleaner design even if current code only uses the name field.

### 6. `Chunk` model

`Chunk` represents a single slice of a source document. It carries:
- `text`: the chunk's text content
- `source_file`: path to the originating file
- `char_start` / `char_end`: character offsets (integer) into the original file

These offsets are required to populate `Provenance` on extracted triples.

### 7. `Triple` model

`Triple` represents a single extracted (subject, predicate, object) relationship. It carries:
- `subject`: `Entity`
- `predicate`: `RelationshipLabel`
- `object_entity`: `Entity` (cannot name it `object` — that's a Python builtin)
- `provenance`: `Provenance`

### 8. `model_config` with `frozen=True` for immutability

All domain models should be immutable (`frozen=True` in Pydantic v2). Domain models are data-transfer objects; they should not be mutated after construction. This makes them safe to use as dict keys or in sets after normalization.

**Exception:** If frozen models cause friction in testing or downstream usage, the Code agent may relax this to `frozen=False` on a per-model basis, but should document why.

---

## Tests to Write

The tests live in `tests/test_models.py`. They must exercise **expected behaviours**, not implementation details.

### Group 1: `Provenance` instantiation and validation

- A `Provenance` can be instantiated with valid `source_file` (str), `chunk_start` (int), and `chunk_end` (int).
- `chunk_end` must be greater than `chunk_start` — a `ValidationError` is raised otherwise.
- `chunk_start` must be non-negative — a `ValidationError` is raised if negative.
- A `Provenance` with `chunk_start == chunk_end` is invalid (empty range).

### Group 2: `Entity` instantiation and validation

- An `Entity` with only `name` set can be instantiated (entity type is optional).
- An `Entity` with both `name` and `entity_type` can be instantiated.
- An `Entity` with an empty `name` raises a `ValidationError`.

### Group 3: `Triple` instantiation and validation

- A `Triple` can be instantiated from two `Entity` instances, a predicate string, and a `Provenance`.
- A `Triple` with an empty predicate raises a `ValidationError`.
- Accessing `.subject`, `.predicate`, `.object_entity`, and `.provenance` returns the correct values.

### Group 4: `Chunk` instantiation and validation

- A `Chunk` can be instantiated with `text`, `source_file`, `char_start`, and `char_end`.
- `char_end` must be greater than `char_start` — a `ValidationError` is raised otherwise.
- `char_start` must be non-negative — a `ValidationError` is raised if negative.
- An empty `text` string raises a `ValidationError` (a zero-length chunk is meaningless).

### Group 5: Immutability

- Attempting to mutate a field on any frozen model raises an error (e.g. assigning to `provenance.chunk_start` raises `ValidationError` or `TypeError`).

### Group 6: Serialisation round-trip

- `model.model_dump()` on a `Triple` (with nested `Entity` and `Provenance`) returns the expected plain-dict structure.
- `Triple.model_validate(triple.model_dump())` reconstructs the original object correctly.

---

## Risks and Ambiguities

### Ambiguity 1: `entity_type` field — optional vs. constrained enum

The PRD says entities have "an entity type if entity types are specified". This could mean:
- (a) `entity_type` is always `str | None` (unconstrained, caller passes whatever the user typed)
- (b) `entity_type` is a validated enum derived from `--entities` CLI args at runtime

**Assumption:** Option (a). The domain model stores entity types as plain `str | None`. The CLI layer passes user-provided strings through without validation against a fixed set. This is simpler, avoids tight coupling between models and CLI, and doesn't introduce a runtime-constructed enum into the domain layer.

### Ambiguity 2: `predicate` field — `RelationshipLabel` NewType vs. bare `str`

Two interpretations:
- (a) Use `RelationshipLabel = NewType("RelationshipLabel", str)` throughout
- (b) Just use `str` directly in `Triple`, keeping model simple

**Assumption:** Use `NewType` aliases per AGENTS.md guidance, but only where they genuinely add clarity. `RelationshipLabel` and `EntityName` are used in multiple places and are semantically distinct from arbitrary strings, so they are worth the minor overhead. The Code agent should apply them consistently.

### Ambiguity 3: Validation strictness for `Provenance.chunk_end > chunk_start`

Should this be a hard Pydantic validator, or just a convention? 

**Assumption:** Enforce with a Pydantic `@model_validator` (or `@field_validator`). Incorrect provenance would silently corrupt the output. Fail-fast is the project's error-handling philosophy (NFR-2).

### Ambiguity 4: `Triple.object_entity` field name

`object` is a Python builtin. Options: `object_entity`, `obj`, `target`.

**Assumption:** Use `object_entity` — it is unambiguous, self-documenting, and consistent with the domain term "entity". The JSON serialisation key can be aliased to `"object"` using `Field(alias="object")` if desired for output compatibility. Whether to use this alias is left to the Code agent's discretion; either choice is fine as long as it's documented.

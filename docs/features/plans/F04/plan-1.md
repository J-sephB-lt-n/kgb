# F04 — LLM Triple Extraction: Implementation Plan

## Goal

Implement the LLM-based triple extraction layer of the KGB pipeline. Given a `Chunk`
(produced by F03), the extractor calls an OpenAI-compatible `chat.completions.parse()`
endpoint with a structured Pydantic schema and returns a list of `Triple` domain objects
(defined in F02's `models.py`). The extractor supports optional entity-type and
relationship-type constraints supplied by the user via CLI flags.

This feature implements three empty files already scaffolded by F01:
- `src/kgb/extraction/schemas.py`
- `src/kgb/extraction/prompts.py`
- `src/kgb/extraction/extractor.py`

## Files to Create or Modify

| File | Action | Purpose |
|---|---|---|
| `src/kgb/extraction/schemas.py` | Implement | Pydantic models for structured LLM output |
| `src/kgb/extraction/prompts.py` | Implement | Prompt template builder functions |
| `src/kgb/extraction/extractor.py` | Implement | Async LLM client with concurrency control |
| `src/kgb/extraction/__init__.py` | Modify | Package docstring + public re-exports |
| `tests/test_extraction.py` | Implement | Tests (written by Test-Writer agent) |

No changes to `src/kgb/models.py` (F02), `src/kgb/ingestion/` (F03), or `pyproject.toml`
are expected — all required dependencies (`openai`, `pydantic`) are already declared.

## Design Decisions

### 1. Separation of LLM output schema from domain models

The LLM returns raw text-extracted entities and predicates that have not yet been
normalized. The structured output schema (`schemas.py`) is therefore a _separate_ set of
Pydantic models from the domain layer (`models.py`). The extractor maps from LLM schema
types → domain `Triple` objects (attaching `Provenance` from the input `Chunk`).

This keeps the domain layer clean and prevents LLM-specific field names (e.g. `"object"`)
from leaking into the rest of the pipeline.

### 2. LLM output schema design (`schemas.py`)

Two models are needed:

```python
class LLMEntity(BaseModel):
    name: str
    entity_type: str | None = None

class LLMTriple(BaseModel):
    subject: LLMEntity
    predicate: str
    object: LLMEntity   # "object" is acceptable here (LLM schema, not domain model)

class LLMExtractionResult(BaseModel):
    triples: list[LLMTriple]
```

`LLMExtractionResult` is the top-level model passed to `chat.completions.parse()` as the
`response_format`. An empty `triples` list is a valid, expected response when no triples
are found in the chunk.

### 3. Prompt design (`prompts.py`)

A single function `build_extraction_prompt` builds a system+user message pair:

```python
def build_extraction_prompt(
    chunk_text: str,
    entity_types: list[str] | None,
    relationship_types: list[str] | None,
) -> list[dict[str, str]]:   # returns [{"role": "system", ...}, {"role": "user", ...}]
```

- The **system message** instructs the LLM to extract knowledge graph triples from text,
  then conditionally adds entity/relationship constraints when the respective lists are
  non-empty/non-None.
- The **user message** contains only the chunk text.
- `None` or `[]` for `entity_types` / `relationship_types` means unconstrained — the
  prompt omits the constraint clause entirely.
- Temperature is hardcoded to `0` (as per FR-4 in the PRD). This is set in the extractor,
  not in the prompt.

### 4. Async extractor with concurrency control (`extractor.py`)

```python
async def extract_triples(
    chunk: Chunk,
    client: openai.AsyncOpenAI,
    model: str,
    semaphore: asyncio.Semaphore,
    entity_types: list[str] | None = None,
    relationship_types: list[str] | None = None,
) -> list[Triple]:
```

- Acquires `semaphore` before each API call to limit concurrency to the value configured
  by `--concurrency` (the F07 wiring agent creates the `Semaphore`).
- Uses `client.beta.chat.completions.parse()` with `response_format=LLMExtractionResult`
  and `temperature=0`.
- Maps each `LLMTriple` → `Triple` by constructing `Entity` objects from `LLMEntity`
  data and attaching `Provenance(source_file=chunk.source_file, chunk_start=chunk.char_start, chunk_end=chunk.char_end)`.
- On LLM API error: **let the exception propagate** (fail-fast, per AGENTS.md and the PRD
  NFR-2 requirement: "LLM failures cause the program to crash with the full stack trace —
  no silent failures").
- Does NOT log or catch exceptions except to ensure the full stack trace propagates.

### 5. `openai.AsyncOpenAI` client ownership

The extractor function accepts an `openai.AsyncOpenAI` client as a parameter rather than
constructing one internally. This makes the function easily testable (caller injects a
mock/patched client) and avoids constructing multiple client instances in a concurrent
scenario. The F07 wiring agent will construct a single client from the environment
variables and pass it here.

### 6. `__init__.py` public surface

`src/kgb/extraction/__init__.py` should export `extract_triples` and the three schema
classes (`LLMEntity`, `LLMTriple`, `LLMExtractionResult`) so that tests and future
pipeline code can import from `kgb.extraction` directly.

## Tests to Write

All tests go in `tests/test_extraction.py`. The `openai.AsyncOpenAI` client must be
mocked in all tests — no real LLM calls are made.

`pytest-asyncio` is already declared in the dev dependencies. Tests should use
`@pytest.mark.asyncio` and set `asyncio_mode = "auto"` in `conftest.py` (or per-test via
the decorator).

### Group 1: `build_extraction_prompt` — unconstrained

- Given `entity_types=None` and `relationship_types=None`, the returned messages must
  contain a system message and a user message.
- The user message content must equal the input chunk text exactly.
- The system message must mention "triples" (the extraction task is described).
- No constraint language (e.g. "only", "limit", "must be one of") appears in the system
  message when both constraints are `None`.

### Group 2: `build_extraction_prompt` — with constraints

- Given `entity_types=["person", "organization"]`, the system message must contain the
  words "person" and "organization".
- Given `relationship_types=["works-on", "depends-on"]`, the system message must contain
  "works-on" and "depends-on".
- Given both constraints, both entity type and relationship type names appear in the
  system message.
- Given `entity_types=[]` (empty list), the system message behaves as if unconstrained
  (no entity type constraint clause).

### Group 3: `extract_triples` — happy path

- Given a `Chunk` and a mock `AsyncOpenAI` client that returns a valid
  `LLMExtractionResult` with one triple, `extract_triples` must return a list containing
  exactly one `Triple`.
- The returned `Triple.subject.name` must equal the `LLMTriple.subject.name` from the
  mock response.
- The returned `Triple.predicate` must equal the `LLMTriple.predicate` from the mock
  response.
- The returned `Triple.object_entity.name` must equal the `LLMTriple.object.name` from
  the mock response.
- The returned `Triple.provenance.source_file` must equal `chunk.source_file`.
- The returned `Triple.provenance.chunk_start` must equal `chunk.char_start`.
- The returned `Triple.provenance.chunk_end` must equal `chunk.char_end`.

### Group 4: `extract_triples` — empty response

- Given a mock client that returns an `LLMExtractionResult` with `triples=[]`, the
  function must return an empty list `[]`.

### Group 5: `extract_triples` — multiple triples

- Given a mock client that returns three triples, the function must return three `Triple`
  objects with correct provenance on each.

### Group 6: `extract_triples` — concurrency control

- The semaphore is acquired during the API call: a mock `Semaphore` (or a real
  `asyncio.Semaphore(1)`) is passed and its acquisition is tracked. With two concurrent
  calls and a `Semaphore(1)`, only one call executes at a time.

### Group 7: `extract_triples` — entity_type propagation

- When the mock LLM returns an entity with `entity_type="person"`, the corresponding
  `Triple.subject.entity_type` must be `"person"` in the returned domain object.
- When the mock LLM returns an entity with `entity_type=None`, the corresponding
  entity's `entity_type` must be `None` in the returned domain object.

### Group 8: `extract_triples` — API error propagation

- When the mock client raises an `openai.APIError` (or any exception), `extract_triples`
  must let the exception propagate uncaught (i.e. it does not swallow the exception).

### Group 9: Schema model validation

- `LLMExtractionResult` can be instantiated with a valid triples list.
- `LLMExtractionResult` can be instantiated with `triples=[]`.
- `LLMTriple` requires `subject`, `predicate`, and `object` fields.

## Risks and Ambiguities

### Ambiguity 1: `client.beta.chat.completions.parse()` vs `client.chat.completions.create()`

The PRD (FR-4) specifies `chat.completions.parse()` (structured output with a Pydantic
`response_format`). In the `openai` Python library (≥1.x), structured output with
`response_format=<PydanticModel>` is accessed via `client.beta.chat.completions.parse()`.
The non-beta `client.chat.completions.create()` does not accept a Pydantic model as
`response_format`.

**Assumption**: Use `client.beta.chat.completions.parse()`. Downstream wiring (F07) must
use `openai.AsyncOpenAI` (not `openai.OpenAI`).

The `openai` package version declared in `pyproject.toml` is `>=2.28.0`. The `.parse()`
API on `beta` was introduced well before this version and is stable. The test-writer
agent should mock `client.beta.chat.completions.parse` accordingly.

### Ambiguity 2: How to mock `chat.completions.parse()` in tests

The `parse()` method returns a `ParsedChatCompletion[LLMExtractionResult]` object, not a
plain `LLMExtractionResult`. To access the parsed result, the caller uses
`response.choices[0].message.parsed`.

**Assumption**: Tests should construct a mock return value where
`mock_response.choices[0].message.parsed` is an `LLMExtractionResult` instance. The
simplest approach is using `unittest.mock.AsyncMock` for the `parse` method and setting
the return value's `.choices[0].message.parsed` attribute.

### Ambiguity 3: Empty list vs `None` for unconstrained entity/relationship types

The CLI stores `--entities` and `--relationships` as `tuple[str, ...]` with `nargs=-1`
(click), which produces an empty tuple `()` when the flags are omitted (not `None`).

**Assumption**: Both `None` and an empty list/tuple mean "unconstrained". The prompt
builder and extractor treat them identically (no constraint clause). The F07 wiring agent
should normalise `()` to `None` or pass it through — either is acceptable as long as the
prompt builder handles both cases.

### Ambiguity 4: Whether to validate/reject LLM entity names that are empty strings

The LLM could theoretically return an empty string for an entity name. The domain `Entity`
model (F02) rejects empty names with a `ValidationError`.

**Assumption**: The extractor does **not** add extra validation before constructing domain
objects. If the LLM returns an empty entity name, the Pydantic `ValidationError` from
`Entity` construction will propagate as an unhandled exception (fail-fast, consistent with
the project's error-handling philosophy). This is preferable to silently dropping triples.

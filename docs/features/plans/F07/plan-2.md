# F07 — CLI Interface & User Experience: Implementation Plan (Retry 2)

## Goal

Fix the single failing requirement from the first review: the Rich progress bar
must update its description per completed chunk to show contextual text in the
format `"chunk X/Y in document A/B"` (PRD FR-8). All other pipeline functionality
from plan-1 was implemented correctly and must remain unchanged.

---

## What Changed from the Previous Attempt

### What the review identified as failures

1. **FR-8 missing contextual progress text (Medium — FAIL)**: The progress bar
   description was initialised as `"Extracting triples..."` and never updated.
   The `doc_idx: int` parameter accepted by `_extract_with_progress` was declared
   but never used (dead code), confirming the per-chunk update path was scaffolded
   but not implemented.

2. **Dead code — unused `doc_idx` parameter (Low — FAIL)**: The parameter is dead
   code and must be either used (to implement requirement 1) or removed.

### What this plan does differently

- `_extract_with_progress` receives the full context needed to construct the
  per-chunk description: `chunk_num` (1-based global index of this chunk across
  all files), `total_chunks`, `doc_idx` (1-based document index), and `num_files`.
- After each chunk completes, the function calls
  `rich_progress.update(task_id, description=f"chunk {chunk_num}/{total_chunks} in document {doc_idx}/{num_files}")`
  before advancing the bar.
- The previously unused `doc_idx` parameter is retained and used, removing the
  dead code finding.
- No other logic is changed. All 202 existing tests continue to pass; no new
  tests are required (the existing test suite does not test progress bar text
  since `progress=False` is used in all tests).

---

## Files to Create or Modify

| Path | Action | Reason |
|---|---|---|
| `src/kgb/pipeline.py` | **Modify** | Add contextual progress text update per chunk |

No other files need modification. The change is confined to a few lines inside
`_extract_with_progress` in `pipeline.py`.

---

## Design Decisions

### 1. What information is passed to `_extract_with_progress`

The inner function already receives `doc_idx` and `chunk`. To generate contextual
text, it also needs:

- `chunk_num`: 1-based global index of this chunk across **all** files (derived
  from the chunk's position in the `all_chunks` list: `enumerate(..., start=1)`).
- `total_chunks`: already available in the outer scope.
- `num_files`: already available in the outer scope.

These values are captured by closure from the enclosing `run_pipeline` function,
consistent with how `progress`, `rich_progress`, and `task_id` are already
captured. No new parameters need to be added to the `run_pipeline` signature.

### 2. Exact description format

Per PRD FR-8 and the review's passing requirement:

```
chunk {chunk_num}/{total_chunks} in document {doc_idx}/{num_files}
```

Example: `"chunk 3/12 in document 1/5"`

### 3. Ordering: update description BEFORE advancing the bar

The update should happen after the extraction result is obtained (so the
description reflects the chunk that just completed, not one in progress) and
before the `advance()` call. This keeps the bar's visual semantics consistent:
the description says what just finished, then the bar moves forward.

Alternative ordering (advance first, then update description) is also valid, but
update-then-advance is more natural: "chunk 3/12 just finished → bar moves to 3/12
completed". The Code agent may choose either order; both are semantically correct.

### 4. Guard for `progress=False`

The existing code already guards on `if progress and rich_progress is not None:`
before referencing `task_id`. The new `rich_progress.update(...)` call must be
inside the same guard. This ensures tests that pass `progress=False` are unaffected.

### 5. No change to `run_pipeline` signature

The `confirm`, `progress`, and all other parameters remain identical to plan-1.
The fix is entirely internal to `_extract_with_progress`.

### 6. Concurrent chunk ordering and description accuracy

Because chunks are dispatched with `asyncio.gather()`, multiple chunks may
complete out of order or near-simultaneously. The description shown may therefore
skip values (e.g. `"chunk 1/12"` and `"chunk 3/12"` appear without `"chunk 2/12"` if
those two complete before chunk 2). This is acceptable behaviour documented in
review-1.md: "the advance/update approach still gives meaningful feedback." The
description is not required to be perfectly monotonic — it just needs to reflect
_a_ completed chunk's position.

---

## Implementation Detail

The change to `pipeline.py` is:

**Before (plan-1 implementation):**

```python
async def _extract_with_progress(doc_idx: int, chunk: Chunk) -> list[Triple]:
    """Call extract_triples and advance the progress bar on completion."""
    result = await extract_triples(
        chunk=chunk,
        client=client,
        model=model,
        semaphore=semaphore,
        entity_types=entity_types,
        relationship_types=relationship_types,
    )
    if progress and rich_progress is not None:
        rich_progress.advance(task_id)
    return result
```

**After (plan-2 implementation):**

```python
async def _extract_with_progress(
    chunk_num: int, doc_idx: int, chunk: Chunk
) -> list[Triple]:
    """Call extract_triples, update the progress description, and advance the bar."""
    result = await extract_triples(
        chunk=chunk,
        client=client,
        model=model,
        semaphore=semaphore,
        entity_types=entity_types,
        relationship_types=relationship_types,
    )
    if progress and rich_progress is not None:
        description = (
            f"chunk {chunk_num}/{total_chunks} in document {doc_idx}/{num_files}"
        )
        rich_progress.update(task_id, description=description)
        rich_progress.advance(task_id)
    return result
```

The call site (the list comprehension building `coroutines`) must be updated to
pass `chunk_num` (the 1-based enumeration index):

```python
coroutines = [
    _extract_with_progress(chunk_num=chunk_num, doc_idx=doc_idx, chunk=chunk)
    for chunk_num, (doc_idx, chunk) in enumerate(all_chunks, start=1)
]
```

---

## Tests to Write

No new tests are required for this fix. The existing 202 tests (19 F07 + 183
pre-existing) must all continue to pass. The `progress=False` flag used in all
`test_pipeline.py` tests bypasses the Rich code path entirely, so the fix does
not break any existing tests and there is no way to unit-test the progress
description string without instantiating a real Rich terminal (which is outside
the project's test scope).

The Code agent should verify:

1. `uv run pytest tests/` — all 202 tests pass.
2. `uv run ty check src/kgb/` — clean (no type errors).

---

## Risks and Ambiguities

### A. `chunk_num` variable name collision

`chunk_num` is a new variable introduced in the `enumerate` call. Care must be
taken not to shadow an existing variable in the list comprehension scope. In the
current code there is no `chunk_num` variable, so no collision exists.

**Assumption**: Use `chunk_num` as the name for the 1-based global chunk index.

### B. `rich_progress.update()` API

Rich's `Progress.update()` accepts `task_id` as the first positional argument and
`description=` as a keyword argument. The signature is:

```python
progress.update(task_id, *, description: str | None = None, advance: float | None = None, ...)
```

**Assumption**: Call `rich_progress.update(task_id, description=description)` then
`rich_progress.advance(task_id)` separately, consistent with the existing `advance`
call pattern. Alternatively, `rich_progress.update(task_id, description=description, advance=1)`
can combine both into one call — the Code agent may choose either form.

### C. Type annotation for `chunk_num`

`chunk_num` is an `int`. The `_extract_with_progress` function signature should be
annotated:

```python
async def _extract_with_progress(chunk_num: int, doc_idx: int, chunk: Chunk) -> list[Triple]:
```

This satisfies `uv run ty check` with no new errors.

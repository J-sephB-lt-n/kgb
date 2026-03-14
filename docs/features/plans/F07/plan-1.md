# F07 — CLI Interface & User Experience: Implementation Plan

## Goal

Wire together the full KGB extraction pipeline inside the `kgb extract` CLI
command and deliver the complete user-facing experience described in the PRD:

1. **Multi-file ingestion**: read all `--input` files using `read_file` /
   `chunk_text` (F03).
2. **Cost estimation & user confirmation** (FR-3): display total chunk count
   and ask for y/n confirmation before making any LLM calls.
3. **Async triple extraction** (FR-4): dispatch all chunks concurrently (up to
   `--concurrency`) to `extract_triples` (F04) behind an `asyncio.Semaphore`.
4. **Rich progress bar** (FR-8): show live progress (`chunk X/Y in document A/B`)
   during extraction.
5. **Normalization & deduplication** (FR-5): run `normalize_triples` then
   `deduplicate_triples` (F05) over the flat collected triple list.
6. **Graph construction & output** (FR-7): call `build_graph` / `write_graph`
   (F06) and write the JSON file to `--output`.
7. **Summary output**: print node count, edge count, total triples extracted,
   and duplicates removed.
8. **`--verbose` flag**: expose a `--verbose` / `-v` flag that sets logging to
   DEBUG; default is INFO. (Mentioned in `README.md` architecture section.)

The `extract` command stub in `cli.py` already validates `OPENAI_API_KEY` and
`OPENAI_BASE_URL` and parses all CLI arguments. F07 replaces the stub body with
real pipeline logic.

---

## Files to Create or Modify

| Path | Action | Reason |
|---|---|---|
| `src/kgb/cli.py` | **Modify** | Replace stub body with full pipeline; add `--verbose` flag |
| `src/kgb/pipeline.py` | **Create** | New module containing `run_pipeline()` — keeps `cli.py` thin and testable |
| `tests/test_cli.py` | **Do NOT modify** | Pre-existing tests must stay green; F07 tests go in a new file |
| `tests/test_pipeline.py` | **Create** | Integration-style tests for `run_pipeline()` using mocked LLM |
| `README.md` | **Modify** | Verify `--verbose` section is accurate; update usage example if needed |

### Why `pipeline.py`?

`cli.py` is a Click-decorated entry point; mixing async orchestration logic
directly into a Click command makes unit testing harder (must use
`CliRunner` for every test). Extracting the pipeline into `run_pipeline()` in a
separate `pipeline.py` module allows tests to call it directly with mocked
dependencies without going through Click. This is consistent with the thin-CLI
principle used across the codebase.

---

## Design Decisions

### 1. `run_pipeline()` signature

```python
async def run_pipeline(
    input_files: tuple[str, ...],
    output: str,
    model: str,
    entities: tuple[str, ...],
    relationships: tuple[str, ...],
    chunk_size: int,
    chunk_overlap: int,
    concurrency: int,
    client: openai.AsyncOpenAI,
    *,
    confirm: bool = True,
    progress: bool = True,
) -> None:
```

- `client` is injected so tests can pass a `MagicMock` without real env vars.
- `confirm=True` enables the y/n prompt; tests pass `confirm=False` to skip it.
- `progress=True` enables the Rich progress bar; tests pass `progress=False` to suppress Rich output during testing.

### 2. Cost estimation and confirmation (FR-3)

Before launching any async tasks:
- Compute `all_chunks: list[tuple[int, Chunk]]` where the `int` is a
  1-based document index (used for progress text later).
- Print: `"N chunks across M file(s) will require N API calls."`
- `click.confirm("Proceed?", abort=True)` — if the user says no, Click raises
  `click.Abort` which exits cleanly with code 1.
- When `confirm=False` (test mode), skip this prompt entirely.

### 3. Async dispatch and progress bar (FR-4, FR-8)

Use `asyncio.gather()` over a list of coroutines, each being a call to
`extract_triples()`. The semaphore (created from `--concurrency`) is passed to
each call.

For the Rich progress bar:
- Create a `rich.progress.Progress` context manager with a `SpinnerColumn`,
  `TextColumn`, and `BarColumn`.
- Add a single task with `total=len(all_chunks)`.
- Wrap each `extract_triples` call in a small async helper that advances the
  progress bar after completion, using `progress.advance(task_id)`.
- When `progress=False`, use a no-op context manager instead.

### 4. `--verbose` flag

Add to the `extract` command:

```python
@click.option("--verbose", "-v", is_flag=True, default=False,
              help="Enable verbose (DEBUG) logging.")
```

Inside `extract()`, call `logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO)`.

### 5. `cli.py` calls `run_pipeline()` via `asyncio.run()`

Click commands are synchronous. The `extract` command body calls:

```python
asyncio.run(run_pipeline(..., client=client, confirm=True, progress=True))
```

`asyncio.run()` is the correct top-level entrypoint for a new event loop from a
synchronous context (the Click callback).

### 6. `FilePath` conversion

`input_files` arrives as `tuple[str, ...]` from Click. Before passing to
`chunk_text()`, convert: `FilePath(str(Path(f).resolve()))` is acceptable, but
to keep provenance path strings consistent and predictable in tests, use
`FilePath(f)` (pass the string as-is). The F03 plan's note says `FilePath(str(path))`
— use exactly that pattern: `FilePath(str(pathlib.Path(f)))` (normalized path
string, not resolved absolute).

### 7. Summary output format

After writing the graph, print to stdout:
```
Extraction complete.
  Nodes:              <N>
  Edges:              <N>
  Triples extracted:  <N>
  Duplicates removed: <N>
```

`triples_extracted` = total length of all `extract_triples` return lists summed.
`duplicates_removed` = `len(normalized) - len(deduplicated)`.

---

## Tests to Write (`tests/test_pipeline.py`)

All tests in `test_pipeline.py` call `run_pipeline()` directly (not through the
CLI runner). They use `AsyncMock` for the `openai.AsyncOpenAI` client, patching
`client.beta.chat.completions.parse` to return pre-baked `LLMExtractionResult`
fixtures. Tests are `async def` and collected automatically via `asyncio_mode = "auto"`.

### Group 1: Happy path — single file, single chunk, no entities/relationships

- Creates a small `tmp_path / "doc.txt"` with ~50 characters.
- Mocks the LLM to return a single triple.
- Calls `run_pipeline(..., confirm=False, progress=False)`.
- Asserts output JSON file is created.
- Asserts output JSON is valid (loads with `json.loads`).
- Asserts output JSON has `"nodes"` and `"links"` top-level keys.
- Asserts there is at least 1 node and 1 edge in the graph.

### Group 2: Happy path — entity and relationship type constraints forwarded to extractor

- Creates a small `.txt` file.
- Captures the `messages` argument passed to the mocked
  `client.beta.chat.completions.parse` call.
- Asserts that the system message mentions the entity type strings.
- Asserts that the system message mentions the relationship type strings.

### Group 3: Multi-file extraction — triples from multiple files combined

- Creates two `.txt` files, each mocked to return one triple.
- Calls `run_pipeline` with both files.
- Asserts the output graph has nodes from both files.
- Asserts provenance on each edge correctly identifies the source file.

### Group 4: Deduplication — duplicates from overlapping chunks are removed

- Creates a single text that will produce multiple overlapping chunks (long text
  with `chunk_size` set small and `chunk_overlap` set so that chunks overlap).
- Mocks the LLM to return the same triple from every chunk.
- Asserts the output graph has exactly 1 edge (duplicates removed).

### Group 5: Empty LLM response — no triples extracted

- Mocks the LLM to return `LLMExtractionResult(triples=[])`.
- Calls `run_pipeline`.
- Asserts the output JSON is written (exit is clean, not an exception).
- Asserts `"nodes"` list is empty and `"edges"` / `"links"` list is empty.

### Group 6: Summary output is printed

- Calls `run_pipeline` and captures stdout (use `capsys` fixture).
- Asserts the summary output contains "Nodes:", "Edges:", "Triples extracted:",
  and "Duplicates removed:".

### Group 7: `confirm=True` aborts when user answers 'n'

- Use `click.testing.CliRunner` with input `"n\n"`.
- Invoke `cli extract` with valid env vars and a real temp file.
- Assert exit code is non-zero.
- Assert the LLM API was NOT called (mock call count == 0).

### Group 8: LLM API error propagates

- Mock `client.beta.chat.completions.parse` to raise `openai.APIError`.
- Call `run_pipeline(..., confirm=False, progress=False)`.
- Assert that the `openai.APIError` propagates (i.e., is not swallowed).

### Group 9: `--verbose` flag enables DEBUG logging

- Invoke `cli extract` via `CliRunner` with `--verbose` flag (and mocked LLM).
- Assert that the logging level for the root logger is `DEBUG` after invocation.
  (Or assert that a known DEBUG-level log message appears in output, if any are
  emitted by the pipeline.)

---

## Risks and Ambiguities

### A. `click.confirm` in `CliRunner` tests

**Problem**: `click.confirm("Proceed?", abort=True)` reads from stdin. In
`CliRunner` tests, stdin can be injected with the `input=` argument. When
`confirm=False` is used in unit tests (Groups 1–8), this path is bypassed.
Group 7 uses the full CLI path with `input="n\n"` to test the abort path.

**Assumption**: Group 7 is the only test that exercises the confirmation prompt
via `CliRunner`; all other `test_pipeline.py` tests use `confirm=False` to
bypass it cleanly.

### B. Rich progress bar output in tests

**Problem**: Rich writes ANSI escape codes to stderr (or stdout). The `CliRunner`
may or may not capture this cleanly. The `progress=False` parameter suppresses
Rich output during unit tests.

**Assumption**: All `test_pipeline.py` tests pass `progress=False`. Testing the
progress bar itself is out of scope (it is a UX feature, not logic).

### C. Ordering of `asyncio.gather()` results

`asyncio.gather()` preserves the input order of coroutines in its return value.
If we zip `all_chunks` (ordered by file then by chunk index within file) with
the `gather` results, provenance can be verified. The Code agent should build
`chunk_coros` in document-then-chunk order to keep this deterministic.

**Assumption**: Chunks are gathered in `(file_index, chunk_index)` order. Tests
in Group 3 rely on this to verify provenance.

### D. `--verbose` logging and test isolation

**Problem**: `logging.basicConfig()` is a one-way operation (calling it a second
time is a no-op unless `force=True` is passed). Tests that test the `--verbose`
flag may leave the logging level set to DEBUG for subsequent tests.

**Assumption**: The Code agent uses `logging.basicConfig(level=..., force=True)`
to ensure the level is always explicitly set by each invocation. Tests in Group 9
should reset the logging level after assertion (or use `pytest`'s `caplog`
fixture with a scope that isolates it).

### E. Flattening per-chunk triple lists

`asyncio.gather()` returns `list[list[Triple]]`. These must be flattened to
`list[Triple]` before normalization. A simple list comprehension is fine:
`all_triples = [t for chunk_triples in results for t in chunk_triples]`.

**Assumption**: The flat list preserves the same order as the gather results
(file order, then chunk order within each file).

### F. `--verbose` flag in README

The `README.md` architecture section mentions `--verbose` but the flag was not
implemented in F01. F07 must implement it and verify the README description
remains accurate. If the README already mentions `--verbose`, no change is
needed there.

---

## Checklist for the Code Agent

- [ ] `src/kgb/pipeline.py` created with `run_pipeline()` function.
- [ ] `run_pipeline()` is fully typed and has a Google-style docstring.
- [ ] `src/kgb/cli.py` updated: `--verbose` flag added, stub body replaced with
  `asyncio.run(run_pipeline(...))`.
- [ ] `uv run pytest tests/` — all 183 pre-existing tests still pass.
- [ ] `uv run ty check src/kgb/` — clean (no errors).
- [ ] `tests/test_pipeline.py` written first (red phase), then Code agent
  implements pipeline to make them green.

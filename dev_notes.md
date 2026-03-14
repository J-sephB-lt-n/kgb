# Dev Notes

## F01 — Project Scaffolding & Configuration

**CLI framework**: `click` was chosen (over `argparse`) because it was already declared as a dependency and is better suited for the `kgb extract` subcommand pattern.

**Env var validation timing**: `OPENAI_API_KEY` and `OPENAI_BASE_URL` are validated inside the `extract` command handler (not at module import time). This ensures `kgb --help` and `kgb extract --help` work even when env vars are unset — conventional CLI behaviour.

**`pyproject.toml` build system**: A `[build-system]` section using `hatchling` must be present for `uv pip install -e .` (editable install) to work reliably. This must be added if missing.

**`--concurrency` argument**: Declared on the `extract` subcommand (default: 5) even in this scaffold, matching the README usage example. Downstream agents implementing pipeline wiring (F07) should use this value to configure the `asyncio.Semaphore`.

**Stub behaviour**: The `extract` command body (when called with valid args/env vars) should print a placeholder message and exit 0 in this scaffold — not raise `NotImplementedError` — to avoid breaking smoke tests in later features.

The default should be set to --concurrency 1.

## F01 — Review notes

**Type annotation error in tests**: `tests/test_cli.py` annotates the `tmp_path` pytest fixture as `"pytest.TempPathFactory"` in four test functions (lines 160, 189, 215, 241). The correct type is `pathlib.Path`. This causes 8 diagnostics from `uv run ty check`. Tests pass at runtime. Since existing tests cannot be modified, this is a known low-severity issue. The F08 agent (Testing & Documentation) should address this if it rewrites or extends those tests.

**`--verbose` flag forward reference in README**: `README.md` line 86 mentions "DEBUG via `--verbose` flag" in the architecture description. This flag is not yet implemented in the scaffold. The F07 agent (CLI Interface & UX) must implement this flag and verify the README remains accurate after wiring the full pipeline.

## F01 — Tests (test-writer notes)

**`tests/test_cli.py` is the new test file** for F01. It uses `click.testing.CliRunner` (in-process, no subprocess). The package (`kgb`) must be installed in editable mode before tests can be collected — run `uv pip install -e .` if you see `ModuleNotFoundError: No module named 'kgb'`.

**`[build-system]` is missing from `pyproject.toml`**: The plan requires the Code agent to add it (using `hatchling`). Without it, `uv pip install -e .` may not be reliable across all uv versions. Add this section early in your F01 implementation.

**Env-var tests use `patch.dict("os.environ", ..., clear=True)`**: This wipes the entire environment inside the test scope so outcomes are independent of the developer's real env vars. The Code agent's `extract` command must read `OPENAI_API_KEY` and `OPENAI_BASE_URL` from `os.environ` at invocation time (not at module import time) for these patches to take effect correctly.

**`--concurrency` default discrepancy**: `dev_notes.md` has a note saying the default should be 1, but the plan specifies 5 and the README usage example shows 5. The test in `test_cli.py` currently validates against the plan value (5). If the Code agent changes this to 1, the test `test_extract_explicit_defaults_do_not_cause_parse_error` will still pass (it just passes `--concurrency 5` explicitly), but the intent of "default is 5" tests only check that no parse error occurs — they do not assert the numeric default value. The Code agent should clarify this discrepancy and update tests if needed.

## F02 — Core Domain Models

**Single `models.py` for all domain types**: All domain models (`Chunk`, `Triple`, `Provenance`, `Entity`) live in `src/kgb/models.py`. This avoids circular imports since multiple subpackages (`extraction`, `postprocessing`, `output`) all need these types.

**`Triple.object_entity` field name**: The field for the object of a triple is named `object_entity` (not `object`) because `object` is a Python builtin. A Pydantic `Field(alias="object")` may be used to produce `"object"` as the serialised JSON key if desired — this is left to the Code agent's discretion.

**`entity_type` is `str | None`**: Entity types are unconstrained plain strings (or `None`), matching whatever the user passed via `--entities`. There is no runtime-constructed enum in the domain layer.

**`NewType` aliases used**: `EntityName = NewType("EntityName", str)` and `RelationshipLabel = NewType("RelationshipLabel", str)` should be defined and used consistently. These make complex type annotations self-documenting per AGENTS.md guidelines.

**`frozen=True` on all models**: All domain models use `model_config = ConfigDict(frozen=True)`. This prevents accidental mutation and makes them safe for use as dict keys post-normalization. If this causes downstream friction (e.g. in postprocessing where mutations might be easier), the Code agent may relax it on specific models but must document the rationale.

## F02 — Tests (test-writer notes)

**`tests/test_models.py` is the new test file** for F02. It imports `Chunk`, `Entity`, `Provenance`, and `Triple` from `kgb.models`. These classes do not yet exist — all tests will fail at the import/collection stage until the Code agent implements `src/kgb/models.py`.

**Import error is expected in the red phase**: The test runner reports `ImportError: cannot import name 'Chunk' from 'kgb.models'`. This is correct TDD behaviour; the Code agent must define all four model classes to make the tests collectible and then passing.

**Validation error match patterns**: Tests that assert a `ValidationError` is raised for out-of-range offsets use `pytest.raises(ValidationError, match="chunk")` (for `Provenance`) and `pytest.raises(ValidationError, match="char")` (for `Chunk`). The Code agent's validator error messages must include the word `"chunk"` or `"char"` respectively, or the match argument should be removed/adjusted. The intent is to confirm the right field is being rejected.

**Immutability tests use `(ValidationError, TypeError)`**: Pydantic v2 frozen models raise `ValidationError` on field assignment in some contexts and `TypeError` in others depending on how the assignment is attempted. Both are acceptable — the test catches either.

**`object_entity` vs. `"object"` alias in serialisation test**: `test_triple_model_dump_returns_expected_dict_structure` accepts either `"object_entity"` or `"object"` as the dict key, since the plan leaves the JSON alias decision to the Code agent. If the Code agent adds `Field(alias="object")` with `model_config = ConfigDict(populate_by_name=True)`, `model_dump()` without `by_alias=True` will still use `"object_entity"`. The test accommodates both.

## F02 — Review notes

**`NewType` caller pattern**: `EntityName`, `RelationshipLabel`, and `FilePath` are `NewType(str)` aliases defined in `models.py`. When constructing domain models, callers must pass `EntityName("Alice")`, `FilePath("doc.txt")`, etc. — not bare string literals — to satisfy `uv run ty check`. At runtime Pydantic coerces plain strings successfully, but `ty` reports `invalid-argument-type` for bare strings. The test files currently pass plain strings (producing 19 diagnostics in `tests/test_models.py`), which is a known limitation not fixed here because the tests work correctly at runtime. Future agents writing application code (F03–F07) should use the explicit `NewType` constructors when building model instances so that `uv run ty check src/kgb/` stays clean.

## F03 — Document Ingestion & Chunking

**`chunk_text` signature and `source_file` convention**: `chunk_text` accepts `source_file: FilePath` (not `str` or `Path`). Callers (F07 CLI pipeline wiring) must convert the path string with `FilePath(str(path))` before passing it. This keeps `ty` clean and is consistent with F02's NewType pattern.

**Critical chunk offset invariant**: For every `Chunk` returned by `chunk_text`, the expression `original_text[chunk.char_start:chunk.char_end] == chunk.text` must hold. Downstream extraction (F04) relies on this to attach accurate provenance to triples. Tests in Group 7 of the test plan verify this invariant.

**Boundary search window**: The smart boundary detection looks backwards from the tentative `end` position by at most `min(chunk_overlap, 200)` characters when searching for a paragraph/sentence/whitespace break. The fall-back is a hard character cut. This window size avoids excessively short chunks while still preferring clean boundaries.

**`read_file` extension check is case-insensitive**: `.TXT` and `.MD` (upper-case) are accepted in addition to `.txt` and `.md`. This avoids surprises on case-preserving filesystems.

## F03 — Tests (test-writer notes)

**`tests/test_ingestion.py` is the new test file** for F03. It imports `read_file` from `kgb.ingestion.reader` and `chunk_text` from `kgb.ingestion.chunking`. Both functions do not yet exist — all tests will fail at the import/collection stage with `ImportError` until the Code agent implements the two modules. Pre-existing tests (39 in `test_cli.py` + `test_models.py`) are unaffected.

**Import error is expected in the red phase**: The test runner reports `ImportError: cannot import name 'read_file' from 'kgb.ingestion.reader'`. This is correct TDD behaviour.

**`ValueError` match pattern for unsupported extension**: `test_read_file_value_error_mentions_extension` asserts the error message matches `r"\.zip"`. The Code agent's `ValueError` message for unsupported extensions must include the actual extension string (e.g. `".zip"`) so users know what went wrong.

**Empty / whitespace-only text**: `chunk_text` must return `[]` for both `""` and whitespace-only strings (e.g. `"   \n\t  "`). The `Chunk` model's non-empty-text validator means no chunk can be emitted for such input anyway, but the function should guard before the loop.

**Smart boundary test tolerance**: The paragraph-boundary and sentence-boundary tests (`test_chunk_text_prefers_paragraph_boundary`, `test_chunk_text_prefers_sentence_boundary`) are intentionally lenient — they check that chunks end near a boundary, not at an exact offset. The critical correctness guarantee is the offset invariant (Group 7), not the exact boundary snapping position. The Code agent should not over-engineer boundary detection to pass the boundary tests at the expense of the offset invariant.

**`tests/test_chunking.py` is empty**: The plan created `test_ingestion.py` as the single test file for F03. The empty `test_chunking.py` stub was pre-scaffolded and can be left empty — it does not need to be filled. The Code agent should not worry about it.

## F04 — LLM Triple Extraction

**Separation of LLM output schema from domain models**: `schemas.py` defines `LLMEntity`, `LLMTriple`, and `LLMExtractionResult` — these are _only_ for structured LLM output parsing. The extractor maps these to domain `Triple` objects from `models.py`. Do not conflate the two.

**`client.beta.chat.completions.parse()` is the correct API**: The `openai>=2.28.0` library exposes structured output via `client.beta.chat.completions.parse(response_format=LLMExtractionResult, ...)`. The non-beta `create()` does not accept a Pydantic model as `response_format`. Tests must mock `client.beta.chat.completions.parse` (an `AsyncMock`), and the mock return value's `.choices[0].message.parsed` attribute must be set to an `LLMExtractionResult` instance.

**`extract_triples` accepts an injected client**: The extractor function takes `client: openai.AsyncOpenAI` as a parameter rather than constructing one internally. This makes the function testable without environment variables and avoids multiple client instantiations. The F07 wiring agent creates a single `AsyncOpenAI` client from env vars and passes it through.

**Semaphore is owned by the caller**: `extract_triples` takes `semaphore: asyncio.Semaphore` as a parameter. The F07 wiring agent creates the semaphore from `--concurrency` and passes it to each call. The extractor acquires it via `async with semaphore:` around the API call.

**Fail-fast on LLM errors**: Per AGENTS.md and PRD NFR-2, any `openai.APIError` or other exception from the API call must propagate uncaught. Do not add try/except around the API call in `extractor.py`.

**Empty/None entity_types and relationship_types**: Both `None` and `[]`/`()` mean "unconstrained" in `build_extraction_prompt`. The prompt omits the constraint clause when either is falsy. F07 may pass the raw click tuple `()` or convert to `None` — both are handled.

## F05 — Normalization & Deduplication

**Pipeline contract — normalization before deduplication**: The F07 wiring agent must call `normalize_triples()` first, then `deduplicate_triples()`. `deduplicate_triples()` assumes pre-normalized input; calling it on raw triples will silently under-deduplicate (e.g. `"Alice"` and `"alice"` will not be merged).

**Deduplication key**: `(subject.name, predicate, object_entity.name)` — all three fields, post-normalization. Entity types and provenance are NOT part of the key. Two triples with different provenance or different entity_type labels but identical (subject, predicate, object) names are considered duplicates; only the first is kept.

**Entity types are not normalized**: `entity_type` on `Entity` is preserved as-is. Normalization applies only to `name` fields (entity names) and `predicate` (relationship label). This keeps the output consistent with what the user typed in `--entities`.

**`normalize_text()` may raise `ValidationError` if result is empty**: If an LLM returns a triple with a blank entity name, `normalize_triple()` will attempt to construct a `Triple` with an empty `name`, which will fail Pydantic validation. This is intentional fail-fast behaviour — no special handling should be added.

**Duplicate count for F07 summary**: `deduplicate_triples()` returns only a `list[Triple]`. F07 should compute `duplicates_removed = len(normalized) - len(deduplicated)` for the summary output line.

## F04 — Tests (test-writer notes)

**`tests/test_extraction.py` is the new test file** for F04. It imports `build_extraction_prompt` from `kgb.extraction.prompts`, `LLMEntity`/`LLMTriple`/`LLMExtractionResult` from `kgb.extraction.schemas`, and `extract_triples` from `kgb.extraction.extractor`. All of these modules are currently empty stubs — all tests will fail with `ImportError` until the Code agent implements them.

**`pytest-asyncio` auto mode**: `asyncio_mode = "auto"` has been added to `[tool.pytest.ini_options]` in `pyproject.toml`. All `async def test_*` functions in `test_extraction.py` are therefore automatically treated as asyncio tests — no `@pytest.mark.asyncio` decorator is required on individual tests.

**Mock pattern for `client.beta.chat.completions.parse`**: The helper `_make_mock_client(result)` in `test_extraction.py` constructs a `MagicMock` where `client.beta.chat.completions.parse` is an `AsyncMock` returning a mock response whose `.choices[0].message.parsed` is the provided `LLMExtractionResult`. The Code agent's implementation must access the parsed result via `response.choices[0].message.parsed`.

**`LLMTriple.object` field name**: The `LLMTriple` schema model uses `object` (not `object_entity`) as the field name, matching the LLM output convention (see plan section 2). The domain `Triple` uses `object_entity` to avoid shadowing the Python builtin. The extractor must map `llm_triple.object` → `Triple(object_entity=...)`.

**Concurrency test uses `asyncio.gather`**: `test_extract_triples_semaphore_is_acquired` launches two concurrent `extract_triples` calls via `asyncio.gather` with a `Semaphore(1)` and tracks the maximum number of simultaneous API calls. If the Code agent wraps the API call with `async with semaphore:`, this count will be 1. If the semaphore is not used or is acquired/released incorrectly, the count will be 2 and the test will fail.

**`openai.APIError` constructor**: `openai.APIError` requires `message`, `request`, and `body` arguments. Group 8 tests pass a `MagicMock()` for `request` and `None` for `body` — this is sufficient to instantiate the error for testing purposes.

## F05 — Tests (test-writer notes)

**`tests/test_normalization.py` and `tests/test_deduplication.py` are the new test files** for F05. They import from `kgb.postprocessing.normalization` and `kgb.postprocessing.deduplication` respectively. Both modules are currently empty stubs — all tests will fail with `ImportError` until the Code agent implements them. Pre-existing 103 tests (F01/F02/F03/F04) are unaffected.

**NewType constructors used in test helpers**: All test helpers use `EntityName(...)`, `RelationshipLabel(...)`, and `FilePath(...)` constructors when building domain model instances. This keeps `uv run ty check src/kgb/` clean and is consistent with the F02 review note.

**Deduplication tests use pre-normalized input**: The `_make_triple` helper in `test_deduplication.py` defaults to lowercase names (e.g. `"alice"`, `"bob"`) to reflect that `deduplicate_triples` expects pre-normalized input. Integration tests in Group 7 deliberately use un-normalized (mixed-case/padded) raw triples and call `normalize_triples` before `deduplicate_triples` to verify the full pipeline contract.

**`normalize_text("")` must return `""` without raising**: The empty-string test (`test_normalize_text_empty_string_returns_empty_string`) verifies no crash occurs. The Code agent should guard against downstream `ValidationError` from empty entity names at the `normalize_triple` level (i.e., if normalization would produce an empty name, Pydantic validation will raise — this is intentional fail-fast behaviour documented in the plan).

**Unicode NFC test uses known fixture values**: The NFC test verifies that `"\u00e9"` (pre-composed é) and `"e\u0301"` (e + combining accent, two codepoints) normalize to the same string. The test asserts `unicodedata.is_normalized("NFC", decomposed)` is False to ensure the fixture exercises the NFC path (not a trivially no-op case).

## F06 — Graph Construction & Output

**Two public functions in graph.py**: `build_graph(triples: list[Triple]) -> nx.MultiDiGraph` constructs the graph; `write_graph(graph: nx.MultiDiGraph, output_path: str | Path) -> None` serializes and writes it. Both are re-exported from `src/kgb/output/__init__.py`. The F07 CLI agent should call them in sequence and can use `graph.number_of_nodes()` / `graph.number_of_edges()` between the two calls to compute the summary output.

**Node identity = normalized entity name**: Node IDs are the normalized `entity_type.name` strings (already normalized by F05). `entity_type` is stored as a node attribute under the key `"type"`. When the same entity name appears in multiple triples with conflicting `entity_type` values, first-seen type wins (consistent with F05 first-occurrence-wins deduplication).

**Provenance is stored NESTED on edges**: Each edge carries a `"provenance"` sub-dict with keys `"source_file"`, `"chunk_start"`, `"chunk_end"` — matching the PRD FR-7 JSON schema exactly. This is important: the Code agent must NOT store provenance as flat edge attributes. The `relationship` predicate is stored as the flat `"relationship"` key.

**Multigraph preserves all triples**: `build_graph` does NOT deduplicate. In the normal pipeline, F05 deduplication runs before F06, so this is only relevant when `build_graph` is called directly in tests with parallel edges. Each `Triple` in the input list becomes one edge.

**`nx.node_link_data()` serialization**: Use `nx.node_link_data(G)` with default args for NetworkX ≥ 3.6. Verify that links use `"source"` and `"target"` keys (not `"from"`/`"to"`) in the actual output — if not, pass `edges="links"` kwarg. The `graph.py` Code agent should run a quick sanity check against actual NetworkX output during implementation.

**`write_graph` uses `pathlib.Path` internally**: Accept `str | Path` and convert with `Path(output_path)` before opening, per AGENTS.md cross-platform path requirements.

**`tests/test_graph.py` is the new test file** for F06 (currently an empty stub). All existing 148 tests (F01–F05) are unaffected. Pre-existing empty stubs (`test_chunking.py`, `conftest.py`) can remain empty.

## F06 — Tests (test-writer notes)

**`tests/test_graph.py` has been populated** with 34 tests across 6 groups. All tests fail with `ImportError` (collection error) until the Code agent implements `build_graph` and `write_graph` in `src/kgb/output/graph.py`. Pre-existing 148 tests all pass when `test_graph.py` is excluded.

**Nested provenance (Interpretation B)**: Tests assert that each edge carries a `"provenance"` key whose value is a nested `dict` with exactly `"source_file"`, `"chunk_start"`, and `"chunk_end"`. Tests also assert that these three fields do NOT appear as flat edge attributes. The Code agent must store provenance as a nested dict to match the PRD FR-7 spec and pass the tests.

**`tmp_path` fixture type**: Tests that write files use pytest's `tmp_path: Path` fixture (stdlib `pathlib.Path`). No custom fixtures are needed.

**`graph.edges(data=True, keys=True)`**: For `MultiDiGraph`, iterating edges with `keys=True` yields `(u, v, key, attrs)` 4-tuples. The Code agent should be aware of this when reviewing edge iteration in tests.

**No flat provenance on edges**: `test_build_graph_edge_provenance_not_flat_on_edge` explicitly asserts that `source_file`, `chunk_start`, and `chunk_end` are NOT flat keys on the edge attribute dict — they must be inside the nested `provenance` sub-dict.

**`node_link_graph` round-trip**: The round-trip tests call `nx.node_link_graph(data)` with the dict returned by `json.loads`. If the Code agent uses `nx.node_link_data(G)` with default args on NetworkX ≥ 3.6, `"source"` and `"target"` should appear in links automatically. If not, explicit kwargs are needed.

## F06 — Implementation notes

**`"edges"` vs `"links"` key in NetworkX ≥ 3.6**: `nx.node_link_data(G)` defaults to `edges='edges'`, producing a JSON key of `"edges"` for the link list. However, the tests (and PRD FR-7 schema) expect a `"links"` key. Simultaneously, `nx.node_link_graph(data)` defaults to `edges='edges'` and will raise `KeyError` if only `"links"` is present. The solution implemented in `write_graph` is to call `nx.node_link_data(G)` (which produces `"edges"`) and then add `data["links"] = data["edges"]` before serializing — so the JSON contains both keys. `node_link_graph(data)` reads `"edges"` (round-trip works), and D3.js / test assertions read `"links"` (schema tests pass). F07 should be aware of this dual-key format if it post-processes the output file.

**Nested provenance on edges**: The implementation stores provenance as a nested dict `{"source_file": ..., "chunk_start": ..., "chunk_end": ...}` under the `"provenance"` key on each edge. This matches the PRD FR-7 spec exactly. `node_link_data` serializes nested dicts verbatim, and `node_link_graph` reconstructs them correctly on round-trip.

## F07 — CLI Interface & User Experience

**`pipeline.py` as the testable core**: All async pipeline logic lives in `src/kgb/pipeline.py` (the `run_pipeline()` function). `cli.py` stays thin — it validates env vars, builds the `AsyncOpenAI` client, and calls `asyncio.run(run_pipeline(...))`. This separation makes it possible to test the pipeline directly with injected mocks without going through Click's `CliRunner`.

**`confirm` and `progress` keyword arguments**: `run_pipeline()` accepts `confirm: bool = True` and `progress: bool = True`. Tests pass `confirm=False` to skip the y/n prompt, and `progress=False` to suppress Rich output. Production invocations from `cli.py` pass both as `True`.

**`asyncio.run()` from Click callback**: Click command callbacks are synchronous. The correct way to call async pipeline code from inside a Click command is `asyncio.run(run_pipeline(...))`. Do not use `asyncio.get_event_loop().run_until_complete()` — that is deprecated.

**Chunk ordering for provenance tracing**: Chunks should be built in `(file_index, chunk_index_within_file)` order and `asyncio.gather()` should be called in the same order. This makes the ordering deterministic and makes it easy to correlate gather results back to provenance.

**`logging.basicConfig(force=True)`**: The `--verbose` flag sets the root logger level. Use `force=True` in `logging.basicConfig()` to ensure the call takes effect even if `basicConfig` was already called (e.g. by pytest or a previous test). Without `force=True`, the second invocation is a no-op and the level will not change.

**Summary line format**: The final summary printed to stdout should follow this format (right-aligned numbers):
```
Extraction complete.
  Nodes:              <N>
  Edges:              <N>
  Triples extracted:  <N>
  Duplicates removed: <N>
```
Tests checking summary output should use substring matching (`"Nodes:" in output`) rather than asserting exact formatting.

## F07 — Tests (test-writer notes)

**`tests/test_pipeline.py` is the new test file** for F07. It imports `run_pipeline` from `kgb.pipeline`. This module does not yet exist — all tests will fail with `ImportError` until the Code agent creates it.

**`async def test_*` functions**: All tests in `test_pipeline.py` should be `async def`. With `asyncio_mode = "auto"` in `pyproject.toml`, they are collected automatically without `@pytest.mark.asyncio`.

**Mock pattern for `AsyncOpenAI`**: Create a `MagicMock()` with `spec=openai.AsyncOpenAI` and replace `client.beta.chat.completions.parse` with an `AsyncMock` that returns a pre-built mock response. The response mock's `.choices[0].message.parsed` should be an `LLMExtractionResult` instance. This is the same helper pattern established in `test_extraction.py`.

**Confirmation prompt test (Group 7)**: Use `CliRunner(mix_stderr=False)` with `input="n\n"` to inject 'n' at the y/n prompt. The `CliRunner` must be invoked with a real temp file as `--input` so that argument parsing succeeds before the prompt appears.

**`confirm=False` for most tests**: Passing `confirm=False` to `run_pipeline()` skips `click.confirm()` entirely. This prevents the test from hanging waiting for stdin. Only Group 7 (abort path) needs to test the prompt.

**Checking the output graph**: After calling `run_pipeline()`, read the output JSON with `json.loads(output_path.read_text())` and assert on the `"nodes"` and `"links"` lists. Do not use `nx.node_link_graph()` in `test_pipeline.py` — that would be over-coupling the integration test to NetworkX internals (F06 already covers round-trip).

## F07 — Tests (test-writer notes)

**`tests/test_pipeline.py` has been populated** with 19 tests across 9 groups. All tests fail with `ModuleNotFoundError: No module named 'kgb.pipeline'` until the Code agent creates `src/kgb/pipeline.py`. Pre-existing 183 tests (F01–F06) all pass when `test_pipeline.py` is excluded.

**`_make_multi_result_client` helper**: Groups 3 and (optionally) others use `_make_multi_result_client(results)`, which sets `AsyncMock(side_effect=responses)` so successive calls to `client.beta.chat.completions.parse` return one response per call in order. The Code agent's `asyncio.gather` call must issue API calls in deterministic order (file-then-chunk-index) for multi-file tests to match expected provenance.

**Group 2 (constraint forwarding) uses a capturing wrapper**: Rather than inspecting mock call args directly, the test wraps `client.beta.chat.completions.parse` with an async function that records `**kwargs` into a list before delegating to the original `AsyncMock`. The Code agent must call `client.beta.chat.completions.parse(messages=..., ...)` with `messages` as a keyword argument for the capture to work.

**Group 4 (deduplication) uses `chunk_size=100, chunk_overlap=50`** with a ~500-char text: this reliably produces multiple overlapping chunks. The mock returns the same triple (`"alice"/"works-at"/"acme corp"` — already lowercase) from every chunk. After normalization+deduplication the graph must have exactly 1 edge. If the Code agent uses a different default chunk_size or the chunking algorithm changes significantly, this test may need the text length adjusted.

**Group 7 uses two tests**: `test_cli_extract_aborts_when_user_declines_confirmation` patches `kgb.cli.run_pipeline` to raise `click.Abort` (simulates abort path quickly). `test_cli_extract_aborts_when_confirmation_prompt_receives_n` patches `openai.AsyncOpenAI` and uses `input="n\n"` with `CliRunner` to exercise the full real confirmation path. The Code agent must import `run_pipeline` in `cli.py` as `from kgb.pipeline import run_pipeline` (or similar) for the `patch("kgb.cli.run_pipeline", ...)` to work correctly.

**Group 9 (--verbose) captures logging level via side_effect**: The test patches `kgb.cli.run_pipeline` with an async side-effect function that records `logging.getLogger().level` at call time, then checks it equals `logging.DEBUG`. The Code agent must call `logging.basicConfig(level=logging.DEBUG, force=True)` (or equivalent) *before* calling `asyncio.run(run_pipeline(...))` in the `extract` handler for the level to be set when `run_pipeline` is entered. The test resets the root logger level to `WARNING` at the end to avoid bleeding into subsequent tests.

**`README.md` updated**: `test_pipeline.py` added to the codebase layout in `tests/`.

## F07 — Test-writer notes (retry 2)

**No new tests required**: plan-2 is a targeted fix to `pipeline.py` adding contextual
progress text (`"chunk X/Y in document A/B"`) via `rich_progress.update()` inside
`_extract_with_progress`. All 202 existing tests pass `progress=False`, which bypasses
the Rich code path entirely. There is no practical way to unit-test the progress bar
description string without instantiating a real Rich terminal, which is outside the
project's test scope. The Code agent should verify `uv run pytest tests/` (202 pass)
and `uv run ty check src/kgb/` (clean) after making the change described in plan-2.md.

## F07 — Implementation notes

**Click `mix_stderr` compatibility**: The test file (`test_pipeline.py`) uses `CliRunner(mix_stderr=False)`, which is available in Click 8.0–8.1.x but was removed in Click 8.2+. The `pyproject.toml` originally specified `click>=8.3.1` (which lacks `mix_stderr`). The constraint was updated to `click>=8.1.0,<8.2` to restore compatibility. Click 8.1.x is a stable, well-supported series; no functionality was lost. Future agents should be aware of this pin if upgrading Click.

**`pipeline.py` structure**: `run_pipeline()` is a single async function that handles all six pipeline stages in sequence. The `confirm=False` and `progress=False` kwargs allow tests to bypass Click's stdin prompt and Rich's terminal output respectively. The production path in `cli.py` passes both as `True`.

**`contextlib.nullcontext()` for no-op progress**: When `progress=False`, a `contextlib.nullcontext()` is used as a drop-in replacement for the Rich `Progress` context manager. This avoids an `if progress:` branch inside the async extraction code and keeps the coroutine-building loop uniform.

**Entity/relationship type passing**: Click tuples (`tuple[str, ...]`) are converted to `list[str] | None` before being passed to `extract_triples`. An empty tuple is converted to `None` to signal "unconstrained" to `build_extraction_prompt`, consistent with the F04 notes.

## F08 — Testing & Documentation

**Prior agents already wrote comprehensive tests for normalization, deduplication, graph construction, and the pipeline integration**: `test_normalization.py` (19 tests), `test_deduplication.py` (16 tests), `test_graph.py` (34 tests), `test_extraction.py` (33 tests), `test_pipeline.py` (19 tests), and `test_ingestion.py` (31 tests). All 202 tests pass. `uv run ty check src/kgb/` is clean.

**`test_chunking.py` is the only empty test file**: It was pre-scaffolded as an empty stub. The plan for F08 populates it with focused unit tests for `chunk_text` and the private `_snap_to_boundary` helper (Groups A–D in plan-1.md). These tests are additive — they do not duplicate the 23 chunking tests already in `test_ingestion.py`.

**Testing `_snap_to_boundary` directly is intentional**: The boundary-snap algorithm has 4 priority levels (paragraph → sentence → whitespace → hard cut) and is non-trivial. Direct unit tests provide much clearer failure feedback than inferring boundary behaviour through `chunk_text` output. Import it as `from kgb.ingestion.chunking import _snap_to_boundary`.

**README `--verbose` flag gap**: The CLI usage block in `README.md` does not include `--verbose` / `-v`, even though it was implemented in F07. The F08 Code agent must add it to the usage example. No other README changes are required (pipeline.py and test_pipeline.py are already listed in the codebase layout from the F07 commit).

**Known pre-existing type annotation issues (do not fix)**:
- `tests/test_cli.py` annotates `tmp_path` as `"pytest.TempPathFactory"` (should be `pathlib.Path`) — 8 `ty` diagnostics. Cannot modify per AGENTS.md.
- `src/kgb/pipeline.py` line 158–159: `task_id` is possibly unbound per LSP, but `ty check` passes clean because the guard `if progress and rich_progress is not None:` at line 137 is equivalent. Not a real bug.

## F08 — Tests (test-writer notes)

**`tests/test_chunking.py` has been populated** with 19 tests across 4 groups (A–D) as
specified in plan-1.md. All 19 tests pass immediately (the chunking code was fully
implemented in F03). Together with the 23 chunking tests already in `test_ingestion.py`,
this brings focused `chunk_text` + `_snap_to_boundary` coverage to 42 tests with no
duplication.

**`_snap_to_boundary` direct tests (Group A)**: The 10 Group A tests import the private
function directly via `from kgb.ingestion.chunking import _snap_to_boundary`. The Code
agent does not need to do anything special for these tests — the function already exists
and its behaviour is fully specified in the docstring.

**Boundary-window cap verified (B1)**: `test_chunk_text_large_overlap_boundary_window_capped_at_200`
asserts the first chunk ends at exactly offset 352 when `chunk_overlap=300` (window capped
at 200) and a `\n\n` sits 150 chars before the tentative end. If `_MAX_BOUNDARY_SEARCH` is
ever changed from 200, this test will need adjustment.

**Contiguity assertion (B4)**: `test_chunk_text_zero_overlap_consecutive_chunks_are_contiguous`
verifies `chunks[i+1].char_start == chunks[i].char_end` for every pair with `chunk_overlap=0`.
This is only true when boundary-snapping does not occur (text has no whitespace/punctuation
within the window) — the test uses lowercase alphabet repeated text which has no boundary
characters, ensuring hard-cut behaviour.

**`_SOURCE` constant**: Tests that don't need a real filesystem path use
`_SOURCE = FilePath("test_doc.txt")` as a module-level constant to keep test bodies
concise. The Code agent should not be confused by the absence of `tmp_path` fixtures in
`test_chunking.py` — `FilePath` is just a `NewType(str)` and no actual file is read.

**README `--verbose` gap fixed**: The `README.md` usage block now shows
`[--verbose]` as an optional flag, matching the F07 implementation in `cli.py`.

# Dev Notes

## F01 — Project Scaffolding & Configuration

**CLI framework**: `click` was chosen (over `argparse`) because it was already declared as a dependency and is better suited for the `kgb extract` subcommand pattern.

**Env var validation timing**: `OPENAI_API_KEY` and `OPENAI_BASE_URL` are validated inside the `extract` command handler (not at module import time). This ensures `kgb --help` and `kgb extract --help` work even when env vars are unset — conventional CLI behaviour.

**`pyproject.toml` build system**: A `[build-system]` section using `hatchling` must be present for `uv pip install -e .` (editable install) to work reliably. This must be added if missing.

**`--concurrency` argument**: Declared on the `extract` subcommand (default: 5) even in this scaffold, matching the README usage example. Downstream agents implementing pipeline wiring (F07) should use this value to configure the `asyncio.Semaphore`.

**Stub behaviour**: The `extract` command body (when called with valid args/env vars) should print a placeholder message and exit 0 in this scaffold — not raise `NotImplementedError` — to avoid breaking smoke tests in later features.

The default should be set to --concurrency 1.

## F01 — Tests (test-writer notes)

**`tests/test_cli.py` is the new test file** for F01. It uses `click.testing.CliRunner` (in-process, no subprocess). The package (`kgb`) must be installed in editable mode before tests can be collected — run `uv pip install -e .` if you see `ModuleNotFoundError: No module named 'kgb'`.

**`[build-system]` is missing from `pyproject.toml`**: The plan requires the Code agent to add it (using `hatchling`). Without it, `uv pip install -e .` may not be reliable across all uv versions. Add this section early in your F01 implementation.

**Env-var tests use `patch.dict("os.environ", ..., clear=True)`**: This wipes the entire environment inside the test scope so outcomes are independent of the developer's real env vars. The Code agent's `extract` command must read `OPENAI_API_KEY` and `OPENAI_BASE_URL` from `os.environ` at invocation time (not at module import time) for these patches to take effect correctly.

**`--concurrency` default discrepancy**: `dev_notes.md` has a note saying the default should be 1, but the plan specifies 5 and the README usage example shows 5. The test in `test_cli.py` currently validates against the plan value (5). If the Code agent changes this to 1, the test `test_extract_explicit_defaults_do_not_cause_parse_error` will still pass (it just passes `--concurrency 5` explicitly), but the intent of "default is 5" tests only check that no parse error occurs — they do not assert the numeric default value. The Code agent should clarify this discrepancy and update tests if needed.

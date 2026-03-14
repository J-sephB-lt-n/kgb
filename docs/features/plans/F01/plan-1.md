# Plan: F01 — Project Scaffolding & Configuration

## Goal

Implement the foundational project scaffolding so that the `kgb` CLI command is registered, importable, and produces a working `--help` output. This establishes the entry point and environment validation (crashing with a clear error if `OPENAI_API_KEY` or `OPENAI_BASE_URL` are absent) without yet implementing any pipeline logic.

At the end of this feature, the testable outcome is: running `kgb --help` works and running `kgb extract --help` works.

---

## Files to Create or Modify

| File | Action | Notes |
|---|---|---|
| `pyproject.toml` | **Modify** | Already exists with correct dependencies and entry point. Verify `[build-system]` section is present (required for `uv pip install -e .`). Add if missing. |
| `src/kgb/__init__.py` | **Modify** | Add package-level docstring only (no logic yet). |
| `src/kgb/cli.py` | **Modify** | Implement the `cli` Click group and the `extract` subcommand with all arguments declared but pipeline not yet wired (raise `NotImplementedError` or print a placeholder). Include env var validation at startup. |
| `tests/test_cli.py` | **Create** | Unit tests for CLI argument parsing and env var validation (using Click's `CliRunner`). |

All other files (`models.py`, `ingestion/`, `extraction/`, `postprocessing/`, `output/`) are left as empty scaffolds — they will be filled in subsequent features.

---

## Design Decisions

### 1. CLI framework: `click` (not `argparse`)

**Decision**: Use `click` (already declared as a dependency in `pyproject.toml`).

**Justification**: `click` is more ergonomic for subcommand patterns (`kgb extract ...`), provides built-in `--help` generation, and supports `nargs=-1` for multi-value options like `--input`. The PRD listed `click` or `argparse` as TBD; since `click` is already in the dependencies, this is the appropriate choice.

### 2. Environment variable validation in `cli.py`

**Decision**: Validate `OPENAI_API_KEY` and `OPENAI_BASE_URL` at the start of the `extract` command (not at module import time).

**Justification**: Checking at command invocation (not at import) means `kgb --help` and `kgb extract --help` still work even when env vars are not set. This is the conventional CLI behaviour. The validation raises a `click.UsageError` with a clear message (not a raw Python exception), which gives a clean user-facing error.

### 3. `--concurrency` argument

**Decision**: Include `--concurrency` as a CLI argument in the `extract` command (defaulting to 5), matching the README usage example.

**Justification**: The README shows `--concurrency 5` in the usage example. This is the right place to declare it even though the pipeline is not yet wired. It establishes the API contract for downstream agents.

### 4. `--output` path handling

**Decision**: Accept `--output` as a `click.Path()` (not `click.File`). The actual file writing is done by a later feature (`F06`/`F07`).

**Justification**: Using `click.Path()` avoids opening a file handle prematurely and is cleaner for the scaffolded stub.

### 5. `pyproject.toml` build system

**Decision**: Add a `[build-system]` table using `hatchling` if it is not already present.

**Justification**: Without a build backend, `uv pip install -e .` (editable install) fails. This is needed for `kgb --help` to work in the dev environment. `hatchling` is the standard build backend for `uv`-managed projects.

---

## Tests to Write

All tests go in `tests/test_cli.py` and use Click's `CliRunner` to invoke the CLI without spawning a subprocess. Tests must complete in under 1 second each.

### Test group 1: `kgb --help`
- Invoking `kgb --help` exits with code 0.
- The output contains the word `extract`.

### Test group 2: `kgb extract --help`
- Invoking `kgb extract --help` exits with code 0.
- The output contains `--input`, `--output`, `--model`, `--entities`, `--relationships`, `--chunk-size`, `--chunk-overlap`, `--concurrency`.

### Test group 3: Environment variable validation
- Invoking `kgb extract` **without** `OPENAI_API_KEY` set results in a non-zero exit code and an error message that mentions `OPENAI_API_KEY`.
- Invoking `kgb extract` **without** `OPENAI_BASE_URL` set (but `OPENAI_API_KEY` is set) results in a non-zero exit code and an error message that mentions `OPENAI_BASE_URL`.
- These tests must mock/override the environment so they are deterministic regardless of the developer's actual env vars.

### Test group 4: Argument defaults
- When all required args and env vars are supplied, the command does not crash on argument parsing (even if the pipeline raises `NotImplementedError` internally — catch that and consider it a pass for arg-parsing tests).
- Default values for `--chunk-size` (4000), `--chunk-overlap` (500), `--concurrency` (5) are correctly applied.

---

## Risks and Ambiguities

### Ambiguity 1: Does `pyproject.toml` already have a build system?

**Observation**: The existing `pyproject.toml` does not include a `[build-system]` table (based on the read output). Without it, `uv sync` may still install the project in editable mode depending on the `uv` version, but it is not guaranteed.

**Assumption**: Add a `[build-system]` section using `hatchling` as the build backend. This is safe, additive, and consistent with the `uv` ecosystem.

### Ambiguity 2: What should the `extract` command do when invoked in this scaffold?

**Interpretation A**: Raise `NotImplementedError` — will produce a Python traceback.

**Interpretation B**: Print a "Not yet implemented" message and exit cleanly.

**Assumption**: Print a placeholder message and exit with code 0 for now. The Code agent implementing this feature should leave the pipeline wiring as a stub — it will be replaced by `F07`. The `NotImplementedError` path would break end-to-end smoke tests in later features.

### Ambiguity 3: Should `--input` accept multiple files?

**Answer**: Yes. Per the PRD (FR-1) and the README usage example, `--input` accepts one or more files. Use `click.argument` with `nargs=-1` or `click.option` with `multiple=True`. The recommended approach is `click.option('--input', multiple=True, required=True, type=click.Path(exists=True))` to get proper `--help` output.

# Dev Notes

## F01 — Project Scaffolding & Configuration

**CLI framework**: `click` was chosen (over `argparse`) because it was already declared as a dependency and is better suited for the `kgb extract` subcommand pattern.

**Env var validation timing**: `OPENAI_API_KEY` and `OPENAI_BASE_URL` are validated inside the `extract` command handler (not at module import time). This ensures `kgb --help` and `kgb extract --help` work even when env vars are unset — conventional CLI behaviour.

**`pyproject.toml` build system**: A `[build-system]` section using `hatchling` must be present for `uv pip install -e .` (editable install) to work reliably. This must be added if missing.

**`--concurrency` argument**: Declared on the `extract` subcommand (default: 5) even in this scaffold, matching the README usage example. Downstream agents implementing pipeline wiring (F07) should use this value to configure the `asyncio.Semaphore`.

**Stub behaviour**: The `extract` command body (when called with valid args/env vars) should print a placeholder message and exit 0 in this scaffold — not raise `NotImplementedError` — to avoid breaking smoke tests in later features.

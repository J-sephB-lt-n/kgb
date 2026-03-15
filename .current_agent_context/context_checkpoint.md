# Context Checkpoint: Graph Visualisation Feature (`kgb visualise`)

## 1. High-Level Task Summary

- **Problem:** `kgb extract` produces a NetworkX node-link JSON graph, but there is no way to explore it interactively without a separate frontend project.
- **Why:** Close the gap between graph generation and graph exploration; enable immediate interactive analysis from a single CLI command.
- **Intended outcome:** A new `kgb visualise --input <graph.json> --output <graph.html>` CLI subcommand that produces a fully self-contained, offline-capable, interactive HTML file with a D3.js force-directed graph explorer.

---

## 2. Current Phase

**Phase: execute** — TDD test files have been written (all failing). Implementation has not yet begun. The next step is to write the implementation code to make the tests pass.

---

## 3. Requirements (Explicit + Implied)

### Confirmed Requirements (from requirements doc + user Q&A)

- CLI subcommand: exactly `kgb visualise` (British spelling)
- Arguments: `--input` (required) and `--output` (required); no defaults, no derived paths
- Input: only accepts `kgb extract` output format (NetworkX node-link JSON)
- Output: single self-contained `.html` file — no CDN, no external deps, all scripts/styles/data embedded
- Force-directed graph using **D3.js v7** (embedded inline, minified)
- Features: node dragging, pan/zoom, always-visible node labels, node hover metadata, edge hover provenance, search + highlight
- Search behaviour: case-insensitive substring match; a node is highlighted if the query appears anywhere in `{node_id}`, or in `{node_id} :: {relationship}` for any edge where this node is subject or object (either direction)
- Highlight style: **bold ring + bright colour** on matched nodes; unmatched nodes remain normal
- Input validation: on schema failure, exit non-zero with a clear actionable message listing all issues

### Assumptions Made

- `links` key is used (not `edges`) — the output from `write_graph` sets `data["links"] = data["edges"]` so both exist; we validate against `links`
- Node `type` field is optional (may be absent or null) — valid in both cases
- Extra fields on nodes or provenance are tolerated (forward compat)
- `directed: true` and `multigraph: true` are required (kgb extract always produces these)
- Node `id` must be a non-empty string

### Constraints

- **Architectural:** NFR-VIS-04 — implementation must separate CLI wiring, schema validation, and HTML generation into distinct modules
- **Security:** NFR-VIS-05 — all graph-derived strings must be safely escaped before insertion into HTML/JS; data embedded via `json.dumps` (which escapes correctly)
- **Performance:** NFR-VIS-01 — must handle up to 1,000 nodes / 3,000 edges interactively
- **Compatibility:** offline in modern major browsers; cross-platform generation
- **Tests:** no test may take more than 1 second; no existing tests may be modified or deleted
- **Python:** 3.13+ (project uses 3.14 in practice)
- **Module length:** >500 lines is a warning; >1000 lines requires justification
- **No relative path logic** (`Path(__file__).parent...` is a code smell per AGENTS.md) — use `importlib.resources` or `pathlib` relative to the package for template loading

---

## 4. Relevant Files

### New files to create (not yet written)

| File | Purpose |
|---|---|
| `/home/josephbbolton/experiments/kgb/src/kgb/visualisation/__init__.py` | Package init |
| `/home/josephbbolton/experiments/kgb/src/kgb/visualisation/validator.py` | `validate_graph_json(data: dict) -> None` — strict schema validation, raises `ValueError` with all issues |
| `/home/josephbbolton/experiments/kgb/src/kgb/visualisation/renderer.py` | `render_html(graph_data: dict) -> str` — renders Jinja2 template with embedded D3 + JSON-escaped graph data |
| `/home/josephbbolton/experiments/kgb/src/kgb/visualisation/templates/graph.html.j2` | Jinja2 template: full D3.js v7 force graph with drag, pan/zoom, labels, hover tooltips, search |
| `/home/josephbbolton/experiments/kgb/src/kgb/visualisation/static/d3.v7.min.js` | D3.js v7 minified source embedded by renderer |

### New test files (already written, all currently failing)

| File | Purpose |
|---|---|
| `/home/josephbbolton/experiments/kgb/tests/test_visualisation_validator.py` | 35 tests for `validate_graph_json` |
| `/home/josephbbolton/experiments/kgb/tests/test_visualisation_renderer.py` | 20 tests for `render_html` |
| `/home/josephbbolton/experiments/kgb/tests/test_visualisation_cli.py` | 13 tests for `kgb visualise` CLI |

### Existing files to modify

| File | Change needed |
|---|---|
| `/home/josephbbolton/experiments/kgb/src/kgb/cli.py` | Add `visualise` subcommand wired to validator + renderer |
| `/home/josephbbolton/experiments/kgb/README.md` | Add `kgb visualise` usage section |

### Existing files for reference (do not modify)

| File | Relevance |
|---|---|
| `/home/josephbbolton/experiments/kgb/src/kgb/output/graph.py` | Defines the JSON schema produced by `kgb extract`; `write_graph` sets both `edges` and `links` keys |
| `/home/josephbbolton/experiments/kgb/src/kgb/models.py` | Domain models (`Provenance`, `Entity`, `Triple`) — provenance schema matches validator expectations |
| `/home/josephbbolton/experiments/kgb/pyproject.toml` | Dependencies — `jinja2>=3.0` already added via `uv add jinja2` |
| `/home/josephbbolton/experiments/kgb/output/graph.json` | Real production graph output — useful for manual testing |
| `/home/josephbbolton/experiments/kgb/docs/features/graph_visualisation/requirements.md` | Full feature requirements spec |

---

## 5. Architectural Context

### Principles followed

- **Thin CLI layer:** `cli.py` only wires args, reads file, calls `validate_graph_json`, calls `render_html`, writes file — no logic
- **Separation of concerns:** validator, renderer, and template are separate modules (NFR-VIS-04)
- **Fail-fast:** invalid input exits non-zero immediately with all issues listed; no partial output written
- **Security via json.dumps:** all graph data embedded in HTML via `json.dumps(graph_data)` inside a `<script>` block — this safely escapes `<`, `>`, `&`, `"` within JSON strings
- **No CDN:** D3.js v7 minified source stored as a static file within the package and embedded inline at render time

### Template loading pattern

- Use `importlib.resources` (Python 3.9+ `files()` API) to locate the template and static files relative to the package — **not** `Path(__file__).parent` chains (banned by AGENTS.md)
- Jinja2 `Environment` with `loader=PackageLoader("kgb.visualisation", "templates")`

### Graph JSON schema (from `write_graph`)

```json
{
  "directed": true,
  "multigraph": true,
  "graph": {},
  "nodes": [{"id": "entity_name", "type": "string|null"}],
  "edges": [...],
  "links": [
    {
      "source": "entity_a",
      "target": "entity_b",
      "relationship": "label",
      "key": 0,
      "provenance": {
        "source_file": "notes.md",
        "chunk_start": 0,
        "chunk_end": 4000
      }
    }
  ]
}
```

Note: `key` field added by NetworkX for multigraph edges — validator must tolerate it.

---

## 6. Task Decomposition Status

| Step | Status | Notes |
|---|---|---|
| Add `jinja2` dependency | **Complete** | `uv add jinja2` done; jinja2==3.1.6 installed |
| Write validator tests | **Complete** | 35 tests in `test_visualisation_validator.py` |
| Write renderer tests | **Complete** | 20 tests in `test_visualisation_renderer.py` |
| Write CLI tests | **Complete** | 13 tests in `test_visualisation_cli.py` |
| Implement `validator.py` | **Not started** | |
| Download/store D3.js v7 minified | **Not started** | Fetch from `https://cdn.jsdelivr.net/npm/d3@7/dist/d3.min.js` at dev time only |
| Implement `renderer.py` | **Not started** | Depends on D3.js asset and template |
| Create `graph.html.j2` template | **Not started** | Depends on D3.js being available |
| Wire `visualise` in `cli.py` | **Not started** | Depends on validator + renderer |
| Full test suite green | **Not started** | |
| `uv run ty check` clean | **Not started** | |
| Update `README.md` | **Not started** | |
| Commit to git | **Not started** | |

---

## 7. Decisions Made

| Decision | Choice | Rationale | Alternatives considered |
|---|---|---|---|
| Template engine | Jinja2 | Clean separation of Python and HTML/JS; already a natural fit | Python f-strings (messy for large HTML) |
| D3.js delivery | Embed minified source inline | FR-VIS-03 mandates fully offline; no CDN allowed | CDN (violates requirements) |
| D3.js version | v7 | Requirements doc explicitly recommends D3.js; v7 is current stable | v6 (older API) |
| `--output` default | No default; always required | User decision — explicit is clearer | Derive from `--input` filename |
| Search matching scope | Any edge in either direction | User decision — substring in subject, object, or relationship | Subject-only |
| Highlight style | Bold ring + bright colour | User decision | Size pulse; fill colour change |
| Search field | `{node_id} :: {relationship}` pattern for each edge | User decision | node id only; all fields |
| Error reporting | Collect all issues, raise single `ValueError` with full list | Actionable for users; FR-VIS-02 | Raise on first error |
| Template loading | `PackageLoader("kgb.visualisation", "templates")` | Avoids `Path(__file__).parent` anti-pattern from AGENTS.md | `FileSystemLoader` with `Path(__file__).parent` |

---

## 8. File Changes Made

| File | Change | Notes |
|---|---|---|
| `pyproject.toml` | `jinja2>=3.0` added to `dependencies` | Done via `uv add jinja2`; also added `markupsafe==3.0.3` transitively |
| `tests/test_visualisation_validator.py` | Created (new) | TDD — all tests currently failing (module not yet implemented) |
| `tests/test_visualisation_renderer.py` | Created (new) | TDD — all tests currently failing |
| `tests/test_visualisation_cli.py` | Created (new) | TDD — all tests currently failing |

No production code has been modified yet.

---

## 9. Test Status (TDD Compliance)

- **Tests written first:** Yes — all 68 tests written before any implementation
- **Tests skipped:** None
- **Test modifications:** None (existing tests untouched)
- **Known weaknesses:**
  - `test_render_html_graph_data_is_valid_json_in_output` uses a regex to find `GRAPH_DATA` — implementation must name the JS variable exactly `GRAPH_DATA` (const/var/let/window.GRAPH_DATA)
  - Security test for quotes checks either raw presence or JSON-encoded presence — implementation must embed data via `json.dumps` to pass
  - No tests for large graph performance (NFR-VIS-01) — manual verification only
  - No cross-browser rendering tests — manual only
- **Test performance:** all tests are in-memory; no I/O except CLI tests which use `tmp_path`; all should complete well under 1 second

---

## 10. Known Issues / Risks

- **D3.js file size:** D3.js v7 minified is ~270KB. Embedding inline makes every generated HTML file ~270KB minimum. Acceptable per requirements (self-contained mandate).
- **`PackageLoader` requires `kgb.visualisation` to be installed as a package** — must ensure `__init__.py` exists and `templates/` is included in the package (may need `[tool.hatch.build]` or similar in `pyproject.toml` if templates aren't auto-included).
- **Pre-existing LSP errors** in `tests/test_cli.py`, `tests/test_models.py`, and `src/kgb/pipeline.py` — these are not caused by this feature and should not be introduced or worsened.
- **`key` field in links:** NetworkX adds a `key` integer to each link in the multigraph JSON. The validator must not reject links that contain this field (treat unknown fields as tolerated).
- **Large graphs (1000 nodes / 3000 edges):** D3 force simulation may be slow without tuning. Alpha decay, collision force, and charge strength need sensible defaults in the template.
- **Always-visible labels at scale:** with 1000 nodes, label overlap will be severe. The requirements acknowledge this as a known issue (section 3.3) but require labels by default anyway.

---

## 11. Open Questions for the User

None currently open. All clarification questions were answered during planning.

---

## 12. Recommended Next Actions

The next developer should implement in this order:

1. **Create `src/kgb/visualisation/__init__.py`** (empty package init)

2. **Implement `src/kgb/visualisation/validator.py`**
   - Public function: `validate_graph_json(data: object) -> None`
   - Collect all issues into a `list[str]`, raise `ValueError("\n".join(issues))` if non-empty
   - Validate: top-level is dict; required keys present; `directed=True`, `multigraph=True`; `nodes` and `links` are lists; each node is a dict with non-empty string `id`; each link is a dict with string `source`, `target`, non-empty string `relationship`, dict `provenance` with string `source_file` and int `chunk_start`/`chunk_end`
   - Run: `uv run pytest tests/test_visualisation_validator.py` — should go green

3. **Download D3.js v7 minified** to `src/kgb/visualisation/static/d3.v7.min.js`
   - Source URL (dev-time fetch only): `https://cdn.jsdelivr.net/npm/d3@7/dist/d3.min.js`
   - This file will be read by `renderer.py` and embedded inline in the HTML

4. **Create `src/kgb/visualisation/templates/graph.html.j2`**
   - Variables injected by renderer: `graph_data_json` (JSON string), `d3_source` (raw JS string)
   - Must contain: `<!DOCTYPE html>`, `<html>`, `<head>`, `<body>`, `<svg>`, `<input type="text">` for search
   - `const GRAPH_DATA = {{ graph_data_json | safe }};` embedded in a `<script>` block
   - D3 source embedded as `<script>{{ d3_source | safe }}</script>`
   - Force simulation with: `forceLink`, `forceManyBody`, `forceCenter`, `forceCollide`
   - Node drag via `d3.drag()`; pan/zoom via `d3.zoom()` on the SVG
   - Always-visible `<text>` labels on each node
   - Tooltip `<div>` shown on node mouseover (display node id + type)
   - Tooltip shown on edge mouseover (display relationship + provenance fields)
   - Search input: on input event, case-insensitive substring match against `{node_id}` and `{node_id} :: {relationship}` for each connected edge; matched nodes get a bold ring (stroke-width + contrasting stroke colour); clearing input removes highlights

5. **Implement `src/kgb/visualisation/renderer.py`**
   - Public function: `render_html(graph_data: dict) -> str`
   - Load D3 source using `importlib.resources.files("kgb.visualisation").joinpath("static/d3.v7.min.js").read_text(encoding="utf-8")`
   - Use `jinja2.PackageLoader("kgb.visualisation", "templates")` + `jinja2.Environment(autoescape=False)` (autoescape off because we control the JSON embedding via `json.dumps`)
   - Pass `graph_data_json=json.dumps(graph_data)` and `d3_source=d3_source` to template
   - Run: `uv run pytest tests/test_visualisation_renderer.py` — should go green

6. **Wire `visualise` into `src/kgb/cli.py`**
   - Add `@cli.command()` with `--input` (required, `click.Path(exists=True)`) and `--output` (required, `click.Path()`)
   - Read input file → `json.loads` → `validate_graph_json` (catch `ValueError`, print message, `sys.exit(1)`) → `render_html` → write to output path → print success message mentioning output path
   - Run: `uv run pytest tests/test_visualisation_cli.py` — should go green

7. **Run full test suite:** `uv run pytest tests/` — fix any regressions

8. **Run type checker:** `uv run ty check` — fix any type errors

9. **Update `README.md`** — add `kgb visualise` usage section

10. **Commit to git**

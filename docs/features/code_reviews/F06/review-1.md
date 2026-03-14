# Code Review: Graph Construction & Output (Review 1)

## Summary

This review covers the implementation of F06 (Graph Construction & Output) comprising
`src/kgb/output/graph.py` and `src/kgb/output/__init__.py`. The implementation is correct,
clean, well-documented, and fully consistent with both the feature plan and the PRD (FR-7).
All 183 tests pass, type checking is clean, and the feature works as specified. **Verdict: PASS.**

---

## Test Suite Results

Command: `uv run pytest tests/`

```
============================= test session starts ==============================
platform linux -- Python 3.14.3, pytest-9.0.2, pluggy-1.6.0
asyncio: mode=Mode.AUTO

collected 183 items

... (183 tests) ...

============================= 183 passed in 8.59s ==============================
```

- **Total**: 183 passed, 0 failed
- Breakdown: 19 F01 + 20 F02 + 31 F03 + 33 F04 + 45 F05 + 34 F06 + 1 stub
- No failures.

---

## Application Verification Results

### CLI regression check

`kgb --help` and `kgb extract --help` both work correctly without env vars set, confirming
all prior features remain intact.

### F06 manual verification

Ran a Python script using the project's virtual environment to directly exercise the new
functions:

1. **`build_graph([])` → empty graph**: `number_of_nodes() == 0`, `number_of_edges() == 0`,
   `isinstance(g, nx.MultiDiGraph)`, `is_directed()`, `is_multigraph()` — all correct.

2. **`build_graph([triple])` → single-triple graph**: 2 nodes (`"alice"`, `"bob"`), 1 edge.
   Edge carries `"relationship": "knows"` (flat) and `"provenance": {"source_file": ...,
   "chunk_start": ..., "chunk_end": ...}` (nested dict). Provenance fields do NOT appear as
   flat edge attributes.

3. **`write_graph(graph, path)` → JSON file**: File is created. JSON is valid and contains
   `"directed": true`, `"multigraph": true`, `"nodes"`, `"links"`, `"graph"` keys. Each
   link has `"source"`, `"target"`, `"relationship"`, and `"provenance"` (nested dict).

4. **Round-trip via `nx.node_link_graph(data)`**: Loaded graph has the same node and edge
   counts as the original; `is_directed()` and `is_multigraph()` survive the round-trip.

5. **`FilePath` NewType serialization**: `FilePath("my_file.txt")` serializes to the plain
   string `"my_file.txt"` in the JSON output — correct.

Sample output JSON structure (excerpt):
```json
{
  "directed": true,
  "multigraph": true,
  "graph": {},
  "nodes": [
    {"type": "person", "id": "alice"},
    {"type": "organization", "id": "acme"}
  ],
  "edges": [
    {
      "relationship": "works-at",
      "provenance": {"source_file": "notes.md", "chunk_start": 0, "chunk_end": 500},
      "source": "alice",
      "target": "acme",
      "key": 0
    }
  ],
  "links": [ ... same list ... ]
}
```

All verifications passed. No regressions observed.

---

## Findings

### 1. Architecture

- **Severity**: Info
- **Status**: PASS
- **Details**: `src/kgb/output/graph.py` and `src/kgb/output/__init__.py` are placed in the
  correct locations per the documented codebase layout (`README.md` lines 66-68). The two-
  function API (`build_graph` / `write_graph`) matches the plan design decision §5 and
  allows F07 to read node/edge counts between construction and serialization. Clean module
  boundaries maintained.

### 2. Code correctness

- **Severity**: Info
- **Status**: PASS
- **Details**: `build_graph` correctly constructs an `nx.MultiDiGraph` where each `Triple`
  becomes one directed edge, entity names are node IDs, `entity_type` is stored under the
  `"type"` node attribute with first-seen-wins semantics (`src/kgb/output/graph.py:57-62`),
  and provenance is stored as a nested dict (`graph.py:65-76`) matching PRD FR-7 exactly.
  `write_graph` uses `nx.node_link_data()` and adds a `"links"` alias for D3.js
  compatibility (`graph.py:106`). The `README.md` codebase layout has been updated to list
  `test_graph.py` (line 79), satisfying the plan's update requirement.

### 3. Code pragmatism

- **Severity**: Info
- **Status**: PASS
- **Details**: The implementation is compact (108 lines including module docstring).
  `build_graph` is a straightforward loop with `if node not in graph` guards for first-
  seen semantics. `write_graph` is a 4-line body. No over-engineering or unnecessary
  abstractions.

### 4. Conformist

- **Severity**: Info
- **Status**: PASS
- **Details**: Coding style, docstring format (Google-style with Args/Returns), type
  annotations (`list[Triple]`, `str | Path`), module-level docstring format, and
  `__init__.py` re-export pattern all match the conventions established in F04/F05. Import
  ordering (stdlib → third-party → local) is correct.

### 5. External documentation

- **Severity**: Info
- **Status**: PASS
- **Details**: `README.md` has been updated to list `test_graph.py` (line 79). The
  `dev_notes.md` F06 implementation notes (lines 167-171) document the dual-key approach
  and nested provenance decision for downstream agents. No contradiction with any formal
  documentation was found.

### 6. Internal documentation

- **Severity**: Info
- **Status**: PASS
- **Details**: The module-level docstring (`graph.py:1-13`) accurately describes both
  functions and the output format compatibility. `build_graph` has a complete docstring
  explaining node ID semantics, first-seen type wins, the nested provenance structure, and
  the no-deduplication contract (`graph.py:24-49`). `write_graph` explains the dual-key
  approach and cross-platform path handling (`graph.py:82-93`). Inline comments explain the
  non-obvious `data["links"] = data["edges"]` assignment (`graph.py:105-106`).

### 7. Robustness

- **Severity**: Low
- **Status**: PASS
- **Details**: The `assert isinstance(graph, nx.MultiDiGraph)` in `write_graph`
  (`graph.py:94`) is good defensive programming consistent with AGENTS.md guidance. Empty
  input is handled correctly (returns empty graph). `FilePath` (a `NewType(str)`) serializes
  transparently via `json.dumps`. One minor note: the `provenance_dict` is typed as
  `dict[str, object]` (`graph.py:65`) when `dict[str, str | int]` would be more precise
  (values are `source_file: str`, `chunk_start: int`, `chunk_end: int`). This does not
  affect runtime behaviour and `ty check` passes, so it is recorded as informational only.

### 8. Logical bugs

- **Severity**: Info
- **Status**: PASS
- **Details**: No logical bugs found. The `if subject_name not in graph` / `if object_name
  not in graph` guards (`graph.py:57-62`) correctly implement first-seen-wins semantics.
  The multigraph `add_edge` correctly creates parallel edges without merging. The
  `data["links"] = data["edges"]` line correctly aliases the same list object, so both keys
  point to the same data in memory (no copy required).

### 9. Fragile design

- **Severity**: Info
- **Status**: PASS
- **Details**: The dual-key approach (`data["links"] = data["edges"]`) is documented in
  `dev_notes.md` (lines 167-171) with rationale. The implementation note in `dev_notes.md`
  ensures future agents are aware of this behaviour. No fragile patterns identified.

### 10. Dead code

- **Severity**: Info
- **Status**: PASS
- **Details**: All imports are used (`json`, `Path`, `networkx`, `Triple`). Both public
  functions are exported from `__init__.py`. No commented-out code, unreachable paths, or
  orphaned utilities.

### 11. Other

- **Severity**: Info
- **Status**: PASS
- **Details**: The `"key"` field appears in each serialized link in the JSON output (e.g.
  `"key": 0`, `"key": 1`) because NetworkX includes edge keys in the serialization of a
  `MultiDiGraph`. This is standard, expected behaviour for NetworkX multigraph
  serialization and does not affect correctness for downstream D3.js or NetworkX consumers.
  No action required.

---

## Verdict

**PASS**

## Passing Requirements

All checks passed. No further action is required.

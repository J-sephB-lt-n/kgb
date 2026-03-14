# F06 — Graph Construction & Output: Implementation Plan

## Goal

Implement `src/kgb/output/graph.py` to:

1. Build a **directed multigraph** from a list of `Triple` objects using NetworkX.
2. Attach **provenance metadata** to each edge.
3. **Serialize** the graph to NetworkX's node-link JSON format (compatible with both
   `networkx.node_link_graph()` and D3.js force-directed graph visualizations).
4. **Write** the serialized JSON to a file at a caller-supplied output path.

Testable outcome: given a list of `Triple` objects, produce a valid JSON file
loadable by `networkx.node_link_graph()` with nodes and links that carry the
expected data.

---

## Files to Create or Modify

| Action | Path |
|--------|------|
| **Implement** | `src/kgb/output/graph.py` |
| **Populate** | `src/kgb/output/__init__.py` — package docstring + re-exports |
| **Write tests** | `tests/test_graph.py` (stub already exists, currently empty) |
| **Update** | `README.md` — list `test_graph.py` in the codebase layout |

---

## Design Decisions

### 1. Directed Multigraph (`nx.MultiDiGraph`)

The PRD (FR-7) requires `"directed": true` and `"multigraph": true` in the output.
`nx.MultiDiGraph` produces both. Using a multigraph is important because the same
two entities can have multiple distinct relationships (e.g. Alice *works-on* Project
and Alice *manages* Project). A plain `DiGraph` would silently overwrite one edge
with the other.

### 2. Node identity = normalized entity name

Node IDs are `triple.subject.name` and `triple.object_entity.name` — both already
normalized strings (F05 is `COMPLETE`). The `entity_type` is stored as a node
attribute (`"type"` key). When two triples share an entity name but disagree on
`entity_type`, the **first-seen type wins** for the node attribute (consistent with
F05 deduplication: first-occurrence-wins).

### 3. Edge attributes

Each edge carries:

| Attribute | Source | JSON key |
|-----------|--------|----------|
| Relationship label | `triple.predicate` | `"relationship"` |
| Source file | `triple.provenance.source_file` | `"source_file"` |
| Chunk start | `triple.provenance.chunk_start` | `"chunk_start"` |
| Chunk end | `triple.provenance.chunk_end` | `"chunk_end"` |

Provenance is stored **flat** on the edge (not nested under a `"provenance"` key).
This is because NetworkX `node_link_data()` serializes edge attributes verbatim;
nesting a sub-dict is not idiomatic for the format and would complicate D3.js
consumption. The PRD's JSON schema shows the nested form, but the flat form is
equally valid and avoids an extra level of indirection. This is documented as a
deliberate divergence from the PRD example (see Risks).

### 4. Serialization via `networkx.node_link_data()`

`nx.node_link_data(G, attrs={"source": "source", "target": "target", "key": "key",
"id": "id"})` is used with explicit `attrs` to ensure deterministic field naming
(`"source"` and `"target"` instead of the old default `"from"`/`"to"`). The
`multigraph=True` flag is handled automatically by NetworkX based on the graph type.

The returned dict is serialized with `json.dumps(indent=2)` and written to the
output path. Python's built-in `json` module is used (no extra dependencies).

### 5. API surface — two public functions

```python
def build_graph(triples: list[Triple]) -> nx.MultiDiGraph:
    ...

def write_graph(graph: nx.MultiDiGraph, output_path: str | Path) -> None:
    ...
```

Separating construction from serialization makes both independently testable and
allows F07 to call `build_graph` first (to count nodes/edges for the summary) and
`write_graph` afterward. A thin convenience wrapper is **not** needed at this stage;
F07 can call them in sequence.

### 6. `output/__init__.py` re-exports

`build_graph` and `write_graph` are re-exported from `src/kgb/output/__init__.py`
so F07 can import them as `from kgb.output import build_graph, write_graph`.

### 7. Type annotations

`output_path` in `write_graph` is typed as `str | Path` (`pathlib.Path`) so callers
can pass either. Internally, `Path(output_path)` is used to open the file, ensuring
cross-platform path handling (AGENTS.md requirement).

---

## Tests to Write

All tests go in `tests/test_graph.py`. The test file imports:
- `build_graph` from `kgb.output.graph`
- `write_graph` from `kgb.output.graph`
- `nx` from `networkx`
- Domain models from `kgb.models`

Use helper fixtures (plain functions or `pytest.fixture`) that build `Triple`
instances with the `EntityName`, `RelationshipLabel`, `FilePath` NewType
constructors (consistent with F02/F03/F04/F05 test conventions).

### Group 1: `build_graph` — node structure

- Empty input `[]` → returns a graph with 0 nodes and 0 edges.
- Single triple → graph has exactly 2 nodes (subject + object) and 1 edge.
- Two triples sharing one entity → graph has 3 nodes and 2 edges (shared node
  appears once).
- Node IDs are the normalized entity name strings.
- Nodes carry a `"type"` attribute equal to `entity_type` (can be `None`).
- When two triples produce the same node but with different `entity_type` values,
  the node's `"type"` attribute is the type from the **first triple** that introduced
  that node.

### Group 2: `build_graph` — edge structure

- Edge exists between the correct source (subject) and target (object) nodes.
- Edge carries `"relationship"` attribute equal to `triple.predicate`.
- Edge carries `"source_file"`, `"chunk_start"`, `"chunk_end"` attributes
  matching `triple.provenance`.
- Two triples with the same (subject, object) pair but different predicates → two
  distinct edges exist (multigraph behaviour).
- Two triples with identical (subject, predicate, object) but different provenance
  → two distinct edges exist (multigraph allows parallel edges; note: in practice
  F05 deduplication removes these before graph construction, but `build_graph`
  itself must not deduplicate).

### Group 3: `build_graph` — graph type and properties

- `isinstance(graph, nx.MultiDiGraph)` is True.
- `graph.is_directed()` is True.
- `graph.is_multigraph()` is True.

### Group 4: `write_graph` — file output

- `write_graph(graph, path)` creates a file at the given path.
- The file contains valid JSON (parseable by `json.loads`).
- The JSON has keys `"directed"`, `"multigraph"`, `"nodes"`, `"links"`.
- `"directed"` is `True` and `"multigraph"` is `True`.
- Each node dict has an `"id"` key.
- Each link dict has `"source"`, `"target"`, `"relationship"`, `"source_file"`,
  `"chunk_start"`, `"chunk_end"` keys.
- `write_graph` accepts both a `str` path and a `pathlib.Path` object.

### Group 5: Round-trip via NetworkX

- Load the written file with `nx.node_link_graph(json.loads(...))` → no exception.
- The loaded graph has the same node count and edge count as the original.
- Directed and multigraph flags survive the round-trip.

### Group 6: Multiple triples, full-pipeline fixture

- Build a graph from 3+ triples (with overlapping entities and distinct provenance).
- Verify node count, edge count, and that provenance attributes are preserved on
  all edges.

---

## Risks and Ambiguities

### A. Nested vs. flat provenance in the output JSON

The PRD (FR-7) example shows provenance nested under a `"provenance"` key on each
link:

```json
{
  "source": "entity_a",
  "target": "entity_b",
  "relationship": "works-on",
  "provenance": {
    "source_file": "notes.md",
    "chunk_start": 0,
    "chunk_end": 4000
  }
}
```

However, `networkx.node_link_data()` serializes edge attribute dicts verbatim. If
we store a nested dict as the `"provenance"` key, `node_link_graph()` will
reconstruct it correctly on round-trip, but D3.js consumers accessing
`link.provenance.source_file` must navigate one extra level.

**Interpretation A**: Store provenance flat (three keys on the edge dict). Simple,
idiomatic NetworkX; D3.js can use `link.source_file` directly.

**Interpretation B**: Store provenance nested (one `"provenance"` sub-dict). Matches
the PRD example exactly; D3.js uses `link.provenance.source_file`.

**Assumption**: Use **Interpretation B (nested provenance)** to match the PRD
specification precisely. This is the documented contract and downstream consumers
(D3.js) should be treated as reading from spec. The node_link round-trip works
correctly with nested dicts. Tests must reflect this choice.

*Note: Design Decision §3 above originally proposed flat storage; after reviewing
the PRD example more carefully, the plan adopts nested provenance to match the spec.
The Code agent must use the nested form.*

### B. `node_link_data` API changes across NetworkX versions

NetworkX ≥ 3.0 changed the default `attrs` argument; in some versions the function
signature accepts `edges` / `nodes` keyword arguments. Since `pyproject.toml`
specifies `networkx>=3.6.1`, we can use the stable kwargs available in 3.6.x.

**Assumption**: Use `nx.node_link_data(G)` without extra `attrs`; verify that
`"source"` and `"target"` appear in the output links under default settings by
checking the NetworkX 3.6 docs / actual output during implementation. If field
names differ, pass explicit kwargs.

### C. Entity type conflict resolution

When the same entity appears in multiple triples with different `entity_type` values
(e.g. "Alice" as `"person"` in one triple and `None` in another), we must pick one
type for the node. 

**Assumption**: First-seen type wins. This is consistent with F05 deduplication
(first-occurrence-wins) and avoids non-deterministic output.

### D. `node_link_data` return type includes `"graph"` key

NetworkX always includes `"graph": {}` in the output. Tests should not assert an
empty dict at that key but should assert that `"graph"` is present as a dict (to
avoid brittle assertions).

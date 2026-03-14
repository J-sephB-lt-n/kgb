"""Unit tests for F06 — Graph Construction & Output.

Tests cover:
- ``build_graph``: node structure, edge structure, graph type and properties
- ``write_graph``: file output, JSON schema, str/Path path types
- Round-trip via ``networkx.node_link_graph``
- Multi-triple full-pipeline fixture

All tests complete in under 1 second (no I/O beyond a small tmp file write).
"""

import json
from pathlib import Path

import networkx as nx
import pytest

from kgb.output.graph import build_graph, write_graph
from kgb.models import Entity, EntityName, FilePath, Provenance, RelationshipLabel, Triple


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_provenance(
    source_file: str = "doc.txt",
    chunk_start: int = 0,
    chunk_end: int = 100,
) -> Provenance:
    """Return a valid Provenance instance for use in tests."""
    return Provenance(
        source_file=FilePath(source_file),
        chunk_start=chunk_start,
        chunk_end=chunk_end,
    )


def _make_entity(name: str = "alice", entity_type: str | None = None) -> Entity:
    """Return a valid Entity instance for use in tests."""
    return Entity(name=EntityName(name), entity_type=entity_type)


def _make_triple(
    subject_name: str = "alice",
    predicate: str = "knows",
    object_name: str = "bob",
    subject_type: str | None = None,
    object_type: str | None = None,
    source_file: str = "doc.txt",
    chunk_start: int = 0,
    chunk_end: int = 100,
) -> Triple:
    """Return a valid Triple instance for use in graph tests."""
    return Triple(
        subject=_make_entity(name=subject_name, entity_type=subject_type),
        predicate=RelationshipLabel(predicate),
        object_entity=_make_entity(name=object_name, entity_type=object_type),
        provenance=_make_provenance(
            source_file=source_file,
            chunk_start=chunk_start,
            chunk_end=chunk_end,
        ),
    )


# ---------------------------------------------------------------------------
# Group 1: build_graph — node structure
# ---------------------------------------------------------------------------


def test_build_graph_empty_input_returns_graph_with_no_nodes_or_edges() -> None:
    """build_graph([]) returns a graph with 0 nodes and 0 edges."""
    graph = build_graph([])
    assert graph.number_of_nodes() == 0, "Empty input should produce a graph with no nodes"
    assert graph.number_of_edges() == 0, "Empty input should produce a graph with no edges"


def test_build_graph_single_triple_produces_two_nodes_and_one_edge() -> None:
    """A single triple produces exactly 2 nodes (subject + object) and 1 edge."""
    triple = _make_triple(subject_name="alice", object_name="bob")
    graph = build_graph([triple])
    assert graph.number_of_nodes() == 2, "Single triple should produce exactly 2 nodes"
    assert graph.number_of_edges() == 1, "Single triple should produce exactly 1 edge"


def test_build_graph_two_triples_sharing_one_entity_produces_three_nodes() -> None:
    """Two triples sharing one entity produce 3 distinct nodes (shared node appears once)."""
    triples = [
        _make_triple(subject_name="alice", predicate="knows", object_name="bob"),
        _make_triple(subject_name="bob", predicate="reports-to", object_name="charlie"),
    ]
    graph = build_graph(triples)
    assert graph.number_of_nodes() == 3, (
        "Two triples sharing 'bob' should produce 3 unique nodes"
    )
    assert graph.number_of_edges() == 2, "Two triples should produce 2 edges"


def test_build_graph_node_ids_are_entity_name_strings() -> None:
    """Node IDs in the graph are the normalized entity name strings."""
    triple = _make_triple(subject_name="alice", object_name="bob")
    graph = build_graph([triple])
    assert "alice" in graph.nodes, "Subject entity name 'alice' should be a node ID"
    assert "bob" in graph.nodes, "Object entity name 'bob' should be a node ID"


def test_build_graph_node_carries_type_attribute() -> None:
    """Each node carries a 'type' attribute equal to the entity_type (can be None)."""
    triple = _make_triple(
        subject_name="alice",
        subject_type="person",
        object_name="acme",
        object_type="organization",
    )
    graph = build_graph([triple])
    assert graph.nodes["alice"]["type"] == "person", (
        "Node 'alice' should have type='person'"
    )
    assert graph.nodes["acme"]["type"] == "organization", (
        "Node 'acme' should have type='organization'"
    )


def test_build_graph_node_type_attribute_can_be_none() -> None:
    """Nodes with entity_type=None carry 'type': None."""
    triple = _make_triple(subject_name="alice", subject_type=None, object_name="bob", object_type=None)
    graph = build_graph([triple])
    assert graph.nodes["alice"]["type"] is None, "Node with no entity_type should have type=None"
    assert graph.nodes["bob"]["type"] is None, "Node with no entity_type should have type=None"


def test_build_graph_first_seen_entity_type_wins_on_conflict() -> None:
    """When the same entity appears with two different entity_types, first-seen type wins."""
    # 'alice' appears first as 'person' in triple 1, then as 'individual' in triple 2
    triples = [
        _make_triple(
            subject_name="alice",
            subject_type="person",
            object_name="bob",
            object_type=None,
        ),
        _make_triple(
            subject_name="charlie",
            subject_type=None,
            object_name="alice",
            object_type="individual",
        ),
    ]
    graph = build_graph(triples)
    assert graph.nodes["alice"]["type"] == "person", (
        "First-seen entity_type 'person' should win over 'individual'"
    )


def test_build_graph_first_seen_none_type_preserved_when_later_triple_provides_type() -> None:
    """If first occurrence has entity_type=None, the node retains None even if a later triple
    introduces a non-None type for the same entity."""
    triples = [
        _make_triple(
            subject_name="alice",
            subject_type=None,
            object_name="bob",
            object_type=None,
        ),
        _make_triple(
            subject_name="charlie",
            subject_type=None,
            object_name="alice",
            object_type="person",
        ),
    ]
    graph = build_graph(triples)
    assert graph.nodes["alice"]["type"] is None, (
        "First-seen type (None) should win; later 'person' must not overwrite"
    )


# ---------------------------------------------------------------------------
# Group 2: build_graph — edge structure
# ---------------------------------------------------------------------------


def test_build_graph_edge_exists_from_subject_to_object() -> None:
    """An edge exists between the correct source (subject) and target (object) nodes."""
    triple = _make_triple(subject_name="alice", predicate="knows", object_name="bob")
    graph = build_graph([triple])
    assert graph.has_edge("alice", "bob"), "Edge from 'alice' to 'bob' should exist"


def test_build_graph_edge_carries_relationship_attribute() -> None:
    """Each edge carries a 'relationship' attribute equal to triple.predicate."""
    triple = _make_triple(subject_name="alice", predicate="works-at", object_name="acme")
    graph = build_graph([triple])
    edges = list(graph.edges(data=True, keys=True))
    assert len(edges) == 1, "Should be exactly one edge"
    _u, _v, _k, attrs = edges[0]
    assert attrs["relationship"] == "works-at", (
        "Edge 'relationship' attribute must equal triple.predicate"
    )


def test_build_graph_edge_carries_nested_provenance_sub_dict() -> None:
    """Each edge carries a 'provenance' key whose value is a nested dict with
    'source_file', 'chunk_start', and 'chunk_end' keys matching triple.provenance."""
    triple = _make_triple(
        subject_name="alice",
        object_name="bob",
        source_file="notes.md",
        chunk_start=0,
        chunk_end=4000,
    )
    graph = build_graph([triple])
    edges = list(graph.edges(data=True, keys=True))
    assert len(edges) == 1, "Should be exactly one edge"
    _u, _v, _k, attrs = edges[0]
    assert "provenance" in attrs, "Edge must carry a 'provenance' key"
    prov = attrs["provenance"]
    assert isinstance(prov, dict), "'provenance' must be a dict"
    assert prov["source_file"] == "notes.md", "provenance.source_file must match triple.provenance"
    assert prov["chunk_start"] == 0, "provenance.chunk_start must match triple.provenance"
    assert prov["chunk_end"] == 4000, "provenance.chunk_end must match triple.provenance"


def test_build_graph_edge_provenance_has_exactly_required_keys() -> None:
    """The nested 'provenance' dict contains exactly 'source_file', 'chunk_start', 'chunk_end'."""
    triple = _make_triple()
    graph = build_graph([triple])
    edges = list(graph.edges(data=True, keys=True))
    _u, _v, _k, attrs = edges[0]
    prov = attrs["provenance"]
    assert set(prov.keys()) == {"source_file", "chunk_start", "chunk_end"}, (
        "Provenance dict must have exactly the three expected keys"
    )


def test_build_graph_edge_provenance_not_flat_on_edge() -> None:
    """Provenance fields (source_file, chunk_start, chunk_end) must NOT be stored as flat
    edge attributes — they must be inside a nested 'provenance' dict."""
    triple = _make_triple(source_file="doc.txt", chunk_start=0, chunk_end=100)
    graph = build_graph([triple])
    edges = list(graph.edges(data=True, keys=True))
    _u, _v, _k, attrs = edges[0]
    assert "source_file" not in attrs, "'source_file' must not appear as a flat edge attribute"
    assert "chunk_start" not in attrs, "'chunk_start' must not appear as a flat edge attribute"
    assert "chunk_end" not in attrs, "'chunk_end' must not appear as a flat edge attribute"


def test_build_graph_two_triples_same_subject_object_different_predicate_produce_two_edges() -> None:
    """Two triples with the same (subject, object) but different predicates produce two
    distinct edges (multigraph behaviour)."""
    triples = [
        _make_triple(subject_name="alice", predicate="works-at", object_name="acme"),
        _make_triple(subject_name="alice", predicate="manages", object_name="acme"),
    ]
    graph = build_graph(triples)
    assert graph.number_of_edges() == 2, (
        "Two triples with same endpoints but different predicates should produce 2 edges"
    )
    assert graph.number_of_edges("alice", "acme") == 2, (
        "Both edges should exist between 'alice' and 'acme'"
    )


def test_build_graph_two_triples_identical_subject_predicate_object_different_provenance_produce_two_edges() -> None:
    """Two triples with identical (subject, predicate, object) but different provenance
    produce two distinct edges — build_graph does NOT deduplicate."""
    triples = [
        _make_triple(
            subject_name="alice", predicate="knows", object_name="bob",
            source_file="doc1.txt", chunk_start=0, chunk_end=100,
        ),
        _make_triple(
            subject_name="alice", predicate="knows", object_name="bob",
            source_file="doc2.txt", chunk_start=200, chunk_end=300,
        ),
    ]
    graph = build_graph(triples)
    assert graph.number_of_edges() == 2, (
        "build_graph must not deduplicate; each input Triple must become exactly one edge"
    )


# ---------------------------------------------------------------------------
# Group 3: build_graph — graph type and properties
# ---------------------------------------------------------------------------


def test_build_graph_returns_multidigraph_instance() -> None:
    """build_graph returns an instance of nx.MultiDiGraph."""
    graph = build_graph([])
    assert isinstance(graph, nx.MultiDiGraph), "build_graph must return an nx.MultiDiGraph"


def test_build_graph_graph_is_directed() -> None:
    """The returned graph reports is_directed() == True."""
    graph = build_graph([])
    assert graph.is_directed(), "The graph must be directed"


def test_build_graph_graph_is_multigraph() -> None:
    """The returned graph reports is_multigraph() == True."""
    graph = build_graph([])
    assert graph.is_multigraph(), "The graph must be a multigraph"


# ---------------------------------------------------------------------------
# Group 4: write_graph — file output
# ---------------------------------------------------------------------------


def test_write_graph_creates_file_at_given_path(tmp_path: Path) -> None:
    """write_graph(graph, path) creates a file at the given path."""
    graph = build_graph([_make_triple()])
    output_path = tmp_path / "graph.json"
    write_graph(graph=graph, output_path=output_path)
    assert output_path.exists(), "write_graph must create a file at the given path"


def test_write_graph_output_is_valid_json(tmp_path: Path) -> None:
    """The file written by write_graph contains valid JSON (parseable by json.loads)."""
    graph = build_graph([_make_triple()])
    output_path = tmp_path / "graph.json"
    write_graph(graph=graph, output_path=output_path)
    content = output_path.read_text(encoding="utf-8")
    # json.loads raises if content is not valid JSON; this would fail the test
    parsed = json.loads(content)
    assert isinstance(parsed, dict), "Top-level JSON value must be a dict"


def test_write_graph_json_has_required_top_level_keys(tmp_path: Path) -> None:
    """The JSON output contains the required top-level keys: 'directed', 'multigraph',
    'nodes', 'links' (and 'graph')."""
    graph = build_graph([_make_triple()])
    output_path = tmp_path / "graph.json"
    write_graph(graph=graph, output_path=output_path)
    data = json.loads(output_path.read_text(encoding="utf-8"))
    for key in ("directed", "multigraph", "nodes", "links", "graph"):
        assert key in data, f"Top-level JSON must contain key '{key}'"


def test_write_graph_json_directed_flag_is_true(tmp_path: Path) -> None:
    """The 'directed' key in the JSON is True."""
    graph = build_graph([_make_triple()])
    output_path = tmp_path / "graph.json"
    write_graph(graph=graph, output_path=output_path)
    data = json.loads(output_path.read_text(encoding="utf-8"))
    assert data["directed"] is True, "'directed' must be True in the output JSON"


def test_write_graph_json_multigraph_flag_is_true(tmp_path: Path) -> None:
    """The 'multigraph' key in the JSON is True."""
    graph = build_graph([_make_triple()])
    output_path = tmp_path / "graph.json"
    write_graph(graph=graph, output_path=output_path)
    data = json.loads(output_path.read_text(encoding="utf-8"))
    assert data["multigraph"] is True, "'multigraph' must be True in the output JSON"


def test_write_graph_each_node_dict_has_id_key(tmp_path: Path) -> None:
    """Each node dict in 'nodes' has an 'id' key."""
    graph = build_graph([_make_triple(subject_name="alice", object_name="bob")])
    output_path = tmp_path / "graph.json"
    write_graph(graph=graph, output_path=output_path)
    data = json.loads(output_path.read_text(encoding="utf-8"))
    for node in data["nodes"]:
        assert "id" in node, f"Node {node!r} must have an 'id' key"


def test_write_graph_each_link_has_required_keys(tmp_path: Path) -> None:
    """Each link dict in 'links' has 'source', 'target', 'relationship', and 'provenance' keys."""
    graph = build_graph([_make_triple()])
    output_path = tmp_path / "graph.json"
    write_graph(graph=graph, output_path=output_path)
    data = json.loads(output_path.read_text(encoding="utf-8"))
    for link in data["links"]:
        for key in ("source", "target", "relationship", "provenance"):
            assert key in link, f"Link {link!r} must contain key '{key}'"


def test_write_graph_link_provenance_is_nested_dict_with_correct_keys(tmp_path: Path) -> None:
    """In the serialized JSON, each link's 'provenance' value is a dict with
    'source_file', 'chunk_start', and 'chunk_end'."""
    triple = _make_triple(
        subject_name="alice",
        object_name="bob",
        source_file="notes.md",
        chunk_start=10,
        chunk_end=500,
    )
    graph = build_graph([triple])
    output_path = tmp_path / "graph.json"
    write_graph(graph=graph, output_path=output_path)
    data = json.loads(output_path.read_text(encoding="utf-8"))
    assert len(data["links"]) == 1, "Expected exactly one link"
    link = data["links"][0]
    assert isinstance(link["provenance"], dict), "provenance must be a dict in the JSON"
    assert link["provenance"]["source_file"] == "notes.md", "source_file must match"
    assert link["provenance"]["chunk_start"] == 10, "chunk_start must match"
    assert link["provenance"]["chunk_end"] == 500, "chunk_end must match"


def test_write_graph_accepts_str_path(tmp_path: Path) -> None:
    """write_graph accepts a plain str as the output path (not just pathlib.Path)."""
    graph = build_graph([_make_triple()])
    output_path_str = str(tmp_path / "graph_str.json")
    write_graph(graph=graph, output_path=output_path_str)
    assert Path(output_path_str).exists(), "File should be created when a str path is passed"


def test_write_graph_accepts_pathlib_path(tmp_path: Path) -> None:
    """write_graph accepts a pathlib.Path as the output path."""
    graph = build_graph([_make_triple()])
    output_path = tmp_path / "graph_path.json"
    write_graph(graph=graph, output_path=output_path)
    assert output_path.exists(), "File should be created when a pathlib.Path is passed"


# ---------------------------------------------------------------------------
# Group 5: Round-trip via NetworkX
# ---------------------------------------------------------------------------


def test_round_trip_node_link_graph_loads_without_error(tmp_path: Path) -> None:
    """Load the written file with nx.node_link_graph(json.loads(...)) — no exception."""
    triple = _make_triple(subject_name="alice", predicate="knows", object_name="bob")
    graph = build_graph([triple])
    output_path = tmp_path / "graph.json"
    write_graph(graph=graph, output_path=output_path)
    data = json.loads(output_path.read_text(encoding="utf-8"))
    # Should not raise
    loaded = nx.node_link_graph(data)
    assert loaded is not None, "node_link_graph must return a graph object"


def test_round_trip_loaded_graph_has_same_node_count(tmp_path: Path) -> None:
    """After a round-trip, the loaded graph has the same number of nodes as the original."""
    triples = [
        _make_triple(subject_name="alice", object_name="bob"),
        _make_triple(subject_name="bob", object_name="charlie"),
    ]
    graph = build_graph(triples)
    output_path = tmp_path / "graph.json"
    write_graph(graph=graph, output_path=output_path)
    data = json.loads(output_path.read_text(encoding="utf-8"))
    loaded = nx.node_link_graph(data)
    assert loaded.number_of_nodes() == graph.number_of_nodes(), (
        "Loaded graph must have the same node count as the original"
    )


def test_round_trip_loaded_graph_has_same_edge_count(tmp_path: Path) -> None:
    """After a round-trip, the loaded graph has the same number of edges as the original."""
    triples = [
        _make_triple(subject_name="alice", predicate="knows", object_name="bob"),
        _make_triple(subject_name="alice", predicate="manages", object_name="acme"),
    ]
    graph = build_graph(triples)
    output_path = tmp_path / "graph.json"
    write_graph(graph=graph, output_path=output_path)
    data = json.loads(output_path.read_text(encoding="utf-8"))
    loaded = nx.node_link_graph(data)
    assert loaded.number_of_edges() == graph.number_of_edges(), (
        "Loaded graph must have the same edge count as the original"
    )


def test_round_trip_directed_and_multigraph_flags_survive(tmp_path: Path) -> None:
    """After a round-trip, the loaded graph is still directed and a multigraph."""
    graph = build_graph([_make_triple()])
    output_path = tmp_path / "graph.json"
    write_graph(graph=graph, output_path=output_path)
    data = json.loads(output_path.read_text(encoding="utf-8"))
    loaded = nx.node_link_graph(data)
    assert loaded.is_directed(), "Loaded graph must still be directed after round-trip"
    assert loaded.is_multigraph(), "Loaded graph must still be a multigraph after round-trip"


# ---------------------------------------------------------------------------
# Group 6: Multiple triples, full-pipeline fixture
# ---------------------------------------------------------------------------


def test_full_pipeline_fixture_node_and_edge_counts() -> None:
    """Build a graph from 4 triples with overlapping entities; verify node and edge counts."""
    triples = [
        _make_triple(
            subject_name="alice",
            predicate="works-at",
            object_name="acme",
            subject_type="person",
            object_type="organization",
            source_file="doc1.txt",
            chunk_start=0,
            chunk_end=400,
        ),
        _make_triple(
            subject_name="alice",
            predicate="manages",
            object_name="project-x",
            subject_type="person",
            object_type="project",
            source_file="doc1.txt",
            chunk_start=400,
            chunk_end=800,
        ),
        _make_triple(
            subject_name="bob",
            predicate="reports-to",
            object_name="alice",
            subject_type="person",
            object_type="person",
            source_file="doc2.txt",
            chunk_start=0,
            chunk_end=300,
        ),
        _make_triple(
            subject_name="acme",
            predicate="owns",
            object_name="project-x",
            subject_type="organization",
            object_type="project",
            source_file="doc2.txt",
            chunk_start=300,
            chunk_end=600,
        ),
    ]
    graph = build_graph(triples)
    # 4 unique entities: alice, acme, project-x, bob
    assert graph.number_of_nodes() == 4, (
        "4 unique entities across 4 triples should produce 4 nodes"
    )
    # 4 triples → 4 edges
    assert graph.number_of_edges() == 4, (
        "4 triples should produce 4 edges"
    )


def test_full_pipeline_fixture_provenance_preserved_on_all_edges() -> None:
    """All edges in a multi-triple graph carry correct provenance metadata."""
    triples = [
        _make_triple(
            subject_name="alice",
            predicate="knows",
            object_name="bob",
            source_file="a.txt",
            chunk_start=0,
            chunk_end=100,
        ),
        _make_triple(
            subject_name="bob",
            predicate="works-at",
            object_name="acme",
            source_file="b.txt",
            chunk_start=200,
            chunk_end=300,
        ),
        _make_triple(
            subject_name="alice",
            predicate="manages",
            object_name="acme",
            source_file="c.txt",
            chunk_start=400,
            chunk_end=500,
        ),
    ]
    graph = build_graph(triples)
    assert graph.number_of_edges() == 3, "3 triples should produce 3 edges"

    # Build a mapping of (source, target, relationship) → provenance for assertion
    edge_prov: dict[tuple[str, str, str], dict] = {}
    for u, v, attrs in graph.edges(data=True):
        key = (str(u), str(v), attrs["relationship"])
        edge_prov[key] = attrs["provenance"]

    assert edge_prov[("alice", "bob", "knows")]["source_file"] == "a.txt", (
        "alice→bob edge should carry source_file='a.txt'"
    )
    assert edge_prov[("bob", "acme", "works-at")]["chunk_start"] == 200, (
        "bob→acme edge should carry chunk_start=200"
    )
    assert edge_prov[("alice", "acme", "manages")]["chunk_end"] == 500, (
        "alice→acme (manages) edge should carry chunk_end=500"
    )


def test_full_pipeline_fixture_shared_entity_type_first_seen_wins() -> None:
    """With overlapping entities and type conflicts, first-seen type wins for each node."""
    triples = [
        # 'alice' introduced first as 'person'
        _make_triple(
            subject_name="alice",
            subject_type="person",
            object_name="acme",
            object_type="organization",
            predicate="works-at",
        ),
        # 'alice' reintroduced as object with a different type — should be ignored
        _make_triple(
            subject_name="bob",
            subject_type="person",
            object_name="alice",
            object_type="employee",
            predicate="manages",
        ),
        # 'acme' reintroduced with different type — should be ignored
        _make_triple(
            subject_name="acme",
            subject_type="corporation",
            object_name="bob",
            object_type="person",
            predicate="employs",
        ),
    ]
    graph = build_graph(triples)
    assert graph.nodes["alice"]["type"] == "person", (
        "alice first seen as 'person'; that must win"
    )
    assert graph.nodes["acme"]["type"] == "organization", (
        "acme first seen as 'organization'; 'corporation' must not overwrite"
    )
    assert graph.nodes["bob"]["type"] == "person", (
        "bob first seen as 'person'; that must win"
    )

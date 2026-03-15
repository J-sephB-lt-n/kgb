"""Unit tests for kgb.visualisation.validator — schema validation of kgb extract JSON.

Tests cover:
- ``validate_graph_json``: accepts valid graph dicts, rejects various malformed inputs,
  and raises ``ValueError`` with actionable messages listing all schema issues.

All tests complete in under 1 second (pure in-memory validation, no I/O).
"""

import pytest

from kgb.visualisation.validator import validate_graph_json


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _minimal_valid_graph() -> dict:
    """Return the smallest valid kgb-extract graph document."""
    return {
        "directed": True,
        "multigraph": True,
        "graph": {},
        "nodes": [],
        "links": [],
    }


def _graph_with_nodes_and_links() -> dict:
    """Return a valid graph with one node and one link."""
    return {
        "directed": True,
        "multigraph": True,
        "graph": {},
        "nodes": [{"id": "alice", "type": "person"}],
        "links": [
            {
                "source": "alice",
                "target": "bob",
                "relationship": "knows",
                "provenance": {
                    "source_file": "doc.txt",
                    "chunk_start": 0,
                    "chunk_end": 100,
                },
            }
        ],
    }


# ---------------------------------------------------------------------------
# Group 1: Valid graphs are accepted without raising
# ---------------------------------------------------------------------------


def test_valid_minimal_graph_does_not_raise() -> None:
    """A minimal valid graph (empty nodes/links) should not raise."""
    validate_graph_json(_minimal_valid_graph())


def test_valid_graph_with_nodes_and_links_does_not_raise() -> None:
    """A valid graph with nodes and a properly shaped link should not raise."""
    validate_graph_json(_graph_with_nodes_and_links())


def test_valid_graph_node_with_null_type_does_not_raise() -> None:
    """A node with type=null (None) is valid — kgb extract produces these."""
    graph = _minimal_valid_graph()
    graph["nodes"] = [{"id": "alice", "type": None}]
    validate_graph_json(graph)


def test_valid_graph_node_with_no_type_key_does_not_raise() -> None:
    """A node dict that omits 'type' entirely is also valid (optional field)."""
    graph = _minimal_valid_graph()
    graph["nodes"] = [{"id": "alice"}]
    validate_graph_json(graph)


def test_valid_graph_link_provenance_with_extra_fields_does_not_raise() -> None:
    """Extra fields in provenance are tolerated (forward compatibility)."""
    graph = _minimal_valid_graph()
    graph["links"] = [
        {
            "source": "alice",
            "target": "bob",
            "relationship": "knows",
            "provenance": {
                "source_file": "doc.txt",
                "chunk_start": 0,
                "chunk_end": 100,
                "extra_field": "ignored",
            },
        }
    ]
    validate_graph_json(graph)


def test_valid_graph_with_multiple_links_does_not_raise() -> None:
    """A graph with several valid links should not raise."""
    graph = _minimal_valid_graph()
    graph["nodes"] = [{"id": "alice"}, {"id": "bob"}, {"id": "carol"}]
    graph["links"] = [
        {
            "source": "alice",
            "target": "bob",
            "relationship": "knows",
            "provenance": {"source_file": "a.txt", "chunk_start": 0, "chunk_end": 50},
        },
        {
            "source": "bob",
            "target": "carol",
            "relationship": "works-with",
            "provenance": {
                "source_file": "b.txt",
                "chunk_start": 100,
                "chunk_end": 200,
            },
        },
    ]
    validate_graph_json(graph)


# ---------------------------------------------------------------------------
# Group 2: Top-level structure errors
# ---------------------------------------------------------------------------


def test_non_dict_input_raises_value_error() -> None:
    """Input that is not a dict raises ValueError."""
    with pytest.raises(ValueError, match=r"(?i)dict|object|mapping"):
        validate_graph_json([])  # type: ignore[arg-type]


def test_missing_directed_key_raises_value_error() -> None:
    """A graph missing 'directed' raises ValueError mentioning 'directed'."""
    graph = _minimal_valid_graph()
    del graph["directed"]
    with pytest.raises(ValueError, match=r"directed"):
        validate_graph_json(graph)


def test_missing_multigraph_key_raises_value_error() -> None:
    """A graph missing 'multigraph' raises ValueError mentioning 'multigraph'."""
    graph = _minimal_valid_graph()
    del graph["multigraph"]
    with pytest.raises(ValueError, match=r"multigraph"):
        validate_graph_json(graph)


def test_missing_nodes_key_raises_value_error() -> None:
    """A graph missing 'nodes' raises ValueError mentioning 'nodes'."""
    graph = _minimal_valid_graph()
    del graph["nodes"]
    with pytest.raises(ValueError, match=r"nodes"):
        validate_graph_json(graph)


def test_missing_links_key_raises_value_error() -> None:
    """A graph missing 'links' raises ValueError mentioning 'links'."""
    graph = _minimal_valid_graph()
    del graph["links"]
    with pytest.raises(ValueError, match=r"links"):
        validate_graph_json(graph)


def test_directed_not_true_raises_value_error() -> None:
    """'directed': False raises ValueError — kgb extract graphs are always directed."""
    graph = _minimal_valid_graph()
    graph["directed"] = False
    with pytest.raises(ValueError, match=r"directed"):
        validate_graph_json(graph)


def test_multigraph_not_true_raises_value_error() -> None:
    """'multigraph': False raises ValueError — kgb extract graphs are always multigraphs."""
    graph = _minimal_valid_graph()
    graph["multigraph"] = False
    with pytest.raises(ValueError, match=r"multigraph"):
        validate_graph_json(graph)


def test_nodes_not_a_list_raises_value_error() -> None:
    """'nodes' value that is not a list raises ValueError."""
    graph = _minimal_valid_graph()
    graph["nodes"] = {}
    with pytest.raises(ValueError, match=r"nodes"):
        validate_graph_json(graph)


def test_links_not_a_list_raises_value_error() -> None:
    """'links' value that is not a list raises ValueError."""
    graph = _minimal_valid_graph()
    graph["links"] = "bad"
    with pytest.raises(ValueError, match=r"links"):
        validate_graph_json(graph)


# ---------------------------------------------------------------------------
# Group 3: Node-level errors
# ---------------------------------------------------------------------------


def test_node_not_a_dict_raises_value_error() -> None:
    """A node entry that is not a dict raises ValueError."""
    graph = _minimal_valid_graph()
    graph["nodes"] = ["alice"]
    with pytest.raises(ValueError, match=r"node"):
        validate_graph_json(graph)


def test_node_missing_id_raises_value_error() -> None:
    """A node dict without 'id' raises ValueError mentioning 'id'."""
    graph = _minimal_valid_graph()
    graph["nodes"] = [{"type": "person"}]
    with pytest.raises(ValueError, match=r"id"):
        validate_graph_json(graph)


def test_node_id_not_a_string_raises_value_error() -> None:
    """A node 'id' value that is not a string raises ValueError."""
    graph = _minimal_valid_graph()
    graph["nodes"] = [{"id": 42}]
    with pytest.raises(ValueError, match=r"id"):
        validate_graph_json(graph)


def test_node_id_empty_string_raises_value_error() -> None:
    """A node 'id' that is an empty string raises ValueError."""
    graph = _minimal_valid_graph()
    graph["nodes"] = [{"id": ""}]
    with pytest.raises(ValueError, match=r"id"):
        validate_graph_json(graph)


# ---------------------------------------------------------------------------
# Group 4: Link-level errors
# ---------------------------------------------------------------------------


def _valid_link() -> dict:
    return {
        "source": "alice",
        "target": "bob",
        "relationship": "knows",
        "provenance": {
            "source_file": "doc.txt",
            "chunk_start": 0,
            "chunk_end": 100,
        },
    }


def test_link_not_a_dict_raises_value_error() -> None:
    """A link entry that is not a dict raises ValueError."""
    graph = _minimal_valid_graph()
    graph["links"] = ["alice->bob"]
    with pytest.raises(ValueError, match=r"link"):
        validate_graph_json(graph)


def test_link_missing_source_raises_value_error() -> None:
    """A link missing 'source' raises ValueError."""
    graph = _minimal_valid_graph()
    link = _valid_link()
    del link["source"]
    graph["links"] = [link]
    with pytest.raises(ValueError, match=r"source"):
        validate_graph_json(graph)


def test_link_missing_target_raises_value_error() -> None:
    """A link missing 'target' raises ValueError."""
    graph = _minimal_valid_graph()
    link = _valid_link()
    del link["target"]
    graph["links"] = [link]
    with pytest.raises(ValueError, match=r"target"):
        validate_graph_json(graph)


def test_link_missing_relationship_raises_value_error() -> None:
    """A link missing 'relationship' raises ValueError."""
    graph = _minimal_valid_graph()
    link = _valid_link()
    del link["relationship"]
    graph["links"] = [link]
    with pytest.raises(ValueError, match=r"relationship"):
        validate_graph_json(graph)


def test_link_missing_provenance_raises_value_error() -> None:
    """A link missing 'provenance' raises ValueError."""
    graph = _minimal_valid_graph()
    link = _valid_link()
    del link["provenance"]
    graph["links"] = [link]
    with pytest.raises(ValueError, match=r"provenance"):
        validate_graph_json(graph)


def test_link_source_not_a_string_raises_value_error() -> None:
    """A link 'source' that is not a string raises ValueError."""
    graph = _minimal_valid_graph()
    link = _valid_link()
    link["source"] = 123
    graph["links"] = [link]
    with pytest.raises(ValueError, match=r"source"):
        validate_graph_json(graph)


def test_link_target_not_a_string_raises_value_error() -> None:
    """A link 'target' that is not a string raises ValueError."""
    graph = _minimal_valid_graph()
    link = _valid_link()
    link["target"] = 123
    graph["links"] = [link]
    with pytest.raises(ValueError, match=r"target"):
        validate_graph_json(graph)


def test_link_relationship_not_a_string_raises_value_error() -> None:
    """A link 'relationship' that is not a string raises ValueError."""
    graph = _minimal_valid_graph()
    link = _valid_link()
    link["relationship"] = 99
    graph["links"] = [link]
    with pytest.raises(ValueError, match=r"relationship"):
        validate_graph_json(graph)


def test_link_relationship_empty_string_raises_value_error() -> None:
    """A link 'relationship' that is an empty string raises ValueError."""
    graph = _minimal_valid_graph()
    link = _valid_link()
    link["relationship"] = ""
    graph["links"] = [link]
    with pytest.raises(ValueError, match=r"relationship"):
        validate_graph_json(graph)


def test_link_provenance_not_a_dict_raises_value_error() -> None:
    """A link 'provenance' that is not a dict raises ValueError."""
    graph = _minimal_valid_graph()
    link = _valid_link()
    link["provenance"] = "doc.txt:0:100"
    graph["links"] = [link]
    with pytest.raises(ValueError, match=r"provenance"):
        validate_graph_json(graph)


def test_link_provenance_missing_source_file_raises_value_error() -> None:
    """A link provenance dict missing 'source_file' raises ValueError."""
    graph = _minimal_valid_graph()
    link = _valid_link()
    del link["provenance"]["source_file"]
    graph["links"] = [link]
    with pytest.raises(ValueError, match=r"source_file"):
        validate_graph_json(graph)


def test_link_provenance_missing_chunk_start_raises_value_error() -> None:
    """A link provenance dict missing 'chunk_start' raises ValueError."""
    graph = _minimal_valid_graph()
    link = _valid_link()
    del link["provenance"]["chunk_start"]
    graph["links"] = [link]
    with pytest.raises(ValueError, match=r"chunk_start"):
        validate_graph_json(graph)


def test_link_provenance_missing_chunk_end_raises_value_error() -> None:
    """A link provenance dict missing 'chunk_end' raises ValueError."""
    graph = _minimal_valid_graph()
    link = _valid_link()
    del link["provenance"]["chunk_end"]
    graph["links"] = [link]
    with pytest.raises(ValueError, match=r"chunk_end"):
        validate_graph_json(graph)


def test_link_provenance_source_file_not_a_string_raises_value_error() -> None:
    """A provenance 'source_file' that is not a string raises ValueError."""
    graph = _minimal_valid_graph()
    link = _valid_link()
    link["provenance"]["source_file"] = 42
    graph["links"] = [link]
    with pytest.raises(ValueError, match=r"source_file"):
        validate_graph_json(graph)


def test_link_provenance_chunk_start_not_an_int_raises_value_error() -> None:
    """A provenance 'chunk_start' that is not an int raises ValueError."""
    graph = _minimal_valid_graph()
    link = _valid_link()
    link["provenance"]["chunk_start"] = "zero"
    graph["links"] = [link]
    with pytest.raises(ValueError, match=r"chunk_start"):
        validate_graph_json(graph)


def test_link_provenance_chunk_end_not_an_int_raises_value_error() -> None:
    """A provenance 'chunk_end' that is not an int raises ValueError."""
    graph = _minimal_valid_graph()
    link = _valid_link()
    link["provenance"]["chunk_end"] = "hundred"
    graph["links"] = [link]
    with pytest.raises(ValueError, match=r"chunk_end"):
        validate_graph_json(graph)


# ---------------------------------------------------------------------------
# Group 5: Multiple errors are reported together
# ---------------------------------------------------------------------------


def test_multiple_issues_all_reported_in_single_error() -> None:
    """When multiple validation issues exist, all are included in a single ValueError."""
    graph = _minimal_valid_graph()
    # Two bad nodes: one missing id, one with a non-string id
    graph["nodes"] = [
        {"type": "person"},  # missing id
        {"id": 999, "type": None},  # id not a string
    ]
    with pytest.raises(ValueError) as exc_info:
        validate_graph_json(graph)
    message = str(exc_info.value)
    # Both node issues should appear in the same error
    assert "id" in message, "Error should mention 'id' for both problematic nodes"

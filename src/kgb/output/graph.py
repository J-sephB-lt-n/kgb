"""Graph construction and JSON serialization for the KGB output stage.

Provides two public functions:

- ``build_graph``: constructs a directed multigraph from a list of
  :class:`~kgb.models.Triple` objects, attaching provenance metadata as a
  nested dict on each edge.
- ``write_graph``: serializes a NetworkX graph to node-link JSON and writes it
  to a file.

The output JSON format is compatible with both ``networkx.node_link_graph()``
(round-trip deserialization) and D3.js force-directed graph visualizations.
"""

import json
from pathlib import Path

import networkx as nx

from kgb.models import Triple


def build_graph(triples: list[Triple]) -> nx.MultiDiGraph:
    """Build a directed multigraph from a list of triples.

    Each ``Triple`` contributes:

    - Two nodes (subject and object entity names as node IDs), each carrying a
      ``"type"`` attribute equal to the entity's ``entity_type``.  When the
      same entity name appears in multiple triples with conflicting
      ``entity_type`` values, the **first-seen type wins**.
    - One directed edge from subject to object, carrying:
        - ``"relationship"``: the triple's predicate.
        - ``"provenance"``: a nested dict with ``"source_file"``,
          ``"chunk_start"``, and ``"chunk_end"`` derived from
          ``triple.provenance``.

    This function does **not** deduplicate triples; each input ``Triple``
    becomes exactly one edge (multigraph semantics).  Deduplication is the
    responsibility of the upstream F05 postprocessing stage.

    Args:
        triples: List of :class:`~kgb.models.Triple` objects to add to the
            graph.  May be empty, in which case an empty graph is returned.

    Returns:
        A :class:`networkx.MultiDiGraph` instance populated with nodes and
        edges corresponding to the supplied triples.
    """
    graph: nx.MultiDiGraph = nx.MultiDiGraph()

    for triple in triples:
        subject_name = triple.subject.name
        object_name = triple.object_entity.name

        # Add subject node if not already present (first-seen type wins)
        if subject_name not in graph:
            graph.add_node(subject_name, type=triple.subject.entity_type)

        # Add object node if not already present (first-seen type wins)
        if object_name not in graph:
            graph.add_node(object_name, type=triple.object_entity.entity_type)

        # Build nested provenance dict matching the PRD FR-7 schema
        provenance_dict: dict[str, object] = {
            "source_file": triple.provenance.source_file,
            "chunk_start": triple.provenance.chunk_start,
            "chunk_end": triple.provenance.chunk_end,
        }

        graph.add_edge(
            subject_name,
            object_name,
            relationship=triple.predicate,
            provenance=provenance_dict,
        )

    return graph


def write_graph(graph: nx.MultiDiGraph, output_path: str | Path) -> None:
    """Serialize a graph to node-link JSON and write it to a file.

    The output JSON is compatible with both ``networkx.node_link_graph()``
    (via the ``"edges"`` key) and D3.js consumers (via the ``"links"`` alias
    key).  Both keys reference the same list of edge dicts so that callers
    using either convention find what they expect.

    Args:
        graph: The :class:`networkx.MultiDiGraph` to serialize.
        output_path: Destination file path.  Accepts either a plain ``str`` or
            a :class:`pathlib.Path` object (cross-platform, per AGENTS.md).
    """
    assert isinstance(graph, nx.MultiDiGraph), "graph must be an nx.MultiDiGraph"

    path = Path(output_path)

    # Serialize using NetworkX's node-link format.  The default ``edges``
    # parameter name is ``"edges"`` in NetworkX ≥ 3.6; we additionally expose
    # the same list under the ``"links"`` key for D3.js compatibility and to
    # match the PRD FR-7 JSON schema example.
    data: dict = nx.node_link_data(graph)

    # Expose links under the conventional "links" alias as well so that both
    # nx.node_link_graph(data)  (reads "edges") and D3.js (reads "links") work.
    data["links"] = data["edges"]

    path.write_text(json.dumps(data, indent=2), encoding="utf-8")

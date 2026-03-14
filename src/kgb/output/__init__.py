"""Output package for the KGB knowledge graph pipeline.

Provides graph construction and JSON serialization functions:

- :func:`~kgb.output.graph.build_graph`: builds a directed multigraph from a
  list of :class:`~kgb.models.Triple` objects.
- :func:`~kgb.output.graph.write_graph`: serializes the graph to node-link
  JSON and writes it to a file.
"""

from kgb.output.graph import build_graph, write_graph

__all__ = ["build_graph", "write_graph"]

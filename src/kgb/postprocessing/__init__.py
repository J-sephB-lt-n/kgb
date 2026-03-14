"""Postprocessing pipeline stage for KGB: normalization and deduplication.

This package bridges the raw LLM extraction output (F04) and the graph
construction layer (F06).  It exposes two public functions:

- :func:`normalize_triples` — apply Unicode NFC, strip, whitespace-collapse,
  and lowercase to every triple's entity names and predicate.
- :func:`deduplicate_triples` — remove triples whose
  ``(subject.name, predicate, object_entity.name)`` key has already been seen,
  keeping the first occurrence.

The correct pipeline order is::

    raw_triples
        → normalize_triples(raw_triples)
        → deduplicate_triples(normalized_triples)
"""

from kgb.postprocessing.deduplication import deduplicate_triples
from kgb.postprocessing.normalization import normalize_text, normalize_triple, normalize_triples

__all__ = [
    "normalize_text",
    "normalize_triple",
    "normalize_triples",
    "deduplicate_triples",
]

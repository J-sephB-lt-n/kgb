"""Ingestion layer for the KGB knowledge graph pipeline.

Provides utilities for reading source documents from disk and splitting them
into overlapping text chunks suitable for LLM-based triple extraction.

Public API:
    :func:`read_file` — reads a single ``.txt`` or ``.md`` file as UTF-8 text.
    :func:`chunk_text` — splits text into overlapping :class:`~kgb.models.Chunk` objects.
"""

from kgb.ingestion.chunking import chunk_text
from kgb.ingestion.reader import read_file

__all__ = ["read_file", "chunk_text"]

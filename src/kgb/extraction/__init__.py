"""LLM triple extraction package.

This package provides the components for calling an OpenAI-compatible LLM
to extract knowledge graph triples from text chunks:

- ``schemas``: Pydantic models for structured LLM output (``LLMEntity``,
  ``LLMTriple``, ``LLMExtractionResult``).
- ``prompts``: Prompt template builder (``build_extraction_prompt``).
- ``extractor``: Async extractor with concurrency control (``extract_triples``).
"""

from kgb.extraction.extractor import extract_triples
from kgb.extraction.schemas import LLMEntity, LLMExtractionResult, LLMTriple

__all__ = [
    "extract_triples",
    "LLMEntity",
    "LLMExtractionResult",
    "LLMTriple",
]

"""Pydantic models for structured LLM output parsing.

These models represent the raw extraction results returned by the LLM via
``client.beta.chat.completions.parse()``.  They are intentionally separate
from the domain models in ``kgb.models`` so that LLM-specific field names
(e.g. ``object``) do not leak into the rest of the pipeline.

The extractor maps these schema types to domain ``Triple`` objects after the
API call completes.
"""

from pydantic import BaseModel


class LLMEntity(BaseModel):
    """A single entity as returned by the LLM structured output.

    Attributes:
        name: The entity name string (may be unnormalised at this stage).
        entity_type: Optional type label returned by the LLM (e.g. "person").
    """

    name: str
    entity_type: str | None = None


class LLMTriple(BaseModel):
    """A single (subject, predicate, object) triple as returned by the LLM.

    Uses ``object`` as the field name here (matching the LLM output convention)
    rather than ``object_entity`` used in the domain layer.

    Attributes:
        subject: The subject entity of the triple.
        predicate: The relationship label linking subject to object.
        object: The object entity of the triple.
    """

    subject: LLMEntity
    predicate: str
    object: LLMEntity


class LLMExtractionResult(BaseModel):
    """Top-level structured output model passed to ``chat.completions.parse()``.

    Attributes:
        triples: List of triples extracted by the LLM. An empty list is a
            valid response when no triples are found in the given chunk.
    """

    triples: list[LLMTriple]

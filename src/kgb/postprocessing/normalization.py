"""Text normalization for the KGB postprocessing pipeline.

Normalization transforms raw extracted triples into a canonical form suitable
for deduplication and graph construction.  Rules (applied in order):

1. Unicode NFC – canonicalizes multi-codepoint sequences (e.g. decomposed é →
   pre-composed é).
2. Strip – removes leading and trailing whitespace.
3. Collapse internal whitespace – replaces any sequence of whitespace characters
   with a single space.
4. Lowercase – produces a single canonical case.

Only entity names and the predicate label are normalized.  ``entity_type`` and
``provenance`` are preserved as-is.

.. note::
    If normalization would reduce an entity name or predicate to an empty string
    (e.g. the LLM returned a triple with a blank field), constructing the new
    ``Triple`` will raise a ``pydantic.ValidationError``.  This is intentional
    fail-fast behaviour; no special handling is provided here.
"""

import re
import unicodedata

from kgb.models import Entity, EntityName, RelationshipLabel, Triple


def normalize_text(text: str) -> str:
    """Apply canonical normalization to a raw text string.

    Steps applied in order:
    1. Unicode NFC normalization.
    2. Strip leading/trailing whitespace.
    3. Collapse internal whitespace to a single space.
    4. Lowercase.

    Args:
        text: The raw input string to normalize.

    Returns:
        The normalized string.  Returns ``""`` without raising when *text* is
        already empty.
    """
    text = unicodedata.normalize("NFC", text)
    text = text.strip()
    text = re.sub(r"\s+", " ", text)
    text = text.lower()
    return text


def normalize_triple(triple: Triple) -> Triple:
    """Return a new ``Triple`` with normalized entity names and predicate.

    The following fields are normalized via :func:`normalize_text`:

    - ``triple.subject.name``
    - ``triple.object_entity.name``
    - ``triple.predicate``

    The following fields are preserved unchanged:

    - ``triple.subject.entity_type``
    - ``triple.object_entity.entity_type``
    - ``triple.provenance``

    Args:
        triple: The raw (un-normalized) triple to normalize.

    Returns:
        A new :class:`~kgb.models.Triple` instance with normalized fields.

    Raises:
        pydantic.ValidationError: If a normalized name or predicate is empty.
    """
    normalized_subject = Entity(
        name=EntityName(normalize_text(triple.subject.name)),
        entity_type=triple.subject.entity_type,
    )
    normalized_object = Entity(
        name=EntityName(normalize_text(triple.object_entity.name)),
        entity_type=triple.object_entity.entity_type,
    )
    return Triple(
        subject=normalized_subject,
        predicate=RelationshipLabel(normalize_text(triple.predicate)),
        object_entity=normalized_object,
        provenance=triple.provenance,
    )


def normalize_triples(triples: list[Triple]) -> list[Triple]:
    """Apply :func:`normalize_triple` to every triple in *triples*.

    Args:
        triples: A list of raw triples to normalize.  May be empty.

    Returns:
        A new list of normalized :class:`~kgb.models.Triple` instances in the
        same order as the input.
    """
    return [normalize_triple(t) for t in triples]

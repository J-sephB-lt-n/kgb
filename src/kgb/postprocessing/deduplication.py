"""Triple deduplication for the KGB postprocessing pipeline.

Deduplication removes triples that are identical after normalization, keeping
the first occurrence of each unique (subject, predicate, object) key.

.. important::
    This module assumes its input has already been normalized via
    :func:`kgb.postprocessing.normalization.normalize_triples`.  Calling
    :func:`deduplicate_triples` on un-normalized triples will silently
    under-deduplicate (e.g. ``"Alice"`` and ``"alice"`` as subject names
    will not be merged).  The correct pipeline order is::

        normalize_triples(raw) → deduplicate_triples(normalized)
"""

from kgb.models import Triple


def deduplicate_triples(triples: list[Triple]) -> list[Triple]:
    """Remove duplicate triples, keeping the first occurrence of each unique key.

    Two triples are considered duplicates when their
    ``(subject.name, predicate, object_entity.name)`` tuple is identical.
    ``entity_type`` and ``provenance`` are **not** part of the key; triples
    that differ only in those fields are still considered duplicates.

    The output list preserves the relative order of the first occurrences from
    the input list (stable deduplication).

    Args:
        triples: A list of pre-normalized triples to deduplicate.  May be empty.

    Returns:
        A new list containing one representative triple per unique key, in the
        same relative order as their first appearances in *triples*.
    """
    seen: dict[tuple[str, str, str], None] = {}
    result: list[Triple] = []

    for triple in triples:
        key = (triple.subject.name, triple.predicate, triple.object_entity.name)
        if key not in seen:
            seen[key] = None
            result.append(triple)

    return result

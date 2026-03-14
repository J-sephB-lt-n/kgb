"""Prompt template builder for LLM triple extraction.

This module provides a single function, ``build_extraction_prompt``, that
constructs the system+user message pair sent to the LLM via
``chat.completions.parse()``.  Entity-type and relationship-type constraints
are injected into the system message only when provided.
"""


def build_extraction_prompt(
    chunk_text: str,
    entity_types: list[str] | None,
    relationship_types: list[str] | None,
) -> list[dict[str, str]]:
    """Build the system and user messages for triple extraction.

    The system message instructs the LLM to extract knowledge graph triples
    from a piece of text.  Optional entity-type and relationship-type
    constraints are appended to the system message when non-empty.

    The user message contains only the raw chunk text.

    Args:
        chunk_text: The text of the document chunk to extract triples from.
        entity_types: Optional list of entity type labels to constrain
            extraction.  ``None`` or an empty list means unconstrained.
        relationship_types: Optional list of relationship type labels to
            constrain extraction.  ``None`` or an empty list means
            unconstrained.

    Returns:
        A two-element list of message dicts in the format expected by the
        OpenAI chat completions API:
        ``[{"role": "system", "content": ...}, {"role": "user", "content": ...}]``.
    """
    system_lines: list[str] = [
        "You are a knowledge graph extraction assistant.",
        "Extract all knowledge graph triples from the provided text.",
        "A triple consists of a subject entity, a predicate (relationship), and an object entity.",
        "Return every triple you can identify in the text.",
    ]

    if entity_types:
        types_str = ", ".join(entity_types)
        system_lines.append(
            f"Extract entities of the following types only: {types_str}."
        )

    if relationship_types:
        rels_str = ", ".join(relationship_types)
        system_lines.append(
            f"Extract relationships of the following types only: {rels_str}."
        )

    system_content = "\n".join(system_lines)

    return [
        {"role": "system", "content": system_content},
        {"role": "user", "content": chunk_text},
    ]

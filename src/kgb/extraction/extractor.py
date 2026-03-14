"""Async LLM triple extractor with concurrency control.

This module provides the ``extract_triples`` coroutine, which calls the
OpenAI-compatible ``client.beta.chat.completions.parse()`` endpoint with a
structured Pydantic schema and maps the raw LLM output to domain ``Triple``
objects.

Design notes:
- The caller (F07 wiring) supplies both the ``AsyncOpenAI`` client and the
  ``asyncio.Semaphore``, keeping this module free of global state.
- Concurrency is limited by acquiring ``semaphore`` before each API call.
- Errors from the API propagate uncaught (fail-fast policy per AGENTS.md and
  PRD NFR-2).
"""

import asyncio

import openai

from kgb.extraction.prompts import build_extraction_prompt
from kgb.extraction.schemas import LLMExtractionResult
from kgb.models import (
    Chunk,
    Entity,
    EntityName,
    FilePath,
    Provenance,
    RelationshipLabel,
    Triple,
)


async def extract_triples(
    chunk: Chunk,
    client: openai.AsyncOpenAI,
    model: str,
    semaphore: asyncio.Semaphore,
    entity_types: list[str] | None = None,
    relationship_types: list[str] | None = None,
) -> list[Triple]:
    """Extract knowledge graph triples from a single text chunk via the LLM.

    Acquires ``semaphore`` before sending the API request to enforce the
    caller-specified concurrency limit.  Maps each ``LLMTriple`` in the
    response to a domain ``Triple`` with ``Provenance`` derived from the
    input ``Chunk``.

    Args:
        chunk: The document chunk to extract triples from.
        client: An injected ``openai.AsyncOpenAI`` client.
        model: The model identifier to use for the API call.
        semaphore: Concurrency gate — acquired around the API call.
        entity_types: Optional list of entity type constraints.  ``None`` or
            ``[]`` means unconstrained.
        relationship_types: Optional list of relationship type constraints.
            ``None`` or ``[]`` means unconstrained.

    Returns:
        A list of ``Triple`` domain objects extracted from the chunk.  May be
        empty if the LLM found no triples in the text.

    Raises:
        openai.APIError: Propagated uncaught if the API call fails.
        Exception: Any other exception from the API call propagates uncaught.
    """
    messages = build_extraction_prompt(
        chunk_text=chunk.text,
        entity_types=entity_types,
        relationship_types=relationship_types,
    )

    async with semaphore:
        response = await client.beta.chat.completions.parse(
            model=model,
            messages=messages,  # type: ignore[arg-type]
            response_format=LLMExtractionResult,
            temperature=0,
        )

    parsed = response.choices[0].message.parsed
    assert parsed is not None, (
        "LLM response.choices[0].message.parsed must not be None; "
        "the API returned an unparsed response"
    )
    extraction_result: LLMExtractionResult = parsed

    provenance = Provenance(
        source_file=FilePath(chunk.source_file),
        chunk_start=chunk.char_start,
        chunk_end=chunk.char_end,
    )

    return [
        Triple(
            subject=Entity(
                name=EntityName(llm_triple.subject.name),
                entity_type=llm_triple.subject.entity_type,
            ),
            predicate=RelationshipLabel(llm_triple.predicate),
            object_entity=Entity(
                name=EntityName(llm_triple.object.name),
                entity_type=llm_triple.object.entity_type,
            ),
            provenance=provenance,
        )
        for llm_triple in extraction_result.triples
    ]

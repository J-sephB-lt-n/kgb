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
- Token usage (input and output) is returned alongside extracted triples so
  the pipeline can display a running total in the progress bar.
"""

import asyncio
from dataclasses import dataclass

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


@dataclass(frozen=True)
class ExtractionResult:
    """The outcome of a single ``extract_triples`` call.

    Attributes:
        triples: Knowledge graph triples parsed from the LLM response.
        input_tokens: Number of prompt tokens consumed by this API call, as
            reported by ``response.usage.prompt_tokens``.
        output_tokens: Number of completion tokens produced by this API call,
            as reported by ``response.usage.completion_tokens``.
    """

    triples: list[Triple]
    input_tokens: int
    output_tokens: int


async def extract_triples(
    chunk: Chunk,
    client: openai.AsyncOpenAI,
    model: str,
    semaphore: asyncio.Semaphore,
    entity_types: list[str] | None = None,
    relationship_types: list[str] | None = None,
) -> ExtractionResult:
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
        An ``ExtractionResult`` containing the extracted triples plus the
        input and output token counts reported by the API.

    Raises:
        openai.APIError: Propagated uncaught if the API call fails.
        AssertionError: If ``response.usage`` is ``None`` (the API did not
            return token usage data).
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

    assert response.usage is not None, (
        "LLM response.usage must not be None; the API did not return token usage data"
    )

    extraction_result: LLMExtractionResult = parsed

    provenance = Provenance(
        source_file=FilePath(chunk.source_file),
        chunk_start=chunk.char_start,
        chunk_end=chunk.char_end,
    )

    triples = [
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

    return ExtractionResult(
        triples=triples,
        input_tokens=response.usage.prompt_tokens,
        output_tokens=response.usage.completion_tokens,
    )

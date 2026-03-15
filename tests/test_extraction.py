"""Unit tests for the KGB extraction layer (F04 — LLM Triple Extraction).

Tests cover:
- ``build_extraction_prompt`` (prompts.py): message structure, constraint injection
- ``extract_triples`` (extractor.py): happy path, empty/multi-triple responses,
  concurrency control, entity_type propagation, and API error propagation
- Schema model validation (schemas.py): ``LLMExtractionResult``, ``LLMTriple``

The ``openai.AsyncOpenAI`` client is mocked in every test — no real LLM calls
are made.  All tests complete in under 1 second.
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from kgb.extraction.prompts import build_extraction_prompt
from kgb.extraction.schemas import LLMEntity, LLMExtractionResult, LLMTriple
from kgb.extraction.extractor import ExtractionResult, extract_triples
from kgb.models import Chunk, FilePath, Triple


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_chunk(
    text: str = "Alice works at Acme Corp.",
    source_file: str = "doc.txt",
    char_start: int = 0,
    char_end: int | None = None,
) -> Chunk:
    """Return a valid Chunk for use in extractor tests."""
    effective_end = char_end if char_end is not None else len(text)
    return Chunk(
        text=text,
        source_file=FilePath(source_file),
        char_start=char_start,
        char_end=effective_end,
    )


def _make_llm_triple(
    subject_name: str = "Alice",
    predicate: str = "works-at",
    object_name: str = "Acme Corp",
    subject_type: str | None = None,
    object_type: str | None = None,
) -> LLMTriple:
    """Return a valid LLMTriple for use as a mock LLM response payload."""
    return LLMTriple(
        subject=LLMEntity(name=subject_name, entity_type=subject_type),
        predicate=predicate,
        object=LLMEntity(name=object_name, entity_type=object_type),
    )


def _make_mock_client(result: LLMExtractionResult) -> MagicMock:
    """Return a mock ``AsyncOpenAI`` client whose ``beta.chat.completions.parse``
    returns a response where ``choices[0].message.parsed`` is *result*.

    The mock response includes ``usage.prompt_tokens = 10`` and
    ``usage.completion_tokens = 5`` so that callers which read token counts
    receive valid integers.
    """
    mock_message = MagicMock()
    mock_message.parsed = result

    mock_choice = MagicMock()
    mock_choice.message = mock_message

    mock_usage = MagicMock()
    mock_usage.prompt_tokens = 10
    mock_usage.completion_tokens = 5

    mock_response = MagicMock()
    mock_response.choices = [mock_choice]
    mock_response.usage = mock_usage

    mock_parse = AsyncMock(return_value=mock_response)

    mock_client = MagicMock()
    mock_client.beta.chat.completions.parse = mock_parse

    return mock_client


# ---------------------------------------------------------------------------
# Group 1: build_extraction_prompt — unconstrained
# ---------------------------------------------------------------------------


def test_build_extraction_prompt_returns_two_messages_unconstrained() -> None:
    """With no constraints, the function returns a list of exactly two messages."""
    messages = build_extraction_prompt(
        chunk_text="Some text.",
        entity_types=None,
        relationship_types=None,
    )
    assert len(messages) == 2, "Expected exactly two messages (system + user)"


def test_build_extraction_prompt_has_system_and_user_roles_unconstrained() -> None:
    """The first message has role 'system' and the second has role 'user'."""
    messages = build_extraction_prompt(
        chunk_text="Some text.",
        entity_types=None,
        relationship_types=None,
    )
    assert messages[0]["role"] == "system", "First message must be the system message"
    assert messages[1]["role"] == "user", "Second message must be the user message"


def test_build_extraction_prompt_user_message_content_equals_chunk_text() -> None:
    """The user message content must be exactly the input chunk text."""
    chunk_text = "The quick brown fox jumps over the lazy dog."
    messages = build_extraction_prompt(
        chunk_text=chunk_text,
        entity_types=None,
        relationship_types=None,
    )
    assert messages[1]["content"] == chunk_text, (
        "User message content must equal the input chunk text exactly"
    )


def test_build_extraction_prompt_system_message_mentions_triples() -> None:
    """The system message describes the triple extraction task (contains 'triple')."""
    messages = build_extraction_prompt(
        chunk_text="Any text.",
        entity_types=None,
        relationship_types=None,
    )
    system_content: str = messages[0]["content"]
    assert "triple" in system_content.lower(), (
        "System message must mention 'triple' to describe the extraction task"
    )


def test_build_extraction_prompt_no_constraint_language_when_unconstrained() -> None:
    """With both constraints as None, the system message contains no constraint language."""
    messages = build_extraction_prompt(
        chunk_text="Any text.",
        entity_types=None,
        relationship_types=None,
    )
    system_content: str = messages[0]["content"].lower()
    constraint_phrases = ["only", "limit", "must be one of", "restrict"]
    for phrase in constraint_phrases:
        assert phrase not in system_content, (
            f"System message should not contain constraint language '{phrase}' "
            f"when both constraints are None"
        )


# ---------------------------------------------------------------------------
# Group 2: build_extraction_prompt — with constraints
# ---------------------------------------------------------------------------


def test_build_extraction_prompt_entity_types_appear_in_system_message() -> None:
    """Entity type names appear in the system message when entity_types is provided."""
    messages = build_extraction_prompt(
        chunk_text="Some text.",
        entity_types=["person", "organization"],
        relationship_types=None,
    )
    system_content: str = messages[0]["content"]
    assert "person" in system_content, "System message must contain 'person'"
    assert "organization" in system_content, (
        "System message must contain 'organization'"
    )


def test_build_extraction_prompt_relationship_types_appear_in_system_message() -> None:
    """Relationship type names appear in the system message when relationship_types is provided."""
    messages = build_extraction_prompt(
        chunk_text="Some text.",
        entity_types=None,
        relationship_types=["works-on", "depends-on"],
    )
    system_content: str = messages[0]["content"]
    assert "works-on" in system_content, "System message must contain 'works-on'"
    assert "depends-on" in system_content, "System message must contain 'depends-on'"


def test_build_extraction_prompt_both_constraints_appear_in_system_message() -> None:
    """Both entity and relationship type names appear when both constraints are provided."""
    messages = build_extraction_prompt(
        chunk_text="Some text.",
        entity_types=["person", "location"],
        relationship_types=["born-in", "lives-in"],
    )
    system_content: str = messages[0]["content"]
    for name in ["person", "location", "born-in", "lives-in"]:
        assert name in system_content, (
            f"System message must contain '{name}' when both constraints are given"
        )


def test_build_extraction_prompt_empty_entity_types_list_behaves_as_unconstrained() -> (
    None
):
    """With entity_types=[], the system message behaves as if no entity constraint was given."""
    messages_empty = build_extraction_prompt(
        chunk_text="Any text.",
        entity_types=[],
        relationship_types=None,
    )
    messages_none = build_extraction_prompt(
        chunk_text="Any text.",
        entity_types=None,
        relationship_types=None,
    )
    # Both should produce the same system message (no constraint clause injected)
    assert messages_empty[0]["content"] == messages_none[0]["content"], (
        "Empty entity_types list should produce the same system message as None"
    )


def test_build_extraction_prompt_empty_relationship_types_list_behaves_as_unconstrained() -> (
    None
):
    """With relationship_types=[], the system message behaves as if no relationship constraint was given."""
    messages_empty = build_extraction_prompt(
        chunk_text="Any text.",
        entity_types=None,
        relationship_types=[],
    )
    messages_none = build_extraction_prompt(
        chunk_text="Any text.",
        entity_types=None,
        relationship_types=None,
    )
    assert messages_empty[0]["content"] == messages_none[0]["content"], (
        "Empty relationship_types list should produce the same system message as None"
    )


# ---------------------------------------------------------------------------
# Group 3: extract_triples — happy path
# ---------------------------------------------------------------------------


async def test_extract_triples_happy_path_returns_one_triple() -> None:
    """Given a mock client returning one LLMTriple, extract_triples returns one Triple."""
    chunk = _make_chunk()
    llm_triple = _make_llm_triple(
        subject_name="Alice", predicate="works-at", object_name="Acme Corp"
    )
    llm_result = LLMExtractionResult(triples=[llm_triple])
    client = _make_mock_client(llm_result)
    semaphore = asyncio.Semaphore(5)

    result = await extract_triples(
        chunk=chunk,
        client=client,
        model="test-model",
        semaphore=semaphore,
    )

    assert isinstance(result, ExtractionResult), (
        "Return value must be an ExtractionResult"
    )
    assert len(result.triples) == 1, "Expected exactly one Triple in the result"
    assert isinstance(result.triples[0], Triple), (
        "Result elements must be Triple instances"
    )


async def test_extract_triples_subject_name_matches_llm_response() -> None:
    """The returned Triple.subject.name equals the LLMTriple.subject.name."""
    chunk = _make_chunk()
    llm_triple = _make_llm_triple(
        subject_name="Alice", predicate="works-at", object_name="Acme Corp"
    )
    client = _make_mock_client(LLMExtractionResult(triples=[llm_triple]))
    semaphore = asyncio.Semaphore(5)

    result = await extract_triples(
        chunk=chunk, client=client, model="test-model", semaphore=semaphore
    )

    assert result.triples[0].subject.name == "Alice", (
        "subject.name must match LLMTriple.subject.name"
    )


async def test_extract_triples_predicate_matches_llm_response() -> None:
    """The returned Triple.predicate equals the LLMTriple.predicate."""
    chunk = _make_chunk()
    llm_triple = _make_llm_triple(
        subject_name="Alice", predicate="works-at", object_name="Acme Corp"
    )
    client = _make_mock_client(LLMExtractionResult(triples=[llm_triple]))
    semaphore = asyncio.Semaphore(5)

    result = await extract_triples(
        chunk=chunk, client=client, model="test-model", semaphore=semaphore
    )

    assert result.triples[0].predicate == "works-at", (
        "predicate must match LLMTriple.predicate"
    )


async def test_extract_triples_object_name_matches_llm_response() -> None:
    """The returned Triple.object_entity.name equals the LLMTriple.object.name."""
    chunk = _make_chunk()
    llm_triple = _make_llm_triple(
        subject_name="Alice", predicate="works-at", object_name="Acme Corp"
    )
    client = _make_mock_client(LLMExtractionResult(triples=[llm_triple]))
    semaphore = asyncio.Semaphore(5)

    result = await extract_triples(
        chunk=chunk, client=client, model="test-model", semaphore=semaphore
    )

    assert result.triples[0].object_entity.name == "Acme Corp", (
        "object_entity.name must match LLMTriple.object.name"
    )


async def test_extract_triples_provenance_source_file_matches_chunk() -> None:
    """The returned Triple.provenance.source_file equals chunk.source_file."""
    chunk = _make_chunk(source_file="corpus.txt")
    client = _make_mock_client(LLMExtractionResult(triples=[_make_llm_triple()]))
    semaphore = asyncio.Semaphore(5)

    result = await extract_triples(
        chunk=chunk, client=client, model="test-model", semaphore=semaphore
    )

    assert result.triples[0].provenance.source_file == chunk.source_file, (
        "provenance.source_file must equal chunk.source_file"
    )


async def test_extract_triples_provenance_chunk_start_matches_chunk() -> None:
    """The returned Triple.provenance.chunk_start equals chunk.char_start."""
    chunk = _make_chunk(text="Alice works at Acme.", char_start=50, char_end=70)
    client = _make_mock_client(LLMExtractionResult(triples=[_make_llm_triple()]))
    semaphore = asyncio.Semaphore(5)

    result = await extract_triples(
        chunk=chunk, client=client, model="test-model", semaphore=semaphore
    )

    assert result.triples[0].provenance.chunk_start == 50, (
        "provenance.chunk_start must equal chunk.char_start"
    )


async def test_extract_triples_provenance_chunk_end_matches_chunk() -> None:
    """The returned Triple.provenance.chunk_end equals chunk.char_end."""
    chunk = _make_chunk(text="Alice works at Acme.", char_start=50, char_end=70)
    client = _make_mock_client(LLMExtractionResult(triples=[_make_llm_triple()]))
    semaphore = asyncio.Semaphore(5)

    result = await extract_triples(
        chunk=chunk, client=client, model="test-model", semaphore=semaphore
    )

    assert result.triples[0].provenance.chunk_end == 70, (
        "provenance.chunk_end must equal chunk.char_end"
    )


# ---------------------------------------------------------------------------
# Group 4: extract_triples — empty response
# ---------------------------------------------------------------------------


async def test_extract_triples_empty_response_returns_empty_list() -> None:
    """When the LLM returns triples=[], extract_triples returns an empty triples list."""
    chunk = _make_chunk()
    client = _make_mock_client(LLMExtractionResult(triples=[]))
    semaphore = asyncio.Semaphore(5)

    result = await extract_triples(
        chunk=chunk, client=client, model="test-model", semaphore=semaphore
    )

    assert result.triples == [], "Empty LLM response should yield an empty triples list"


# ---------------------------------------------------------------------------
# Group 5: extract_triples — multiple triples
# ---------------------------------------------------------------------------


async def test_extract_triples_multiple_triples_returns_correct_count() -> None:
    """When the LLM returns three triples, extract_triples returns three Triple objects."""
    chunk = _make_chunk()
    llm_triples = [
        _make_llm_triple("Alice", "works-at", "Acme"),
        _make_llm_triple("Bob", "reports-to", "Alice"),
        _make_llm_triple("Acme", "located-in", "London"),
    ]
    client = _make_mock_client(LLMExtractionResult(triples=llm_triples))
    semaphore = asyncio.Semaphore(5)

    result = await extract_triples(
        chunk=chunk, client=client, model="test-model", semaphore=semaphore
    )

    assert len(result.triples) == 3, (
        "Expected three Triple objects for three LLM triples"
    )


async def test_extract_triples_multiple_triples_all_have_correct_provenance() -> None:
    """Each of the returned Triple objects carries provenance from the input Chunk."""
    chunk = _make_chunk(
        text="Alice works at Acme. Bob reports to Alice. Acme is in London.",
        char_start=10,
        char_end=71,
    )
    llm_triples = [
        _make_llm_triple("Alice", "works-at", "Acme"),
        _make_llm_triple("Bob", "reports-to", "Alice"),
        _make_llm_triple("Acme", "located-in", "London"),
    ]
    client = _make_mock_client(LLMExtractionResult(triples=llm_triples))
    semaphore = asyncio.Semaphore(5)

    result = await extract_triples(
        chunk=chunk, client=client, model="test-model", semaphore=semaphore
    )

    for i, triple in enumerate(result.triples):
        assert triple.provenance.source_file == chunk.source_file, (
            f"Triple {i} provenance.source_file must equal chunk.source_file"
        )
        assert triple.provenance.chunk_start == chunk.char_start, (
            f"Triple {i} provenance.chunk_start must equal chunk.char_start"
        )
        assert triple.provenance.chunk_end == chunk.char_end, (
            f"Triple {i} provenance.chunk_end must equal chunk.char_end"
        )


async def test_extract_triples_multiple_triples_subject_names_preserved() -> None:
    """Each returned Triple carries the correct subject name from the LLM response."""
    chunk = _make_chunk()
    llm_triples = [
        _make_llm_triple("Alice", "works-at", "Acme"),
        _make_llm_triple("Bob", "reports-to", "Alice"),
        _make_llm_triple("Acme", "located-in", "London"),
    ]
    client = _make_mock_client(LLMExtractionResult(triples=llm_triples))
    semaphore = asyncio.Semaphore(5)

    result = await extract_triples(
        chunk=chunk, client=client, model="test-model", semaphore=semaphore
    )

    expected_subjects = ["Alice", "Bob", "Acme"]
    for i, (triple, expected) in enumerate(zip(result.triples, expected_subjects)):
        assert triple.subject.name == expected, (
            f"Triple {i} subject.name should be '{expected}', got '{triple.subject.name}'"
        )


# ---------------------------------------------------------------------------
# Group 6: extract_triples — concurrency control
# ---------------------------------------------------------------------------


async def test_extract_triples_semaphore_is_acquired() -> None:
    """The extractor acquires the semaphore before the API call.

    Uses a real asyncio.Semaphore(1) and two concurrent calls to confirm that
    at most one call proceeds at a time.  If the semaphore were not respected,
    both calls would start concurrently and the second call would begin before
    the first releases the lock.
    """
    chunk = _make_chunk()
    result = LLMExtractionResult(triples=[_make_llm_triple()])
    semaphore = asyncio.Semaphore(1)

    # Track the order in which calls start and finish
    in_flight: list[int] = []
    max_concurrent: list[int] = [0]
    currently_running: list[int] = [0]

    original_mock_client = _make_mock_client(result)

    async def _controlled_parse(*args: object, **kwargs: object) -> object:
        currently_running[0] += 1
        if currently_running[0] > max_concurrent[0]:
            max_concurrent[0] = currently_running[0]
        in_flight.append(currently_running[0])
        await asyncio.sleep(0)  # yield to allow other coroutines to run
        currently_running[0] -= 1
        return original_mock_client.beta.chat.completions.parse.return_value

    mock_client_a = _make_mock_client(result)
    mock_client_a.beta.chat.completions.parse = AsyncMock(side_effect=_controlled_parse)

    # Run two concurrent calls sharing the same Semaphore(1)
    await asyncio.gather(
        extract_triples(
            chunk=chunk, client=mock_client_a, model="test-model", semaphore=semaphore
        ),
        extract_triples(
            chunk=chunk, client=mock_client_a, model="test-model", semaphore=semaphore
        ),
    )

    assert max_concurrent[0] == 1, (
        "With Semaphore(1), at most one extract_triples call should run the API call "
        f"at a time; observed max concurrent = {max_concurrent[0]}"
    )


async def test_extract_triples_semaphore_released_after_call() -> None:
    """The semaphore is released after extract_triples completes, making it available again."""
    chunk = _make_chunk()
    client = _make_mock_client(LLMExtractionResult(triples=[]))
    semaphore = asyncio.Semaphore(1)

    await extract_triples(
        chunk=chunk, client=client, model="test-model", semaphore=semaphore
    )

    # After the call the semaphore should be fully released (value back to 1)
    # Trying to acquire it without waiting should succeed
    acquired = semaphore.locked()
    assert not acquired, "Semaphore should be released after extract_triples completes"


# ---------------------------------------------------------------------------
# Group 7: extract_triples — entity_type propagation
# ---------------------------------------------------------------------------


async def test_extract_triples_entity_type_propagated_when_set() -> None:
    """When the LLM returns entity_type='person', the domain Triple reflects it."""
    chunk = _make_chunk()
    llm_triple = _make_llm_triple(
        subject_name="Alice",
        predicate="is",
        object_name="Human",
        subject_type="person",
        object_type="concept",
    )
    client = _make_mock_client(LLMExtractionResult(triples=[llm_triple]))
    semaphore = asyncio.Semaphore(5)

    result = await extract_triples(
        chunk=chunk, client=client, model="test-model", semaphore=semaphore
    )

    assert result.triples[0].subject.entity_type == "person", (
        "subject.entity_type must be 'person' when LLM returns entity_type='person'"
    )
    assert result.triples[0].object_entity.entity_type == "concept", (
        "object_entity.entity_type must be 'concept' when LLM returns entity_type='concept'"
    )


async def test_extract_triples_entity_type_is_none_when_llm_returns_none() -> None:
    """When the LLM returns entity_type=None, the domain Triple has entity_type=None."""
    chunk = _make_chunk()
    llm_triple = _make_llm_triple(
        subject_name="Alice",
        predicate="knows",
        object_name="Bob",
        subject_type=None,
        object_type=None,
    )
    client = _make_mock_client(LLMExtractionResult(triples=[llm_triple]))
    semaphore = asyncio.Semaphore(5)

    result = await extract_triples(
        chunk=chunk, client=client, model="test-model", semaphore=semaphore
    )

    assert result.triples[0].subject.entity_type is None, (
        "subject.entity_type must be None when LLM entity_type is None"
    )
    assert result.triples[0].object_entity.entity_type is None, (
        "object_entity.entity_type must be None when LLM entity_type is None"
    )


# ---------------------------------------------------------------------------
# Group 8: extract_triples — API error propagation
# ---------------------------------------------------------------------------


async def test_extract_triples_api_error_propagates() -> None:
    """An openai.APIError raised by the client must propagate out of extract_triples."""
    import openai

    chunk = _make_chunk()
    semaphore = asyncio.Semaphore(5)

    mock_client = MagicMock()
    mock_client.beta.chat.completions.parse = AsyncMock(
        side_effect=openai.APIError(
            message="upstream error",
            request=MagicMock(),
            body=None,
        )
    )

    with pytest.raises(openai.APIError):
        await extract_triples(
            chunk=chunk, client=mock_client, model="test-model", semaphore=semaphore
        )


async def test_extract_triples_generic_exception_propagates() -> None:
    """Any generic exception raised by the client must propagate out of extract_triples."""
    chunk = _make_chunk()
    semaphore = asyncio.Semaphore(5)

    mock_client = MagicMock()
    mock_client.beta.chat.completions.parse = AsyncMock(
        side_effect=RuntimeError("unexpected failure")
    )

    with pytest.raises(RuntimeError, match="unexpected failure"):
        await extract_triples(
            chunk=chunk, client=mock_client, model="test-model", semaphore=semaphore
        )


# ---------------------------------------------------------------------------
# Group 9: Schema model validation
# ---------------------------------------------------------------------------


def test_llm_extraction_result_instantiation_with_triples() -> None:
    """LLMExtractionResult can be instantiated with a non-empty triples list."""
    llm_triple = _make_llm_triple()
    result = LLMExtractionResult(triples=[llm_triple])
    assert len(result.triples) == 1, "triples list should contain one element"
    assert result.triples[0] is llm_triple, (
        "triples[0] should be the provided LLMTriple"
    )


def test_llm_extraction_result_instantiation_with_empty_triples() -> None:
    """LLMExtractionResult can be instantiated with triples=[]."""
    result = LLMExtractionResult(triples=[])
    assert result.triples == [], "triples should be empty list"


def test_llm_triple_requires_subject_predicate_and_object() -> None:
    """LLMTriple can be instantiated with subject, predicate, and object fields."""
    subject = LLMEntity(name="Alice", entity_type="person")
    obj = LLMEntity(name="Acme", entity_type="organization")
    triple = LLMTriple(subject=subject, predicate="works-at", object=obj)
    assert triple.subject.name == "Alice", "subject.name should match"
    assert triple.predicate == "works-at", "predicate should match"
    assert triple.object.name == "Acme", "object.name should match"


def test_llm_entity_with_entity_type_none() -> None:
    """LLMEntity can be instantiated with entity_type=None."""
    entity = LLMEntity(name="Alice", entity_type=None)
    assert entity.name == "Alice", "name should match"
    assert entity.entity_type is None, "entity_type should be None"


def test_llm_entity_without_entity_type_defaults_to_none() -> None:
    """LLMEntity entity_type defaults to None when not provided."""
    entity = LLMEntity(name="Alice")
    assert entity.entity_type is None, "entity_type should default to None"


def test_llm_extraction_result_triples_field_is_list() -> None:
    """LLMExtractionResult.triples is a list of LLMTriple instances."""
    triple1 = _make_llm_triple("A", "rel", "B")
    triple2 = _make_llm_triple("C", "rel", "D")
    result = LLMExtractionResult(triples=[triple1, triple2])
    assert isinstance(result.triples, list), "triples must be a list"
    assert all(isinstance(t, LLMTriple) for t in result.triples), (
        "Every element in triples must be an LLMTriple instance"
    )

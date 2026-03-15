"""Unit tests for the KGB core domain models (F02 — Core Domain Models).

Tests exercise the expected behaviours of Provenance, Entity, Triple, and Chunk
Pydantic models.

All tests complete in under 1 second (no I/O, no network calls).
"""

import pytest
from pydantic import ValidationError

from kgb.models import (
    Chunk,
    Entity,
    FilePath,
    EntityName,
    RelationshipLabel,
    Provenance,
    Triple,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_provenance(
    source_file: str = "doc.txt",
    chunk_start: int = 0,
    chunk_end: int = 100,
) -> Provenance:
    """Return a valid Provenance instance for use in other test helpers."""
    return Provenance(
        source_file=FilePath(source_file),
        chunk_start=chunk_start,
        chunk_end=chunk_end,
    )


def _make_entity(name: str = "Alice", entity_type: str | None = None) -> Entity:
    """Return a valid Entity instance for use in other test helpers."""
    return Entity(name=EntityName(name), entity_type=entity_type)


def _make_triple(
    subject: Entity | None = None,
    predicate: str = "knows",
    object_entity: Entity | None = None,
    provenance: Provenance | None = None,
) -> Triple:
    """Return a valid Triple instance for use in other test helpers."""
    return Triple(
        subject=subject or _make_entity("Alice"),
        predicate=RelationshipLabel(predicate),
        object_entity=object_entity or _make_entity("Bob"),
        provenance=provenance or _make_provenance(),
    )


# ---------------------------------------------------------------------------
# Group 1: Provenance instantiation and validation
# ---------------------------------------------------------------------------


def test_provenance_valid_instantiation() -> None:
    """A Provenance can be instantiated with valid source_file, chunk_start, chunk_end."""
    prov = Provenance(source_file=FilePath("doc.txt"), chunk_start=0, chunk_end=100)
    assert prov.source_file == "doc.txt", "source_file should match"
    assert prov.chunk_start == 0, "chunk_start should match"
    assert prov.chunk_end == 100, "chunk_end should match"


def test_provenance_chunk_end_must_be_greater_than_chunk_start() -> None:
    """A Provenance with chunk_end <= chunk_start raises ValidationError."""
    with pytest.raises(ValidationError, match="chunk"):
        Provenance(source_file=FilePath("doc.txt"), chunk_start=100, chunk_end=50)


def test_provenance_chunk_start_must_be_non_negative() -> None:
    """A Provenance with negative chunk_start raises ValidationError."""
    with pytest.raises(ValidationError, match="chunk"):
        Provenance(source_file=FilePath("doc.txt"), chunk_start=-1, chunk_end=100)


def test_provenance_equal_chunk_start_and_end_is_invalid() -> None:
    """A Provenance with chunk_start == chunk_end (empty range) raises ValidationError."""
    with pytest.raises(ValidationError, match="chunk"):
        Provenance(source_file=FilePath("doc.txt"), chunk_start=50, chunk_end=50)


# ---------------------------------------------------------------------------
# Group 2: Entity instantiation and validation
# ---------------------------------------------------------------------------


def test_entity_with_name_only() -> None:
    """An Entity can be instantiated with only a name (entity_type is optional)."""
    entity = Entity(name=EntityName("Alice"))
    assert entity.name == "Alice", "name should match"
    assert entity.entity_type is None, "entity_type should default to None"


def test_entity_with_name_and_type() -> None:
    """An Entity can be instantiated with both name and entity_type."""
    entity = Entity(name=EntityName("Alice"), entity_type="person")
    assert entity.name == "Alice", "name should match"
    assert entity.entity_type == "person", "entity_type should match"


def test_entity_empty_name_raises_validation_error() -> None:
    """An Entity with an empty name raises ValidationError."""
    with pytest.raises(ValidationError):
        Entity(name=EntityName(""))


# ---------------------------------------------------------------------------
# Group 3: Triple instantiation and validation
# ---------------------------------------------------------------------------


def test_triple_valid_instantiation() -> None:
    """A Triple can be instantiated from two Entities, a predicate, and a Provenance."""
    subject = _make_entity("Alice")
    obj = _make_entity("Bob")
    prov = _make_provenance()
    triple = Triple(
        subject=subject,
        predicate=RelationshipLabel("knows"),
        object_entity=obj,
        provenance=prov,
    )
    assert triple.object_entity == obj, "object_entity should match"
    assert triple.provenance == prov, "provenance should match"


def test_triple_empty_predicate_raises_validation_error() -> None:
    """A Triple with an empty predicate raises ValidationError."""
    with pytest.raises(ValidationError):
        Triple(
            subject=_make_entity("Alice"),
            predicate=RelationshipLabel(""),
            object_entity=_make_entity("Bob"),
            provenance=_make_provenance(),
        )


def test_triple_field_accessors_return_correct_values() -> None:
    """Accessing .subject, .predicate, .object_entity, and .provenance returns correct values."""
    prov = _make_provenance(source_file="corpus.txt", chunk_start=10, chunk_end=200)
    subject = _make_entity("OpenAI", entity_type="organization")
    obj = _make_entity("GPT-4", entity_type="technology")
    triple = Triple(
        subject=subject,
        predicate=RelationshipLabel("created"),
        object_entity=obj,
        provenance=prov,
    )

    assert triple.subject.name == "OpenAI", "subject.name should match"
    assert triple.subject.entity_type == "organization", (
        "subject.entity_type should match"
    )
    assert triple.predicate == "created", "predicate should match"
    assert triple.object_entity.name == "GPT-4", "object_entity.name should match"
    assert triple.object_entity.entity_type == "technology", (
        "object_entity.entity_type should match"
    )
    assert triple.provenance.source_file == "corpus.txt", (
        "provenance.source_file should match"
    )
    assert triple.provenance.chunk_start == 10, "provenance.chunk_start should match"
    assert triple.provenance.chunk_end == 200, "provenance.chunk_end should match"


# ---------------------------------------------------------------------------
# Group 4: Chunk instantiation and validation
# ---------------------------------------------------------------------------


def test_chunk_valid_instantiation() -> None:
    """A Chunk can be instantiated with text, source_file, char_start, and char_end."""
    chunk = Chunk(
        text="Hello world", source_file=FilePath("doc.txt"), char_start=0, char_end=11
    )
    assert chunk.text == "Hello world", "text should match"
    assert chunk.source_file == "doc.txt", "source_file should match"
    assert chunk.char_start == 0, "char_start should match"
    assert chunk.char_end == 11, "char_end should match"


def test_chunk_char_end_must_be_greater_than_char_start() -> None:
    """A Chunk with char_end <= char_start raises ValidationError."""
    with pytest.raises(ValidationError, match="char"):
        Chunk(
            text="Hello world",
            source_file=FilePath("doc.txt"),
            char_start=50,
            char_end=10,
        )


def test_chunk_char_start_must_be_non_negative() -> None:
    """A Chunk with negative char_start raises ValidationError."""
    with pytest.raises(ValidationError, match="char"):
        Chunk(
            text="Hello world",
            source_file=FilePath("doc.txt"),
            char_start=-1,
            char_end=100,
        )


def test_chunk_empty_text_raises_validation_error() -> None:
    """A Chunk with empty text raises ValidationError (zero-length chunk is meaningless)."""
    with pytest.raises(ValidationError):
        Chunk(text="", source_file=FilePath("doc.txt"), char_start=0, char_end=100)


# ---------------------------------------------------------------------------
# Group 5: Immutability
# ---------------------------------------------------------------------------


def test_provenance_is_immutable() -> None:
    """Attempting to mutate a field on a frozen Provenance raises an error."""
    prov = _make_provenance()
    with pytest.raises((ValidationError, TypeError)):
        prov.chunk_start = 999


def test_entity_is_immutable() -> None:
    """Attempting to mutate a field on a frozen Entity raises an error."""
    entity = _make_entity("Alice")
    with pytest.raises((ValidationError, TypeError)):
        entity.name = "Eve"  # type: ignore[misc]


def test_triple_is_immutable() -> None:
    """Attempting to mutate a field on a frozen Triple raises an error."""
    triple = _make_triple()
    with pytest.raises((ValidationError, TypeError)):
        triple.predicate = "hates"  # type: ignore[misc]


def test_chunk_is_immutable() -> None:
    """Attempting to mutate a field on a frozen Chunk raises an error."""
    chunk = Chunk(
        text="Hello world", source_file=FilePath("doc.txt"), char_start=0, char_end=11
    )
    with pytest.raises((ValidationError, TypeError)):
        chunk.text = "Modified"


# ---------------------------------------------------------------------------
# Group 6: Serialisation round-trip
# ---------------------------------------------------------------------------


def test_triple_model_dump_returns_expected_dict_structure() -> None:
    """model_dump() on a Triple returns the expected plain-dict structure."""
    prov = _make_provenance(source_file="test.txt", chunk_start=0, chunk_end=50)
    subject = _make_entity("Alice", entity_type="person")
    obj = _make_entity("Bob", entity_type="person")
    triple = Triple(
        subject=subject,
        predicate=RelationshipLabel("knows"),
        object_entity=obj,
        provenance=prov,
    )

    dumped = triple.model_dump()

    assert isinstance(dumped, dict), "model_dump() should return a dict"
    assert "subject" in dumped, "dump should contain 'subject'"
    assert "predicate" in dumped, "dump should contain 'predicate'"
    # object_entity may be serialised as "object_entity" or aliased to "object"
    assert "object_entity" in dumped or "object" in dumped, (
        "dump should contain 'object_entity' or 'object'"
    )
    assert "provenance" in dumped, "dump should contain 'provenance'"

    subject_dict = dumped["subject"]
    assert isinstance(subject_dict, dict), "subject should serialise to dict"
    assert subject_dict.get("name") == "Alice", "subject.name should round-trip"
    assert subject_dict.get("entity_type") == "person", (
        "subject.entity_type should round-trip"
    )

    prov_dict = dumped["provenance"]
    assert isinstance(prov_dict, dict), "provenance should serialise to dict"
    assert prov_dict.get("source_file") == "test.txt", (
        "provenance.source_file should round-trip"
    )
    assert prov_dict.get("chunk_start") == 0, "provenance.chunk_start should round-trip"
    assert prov_dict.get("chunk_end") == 50, "provenance.chunk_end should round-trip"


def test_triple_model_validate_from_model_dump_reconstructs_original() -> None:
    """Triple.model_validate(triple.model_dump()) reconstructs the original object."""
    original = _make_triple(
        subject=_make_entity("Alice", entity_type="person"),
        predicate="knows",
        object_entity=_make_entity("Bob", entity_type="person"),
        provenance=_make_provenance(
            source_file="corpus.txt", chunk_start=5, chunk_end=200
        ),
    )
    reconstructed = Triple.model_validate(original.model_dump())

    assert reconstructed.subject.name == original.subject.name, (
        "subject.name should round-trip"
    )
    assert reconstructed.predicate == original.predicate, "predicate should round-trip"
    assert reconstructed.object_entity.name == original.object_entity.name, (
        "object_entity.name should round-trip"
    )
    assert reconstructed.provenance.source_file == original.provenance.source_file, (
        "provenance.source_file should round-trip"
    )
    assert reconstructed.provenance.chunk_start == original.provenance.chunk_start, (
        "provenance.chunk_start should round-trip"
    )
    assert reconstructed.provenance.chunk_end == original.provenance.chunk_end, (
        "provenance.chunk_end should round-trip"
    )

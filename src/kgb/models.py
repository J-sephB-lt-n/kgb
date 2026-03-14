"""Core domain models for the KGB knowledge graph pipeline.

All Pydantic models representing the data contract shared across the pipeline
stages (ingestion → extraction → postprocessing → output) are defined here.
Centralising them in a single module avoids circular imports between subpackages.
"""

from typing import NewType

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

# ---------------------------------------------------------------------------
# Semantic type aliases
# ---------------------------------------------------------------------------

EntityName = NewType("EntityName", str)
"""A normalized entity name string."""

RelationshipLabel = NewType("RelationshipLabel", str)
"""A normalized predicate / relationship label string."""

FilePath = NewType("FilePath", str)
"""An absolute or relative file path string."""


# ---------------------------------------------------------------------------
# Domain models
# ---------------------------------------------------------------------------


class Provenance(BaseModel):
    """Tracks the origin of a triple within a source document.

    Attributes:
        source_file: Path to the document from which the triple was extracted.
        chunk_start: Byte/character offset of the start of the source chunk.
        chunk_end: Byte/character offset of the end of the source chunk (exclusive).
    """

    model_config = ConfigDict(frozen=True)

    source_file: FilePath
    chunk_start: int
    chunk_end: int

    @model_validator(mode="after")
    def _validate_chunk_range(self) -> "Provenance":
        """Ensure chunk offsets form a valid, non-empty range."""
        if self.chunk_start < 0:
            raise ValueError(
                f"chunk_start must be non-negative, got {self.chunk_start}"
            )
        if self.chunk_end <= self.chunk_start:
            raise ValueError(
                f"chunk_end ({self.chunk_end}) must be greater than "
                f"chunk_start ({self.chunk_start})"
            )
        return self


class Entity(BaseModel):
    """Represents a named entity extracted from the source text.

    Attributes:
        name: The entity's canonical name (non-empty).
        entity_type: Optional type label (e.g. "person", "organization").
    """

    model_config = ConfigDict(frozen=True)

    name: EntityName
    entity_type: str | None = None

    @field_validator("name")
    @classmethod
    def _name_must_not_be_empty(cls, value: EntityName) -> EntityName:
        """Reject empty entity names."""
        if not value:
            raise ValueError("Entity name must not be empty")
        return value


class Triple(BaseModel):
    """A single (subject, predicate, object) knowledge graph triple.

    Attributes:
        subject: The subject entity of the triple.
        predicate: The relationship label linking subject to object.
        object_entity: The object entity of the triple.
        provenance: Metadata describing where this triple was extracted from.
    """

    model_config = ConfigDict(frozen=True)

    subject: Entity
    predicate: RelationshipLabel
    object_entity: Entity
    provenance: Provenance

    @field_validator("predicate")
    @classmethod
    def _predicate_must_not_be_empty(cls, value: RelationshipLabel) -> RelationshipLabel:
        """Reject empty predicate strings."""
        if not value:
            raise ValueError("Triple predicate must not be empty")
        return value


class Chunk(BaseModel):
    """A contiguous slice of text from a source document.

    Attributes:
        text: The chunk's text content (non-empty).
        source_file: Path to the document this chunk was taken from.
        char_start: Character offset of the first character in the original file.
        char_end: Character offset one past the last character (exclusive).
    """

    model_config = ConfigDict(frozen=True)

    text: str
    source_file: FilePath
    char_start: int
    char_end: int

    @field_validator("text")
    @classmethod
    def _text_must_not_be_empty(cls, value: str) -> str:
        """Reject empty chunk text."""
        if not value:
            raise ValueError("Chunk text must not be empty")
        return value

    @model_validator(mode="after")
    def _validate_char_range(self) -> "Chunk":
        """Ensure character offsets form a valid, non-empty range."""
        if self.char_start < 0:
            raise ValueError(
                f"char_start must be non-negative, got {self.char_start}"
            )
        if self.char_end <= self.char_start:
            raise ValueError(
                f"char_end ({self.char_end}) must be greater than "
                f"char_start ({self.char_start})"
            )
        return self

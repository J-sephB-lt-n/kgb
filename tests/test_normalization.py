"""Unit tests for the KGB postprocessing normalization layer (F05 — Normalization & Deduplication).

Tests cover:
- ``normalize_text``: Unicode NFC, strip, internal whitespace collapse, lowercase
- ``normalize_triple``: field-level normalization of entity names and predicate;
  provenance and entity_type are preserved unchanged
- ``normalize_triples``: batch convenience wrapper

All tests complete in under 1 second (no I/O, no network calls).
"""

import unicodedata

import pytest

from kgb.postprocessing.normalization import normalize_text, normalize_triple, normalize_triples
from kgb.models import Entity, EntityName, FilePath, Provenance, RelationshipLabel, Triple


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_provenance(
    source_file: str = "doc.txt",
    chunk_start: int = 0,
    chunk_end: int = 100,
) -> Provenance:
    """Return a valid Provenance instance for use in tests."""
    return Provenance(source_file=FilePath(source_file), chunk_start=chunk_start, chunk_end=chunk_end)


def _make_entity(name: str = "Alice", entity_type: str | None = None) -> Entity:
    """Return a valid Entity instance for use in tests."""
    return Entity(name=EntityName(name), entity_type=entity_type)


def _make_triple(
    subject_name: str = "Alice",
    predicate: str = "knows",
    object_name: str = "Bob",
    subject_type: str | None = None,
    object_type: str | None = None,
    source_file: str = "doc.txt",
    chunk_start: int = 0,
    chunk_end: int = 100,
) -> Triple:
    """Return a valid Triple instance for use in tests."""
    return Triple(
        subject=_make_entity(name=subject_name, entity_type=subject_type),
        predicate=RelationshipLabel(predicate),
        object_entity=_make_entity(name=object_name, entity_type=object_type),
        provenance=_make_provenance(source_file=source_file, chunk_start=chunk_start, chunk_end=chunk_end),
    )


# ---------------------------------------------------------------------------
# Group 1: normalize_text() — basic transformations
# ---------------------------------------------------------------------------


def test_normalize_text_lowercases_single_word() -> None:
    """normalize_text lowercases a single uppercase word."""
    assert normalize_text("Alice") == "alice", "Single word should be lowercased"


def test_normalize_text_lowercases_multiple_words() -> None:
    """normalize_text lowercases all words in a multi-word string."""
    assert normalize_text("BOB SMITH") == "bob smith", "All caps should become all lowercase"


def test_normalize_text_strips_leading_whitespace() -> None:
    """normalize_text strips leading whitespace."""
    assert normalize_text("  alice  ") == "alice", "Leading and trailing spaces should be stripped"


def test_normalize_text_strips_leading_tab_and_trailing_newline() -> None:
    """normalize_text strips a leading tab and trailing newline."""
    assert normalize_text("\talice\n") == "alice", "Leading tab and trailing newline should be stripped"


def test_normalize_text_collapses_internal_double_spaces() -> None:
    """normalize_text collapses multiple consecutive spaces to a single space."""
    assert normalize_text("alice  bob") == "alice bob", "Double internal spaces should collapse to one"


def test_normalize_text_collapses_internal_tab_and_newline() -> None:
    """normalize_text collapses mixed internal whitespace (tab, newline) to a single space."""
    assert normalize_text("alice\t\ncharlie") == "alice charlie", (
        "Internal tab+newline should collapse to a single space"
    )


def test_normalize_text_unicode_nfc_precomposed_and_decomposed_match() -> None:
    """normalize_text normalizes both composed and decomposed Unicode to the same string.

    NFC normalization ensures that 'é' represented as two code points (e + combining accent)
    and as a single pre-composed code point both produce the same output.
    """
    precomposed = "\u00e9"  # é — single codepoint
    decomposed = "e\u0301"   # e + combining acute accent (two codepoints)
    assert unicodedata.is_normalized("NFC", precomposed), "Test fixture: precomposed should already be NFC"
    assert not unicodedata.is_normalized("NFC", decomposed), "Test fixture: decomposed should not be NFC"
    # After normalize_text both must be equal (NFC applied)
    assert normalize_text(precomposed) == normalize_text(decomposed), (
        "Pre-composed and decomposed é should normalize to the same string"
    )


def test_normalize_text_idempotent_on_plain_string() -> None:
    """normalize_text(normalize_text(x)) == normalize_text(x) for a plain string."""
    x = "  Hello   World  "
    assert normalize_text(normalize_text(x)) == normalize_text(x), (
        "normalize_text must be idempotent"
    )


def test_normalize_text_idempotent_on_already_normalized_string() -> None:
    """normalize_text(normalize_text(x)) == normalize_text(x) for an already-normalized string."""
    x = "alice bob charlie"
    assert normalize_text(normalize_text(x)) == normalize_text(x), (
        "normalize_text must be idempotent on an already-normalized string"
    )


def test_normalize_text_idempotent_on_mixed_case_with_whitespace() -> None:
    """normalize_text is idempotent when applied to a mixed-case, whitespace-padded string."""
    x = "  ORGANIZATION  NAME  "
    assert normalize_text(normalize_text(x)) == normalize_text(x), (
        "normalize_text must be idempotent on mixed-case, padded strings"
    )


def test_normalize_text_empty_string_returns_empty_string() -> None:
    """normalize_text('') returns '' without raising an exception."""
    assert normalize_text("") == "", "Empty string should normalize to empty string"


def test_normalize_text_returns_str_type() -> None:
    """normalize_text always returns a str."""
    result = normalize_text("hello")
    assert isinstance(result, str), "normalize_text must return a str"


# ---------------------------------------------------------------------------
# Group 2: normalize_triple() — field-level normalization
# ---------------------------------------------------------------------------


def test_normalize_triple_lowercases_subject_name() -> None:
    """normalize_triple lowercases the subject entity name."""
    triple = _make_triple(subject_name="Alice")
    result = normalize_triple(triple)
    assert result.subject.name == "alice", "subject.name should be lowercased"


def test_normalize_triple_strips_subject_name() -> None:
    """normalize_triple strips leading/trailing whitespace from the subject entity name."""
    triple = _make_triple(subject_name="  Alice  ")
    result = normalize_triple(triple)
    assert result.subject.name == "alice", "subject.name should be stripped and lowercased"


def test_normalize_triple_lowercases_object_entity_name() -> None:
    """normalize_triple lowercases the object entity name."""
    triple = _make_triple(object_name="Acme Corp")
    result = normalize_triple(triple)
    assert result.object_entity.name == "acme corp", "object_entity.name should be lowercased"


def test_normalize_triple_strips_object_entity_name() -> None:
    """normalize_triple strips leading/trailing whitespace from the object entity name."""
    triple = _make_triple(object_name="  Acme Corp  ")
    result = normalize_triple(triple)
    assert result.object_entity.name == "acme corp", "object_entity.name should be stripped and lowercased"


def test_normalize_triple_lowercases_predicate() -> None:
    """normalize_triple lowercases the predicate."""
    triple = _make_triple(predicate="Works-At")
    result = normalize_triple(triple)
    assert result.predicate == "works-at", "predicate should be lowercased"


def test_normalize_triple_strips_predicate() -> None:
    """normalize_triple strips leading/trailing whitespace from the predicate."""
    triple = _make_triple(predicate="  works-at  ")
    result = normalize_triple(triple)
    assert result.predicate == "works-at", "predicate should be stripped and lowercased"


def test_normalize_triple_preserves_provenance_unchanged() -> None:
    """normalize_triple preserves the provenance object exactly (source_file, chunk_start, chunk_end)."""
    triple = _make_triple(source_file="original/path.txt", chunk_start=42, chunk_end=999)
    result = normalize_triple(triple)
    assert result.provenance.source_file == "original/path.txt", "provenance.source_file must be preserved"
    assert result.provenance.chunk_start == 42, "provenance.chunk_start must be preserved"
    assert result.provenance.chunk_end == 999, "provenance.chunk_end must be preserved"


def test_normalize_triple_preserves_subject_entity_type_unchanged() -> None:
    """normalize_triple does NOT normalize the subject entity_type (preserved as-is)."""
    triple = _make_triple(subject_name="Alice", subject_type="Person")
    result = normalize_triple(triple)
    assert result.subject.entity_type == "Person", (
        "subject.entity_type must be preserved as-is (not lowercased)"
    )


def test_normalize_triple_preserves_object_entity_type_unchanged() -> None:
    """normalize_triple does NOT normalize the object entity_type (preserved as-is)."""
    triple = _make_triple(object_name="Acme", object_type="Organization")
    result = normalize_triple(triple)
    assert result.object_entity.entity_type == "Organization", (
        "object_entity.entity_type must be preserved as-is (not lowercased)"
    )


def test_normalize_triple_preserves_none_entity_type() -> None:
    """normalize_triple preserves entity_type=None on both subject and object."""
    triple = _make_triple(subject_type=None, object_type=None)
    result = normalize_triple(triple)
    assert result.subject.entity_type is None, "subject.entity_type=None must be preserved"
    assert result.object_entity.entity_type is None, "object_entity.entity_type=None must be preserved"


def test_normalize_triple_returns_new_triple_instance() -> None:
    """normalize_triple returns a new Triple instance, not the original (frozen models require this)."""
    triple = _make_triple(subject_name="Alice")
    result = normalize_triple(triple)
    assert result is not triple, "normalize_triple must return a new Triple, not the original"


def test_normalize_triple_return_type_is_triple() -> None:
    """normalize_triple returns an instance of Triple."""
    triple = _make_triple()
    result = normalize_triple(triple)
    assert isinstance(result, Triple), "normalize_triple must return a Triple instance"


# ---------------------------------------------------------------------------
# Group 3: normalize_triples() — batch normalization
# ---------------------------------------------------------------------------


def test_normalize_triples_empty_input_returns_empty_list() -> None:
    """normalize_triples([]) returns []."""
    result = normalize_triples([])
    assert result == [], "Empty input should produce empty output"


def test_normalize_triples_single_triple_returns_single_normalized_triple() -> None:
    """normalize_triples with a one-element list returns a one-element list of normalized Triple."""
    triple = _make_triple(subject_name="Alice", predicate="Works-At", object_name="Acme Corp")
    result = normalize_triples([triple])
    assert len(result) == 1, "Single-element input should produce single-element output"
    assert result[0].subject.name == "alice", "subject.name should be normalized"
    assert result[0].predicate == "works-at", "predicate should be normalized"
    assert result[0].object_entity.name == "acme corp", "object_entity.name should be normalized"


def test_normalize_triples_multiple_triples_all_normalized() -> None:
    """normalize_triples normalizes every triple in a multi-element list."""
    triples = [
        _make_triple(subject_name="Alice", predicate="Works-At", object_name="Acme"),
        _make_triple(subject_name="BOB", predicate="REPORTS-TO", object_name="Alice"),
        _make_triple(subject_name="Acme", predicate="Located-In", object_name="London"),
    ]
    result = normalize_triples(triples)
    assert len(result) == 3, "Output should contain the same number of triples as input"
    assert result[0].subject.name == "alice", "First triple subject.name should be normalized"
    assert result[1].subject.name == "bob", "Second triple subject.name should be normalized"
    assert result[2].predicate == "located-in", "Third triple predicate should be normalized"


def test_normalize_triples_preserves_input_order() -> None:
    """normalize_triples preserves the relative order of triples in the output."""
    triples = [
        _make_triple(subject_name="Charlie"),
        _make_triple(subject_name="Alice"),
        _make_triple(subject_name="Bob"),
    ]
    result = normalize_triples(triples)
    assert [t.subject.name for t in result] == ["charlie", "alice", "bob"], (
        "Output order should match input order"
    )


def test_normalize_triples_returns_list_type() -> None:
    """normalize_triples returns a list."""
    result = normalize_triples([_make_triple()])
    assert isinstance(result, list), "normalize_triples must return a list"

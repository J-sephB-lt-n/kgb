"""Unit tests for the KGB postprocessing deduplication layer (F05 — Normalization & Deduplication).

Tests cover ``deduplicate_triples`` (deduplication.py):
- Basic deduplication (empty input, no duplicates, duplicate pairs)
- Key equality semantics (entity_type and provenance excluded from the key)
- Ordering and stability (first occurrence retained, relative order preserved)
- Integration: normalization then deduplication catches case/whitespace duplicates

``deduplicate_triples`` assumes pre-normalized input.  Integration tests call
``normalize_triples`` first to model the correct pipeline order.

All tests complete in under 1 second (no I/O, no network calls).
"""

from kgb.postprocessing.deduplication import deduplicate_triples
from kgb.postprocessing.normalization import normalize_triples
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


def _make_entity(name: str = "alice", entity_type: str | None = None) -> Entity:
    """Return a valid Entity instance for use in tests.

    Note: helpers in this file use pre-normalized (lowercase) names by default to
    match the contract that deduplicate_triples expects pre-normalized input.
    """
    return Entity(name=EntityName(name), entity_type=entity_type)


def _make_triple(
    subject_name: str = "alice",
    predicate: str = "knows",
    object_name: str = "bob",
    subject_type: str | None = None,
    object_type: str | None = None,
    source_file: str = "doc.txt",
    chunk_start: int = 0,
    chunk_end: int = 100,
) -> Triple:
    """Return a valid pre-normalized Triple for use in deduplication tests."""
    return Triple(
        subject=_make_entity(name=subject_name, entity_type=subject_type),
        predicate=RelationshipLabel(predicate),
        object_entity=_make_entity(name=object_name, entity_type=object_type),
        provenance=_make_provenance(source_file=source_file, chunk_start=chunk_start, chunk_end=chunk_end),
    )


# ---------------------------------------------------------------------------
# Group 4: deduplicate_triples() — basic deduplication
# ---------------------------------------------------------------------------


def test_deduplicate_triples_empty_input_returns_empty_list() -> None:
    """deduplicate_triples([]) returns []."""
    result = deduplicate_triples([])
    assert result == [], "Empty input should produce empty output"


def test_deduplicate_triples_no_duplicates_returns_all_triples() -> None:
    """deduplicate_triples with no duplicates returns all triples (order preserved)."""
    triples = [
        _make_triple(subject_name="alice", predicate="knows", object_name="bob"),
        _make_triple(subject_name="bob", predicate="reports-to", object_name="charlie"),
        _make_triple(subject_name="charlie", predicate="manages", object_name="alice"),
    ]
    result = deduplicate_triples(triples)
    assert len(result) == 3, "Three distinct triples should all be retained"


def test_deduplicate_triples_single_duplicate_pair_returns_one_triple() -> None:
    """When two triples have the same (subject, predicate, object) key, only one is returned."""
    triple_a = _make_triple(subject_name="alice", predicate="knows", object_name="bob")
    triple_b = _make_triple(subject_name="alice", predicate="knows", object_name="bob")
    result = deduplicate_triples([triple_a, triple_b])
    assert len(result) == 1, "Duplicate pair should deduplicate to a single triple"


def test_deduplicate_triples_single_duplicate_pair_retains_first_occurrence() -> None:
    """When two triples are duplicates, the first occurrence (by input order) is kept."""
    triple_first = _make_triple(
        subject_name="alice", predicate="knows", object_name="bob",
        source_file="first.txt", chunk_start=0, chunk_end=50,
    )
    triple_second = _make_triple(
        subject_name="alice", predicate="knows", object_name="bob",
        source_file="second.txt", chunk_start=100, chunk_end=200,
    )
    result = deduplicate_triples([triple_first, triple_second])
    assert result[0].provenance.source_file == "first.txt", (
        "First occurrence should be retained when deduplicating"
    )


def test_deduplicate_triples_multiple_duplicates_each_unique_key_appears_once() -> None:
    """After deduplication, each unique (subject, predicate, object) key appears exactly once."""
    triples = [
        _make_triple("alice", "knows", "bob"),
        _make_triple("alice", "knows", "bob"),    # duplicate of index 0
        _make_triple("bob", "works-at", "acme"),
        _make_triple("bob", "works-at", "acme"),  # duplicate of index 2
        _make_triple("alice", "knows", "bob"),    # another duplicate of index 0
    ]
    result = deduplicate_triples(triples)
    assert len(result) == 2, "Five triples with two unique keys should deduplicate to two"


def test_deduplicate_triples_returns_list_type() -> None:
    """deduplicate_triples returns a list."""
    result = deduplicate_triples([_make_triple()])
    assert isinstance(result, list), "deduplicate_triples must return a list"


# ---------------------------------------------------------------------------
# Group 5: deduplicate_triples() — key equality semantics
# ---------------------------------------------------------------------------


def test_deduplicate_triples_different_entity_types_same_names_are_duplicates() -> None:
    """Two triples with the same (subject.name, predicate, object.name) but different entity_types
    are considered duplicates — entity_type is not part of the deduplication key.
    """
    triple_person = _make_triple(
        subject_name="alice", predicate="knows", object_name="bob",
        subject_type="person", object_type="person",
    )
    triple_individual = _make_triple(
        subject_name="alice", predicate="knows", object_name="bob",
        subject_type="individual", object_type="human",
    )
    result = deduplicate_triples([triple_person, triple_individual])
    assert len(result) == 1, (
        "Triples differing only in entity_type should be considered duplicates"
    )


def test_deduplicate_triples_different_provenance_same_names_are_duplicates() -> None:
    """Two triples with the same (subject.name, predicate, object.name) but different provenance
    are considered duplicates — provenance is not part of the deduplication key.
    """
    triple_a = _make_triple(
        subject_name="alice", predicate="knows", object_name="bob",
        source_file="doc1.txt", chunk_start=0, chunk_end=100,
    )
    triple_b = _make_triple(
        subject_name="alice", predicate="knows", object_name="bob",
        source_file="doc2.txt", chunk_start=500, chunk_end=600,
    )
    result = deduplicate_triples([triple_a, triple_b])
    assert len(result) == 1, (
        "Triples differing only in provenance should be considered duplicates"
    )


def test_deduplicate_triples_different_predicate_same_subject_object_are_not_duplicates() -> None:
    """Two triples with different predicates but same subject and object are NOT duplicates."""
    triple_knows = _make_triple(subject_name="alice", predicate="knows", object_name="bob")
    triple_manages = _make_triple(subject_name="alice", predicate="manages", object_name="bob")
    result = deduplicate_triples([triple_knows, triple_manages])
    assert len(result) == 2, (
        "Triples differing only in predicate must NOT be considered duplicates"
    )


def test_deduplicate_triples_different_object_same_subject_predicate_are_not_duplicates() -> None:
    """Two triples with the same subject and predicate but different objects are NOT duplicates."""
    triple_bob = _make_triple(subject_name="alice", predicate="knows", object_name="bob")
    triple_charlie = _make_triple(subject_name="alice", predicate="knows", object_name="charlie")
    result = deduplicate_triples([triple_bob, triple_charlie])
    assert len(result) == 2, (
        "Triples differing only in object.name must NOT be considered duplicates"
    )


def test_deduplicate_triples_different_subject_same_predicate_object_are_not_duplicates() -> None:
    """Two triples with the same predicate and object but different subjects are NOT duplicates."""
    triple_alice = _make_triple(subject_name="alice", predicate="knows", object_name="charlie")
    triple_bob = _make_triple(subject_name="bob", predicate="knows", object_name="charlie")
    result = deduplicate_triples([triple_alice, triple_bob])
    assert len(result) == 2, (
        "Triples differing only in subject.name must NOT be considered duplicates"
    )


# ---------------------------------------------------------------------------
# Group 6: deduplicate_triples() — ordering and stability
# ---------------------------------------------------------------------------


def test_deduplicate_triples_output_is_subsequence_of_input() -> None:
    """The output list is a subsequence of the input list (relative order is preserved)."""
    triples = [
        _make_triple("charlie", "knows", "alice"),
        _make_triple("alice", "works-at", "acme"),
        _make_triple("bob", "reports-to", "alice"),
        _make_triple("charlie", "knows", "alice"),  # duplicate of index 0
    ]
    result = deduplicate_triples(triples)
    # The three unique triples should appear in the same relative order as in the input
    assert len(result) == 3, "Expected three unique triples"
    assert result[0].subject.name == "charlie", "First output triple should be 'charlie knows alice'"
    assert result[1].subject.name == "alice", "Second output triple should be 'alice works-at acme'"
    assert result[2].subject.name == "bob", "Third output triple should be 'bob reports-to alice'"


def test_deduplicate_triples_first_occurrence_retained_not_last() -> None:
    """The FIRST occurrence of a key is retained, not the most recent."""
    triple_first = _make_triple(
        subject_name="alice", predicate="knows", object_name="bob",
        chunk_start=0, chunk_end=50,
    )
    triple_middle = _make_triple(
        subject_name="charlie", predicate="likes", object_name="dave",
        chunk_start=50, chunk_end=100,
    )
    triple_last = _make_triple(
        subject_name="alice", predicate="knows", object_name="bob",
        chunk_start=200, chunk_end=300,
    )
    result = deduplicate_triples([triple_first, triple_middle, triple_last])
    assert len(result) == 2, "Expected two unique triples"
    # The first occurrence of (alice, knows, bob) is triple_first with chunk_start=0
    alice_triples = [t for t in result if t.subject.name == "alice"]
    assert len(alice_triples) == 1, "Only one alice triple should appear in output"
    assert alice_triples[0].provenance.chunk_start == 0, (
        "The retained triple should be the first occurrence (chunk_start=0)"
    )


# ---------------------------------------------------------------------------
# Group 7: Normalization-then-deduplication integration
# ---------------------------------------------------------------------------


def test_normalize_then_deduplicate_catches_case_duplicates() -> None:
    """Two triples differing only in case are considered duplicates after normalize + dedup.

    'Alice knows Bob' and 'alice knows bob' become the same key after normalization.
    """
    raw_triples = [
        Triple(
            subject=Entity(name=EntityName("Alice"), entity_type=None),
            predicate=RelationshipLabel("knows"),
            object_entity=Entity(name=EntityName("Bob"), entity_type=None),
            provenance=_make_provenance(chunk_start=0, chunk_end=50),
        ),
        Triple(
            subject=Entity(name=EntityName("alice"), entity_type=None),
            predicate=RelationshipLabel("knows"),
            object_entity=Entity(name=EntityName("bob"), entity_type=None),
            provenance=_make_provenance(chunk_start=50, chunk_end=100),
        ),
    ]
    normalized = normalize_triples(raw_triples)
    deduplicated = deduplicate_triples(normalized)
    assert len(deduplicated) == 1, (
        "Case-variant duplicates should merge into one triple after normalize + dedup"
    )


def test_normalize_then_deduplicate_catches_whitespace_duplicates() -> None:
    """Two triples differing only in whitespace are considered duplicates after normalize + dedup.

    '  Alice  knows Bob' and 'alice knows bob' become the same key after normalization.
    """
    raw_triples = [
        Triple(
            subject=Entity(name=EntityName("  Alice  "), entity_type=None),
            predicate=RelationshipLabel("  knows  "),
            object_entity=Entity(name=EntityName("  Bob  "), entity_type=None),
            provenance=_make_provenance(chunk_start=0, chunk_end=50),
        ),
        Triple(
            subject=Entity(name=EntityName("alice"), entity_type=None),
            predicate=RelationshipLabel("knows"),
            object_entity=Entity(name=EntityName("bob"), entity_type=None),
            provenance=_make_provenance(chunk_start=50, chunk_end=100),
        ),
    ]
    normalized = normalize_triples(raw_triples)
    deduplicated = deduplicate_triples(normalized)
    assert len(deduplicated) == 1, (
        "Whitespace-variant duplicates should merge into one triple after normalize + dedup"
    )


def test_normalize_then_deduplicate_count_matches_expected_removed() -> None:
    """The number of duplicates removed equals len(normalized) - len(deduplicated).

    Verifies the duplicate-count calculation pattern described in the plan for F07.
    """
    raw_triples = [
        # Unique triple
        Triple(
            subject=Entity(name=EntityName("alice"), entity_type=None),
            predicate=RelationshipLabel("works-at"),
            object_entity=Entity(name=EntityName("acme"), entity_type=None),
            provenance=_make_provenance(chunk_start=0, chunk_end=50),
        ),
        # Duplicate of the first (different case)
        Triple(
            subject=Entity(name=EntityName("Alice"), entity_type=None),
            predicate=RelationshipLabel("Works-At"),
            object_entity=Entity(name=EntityName("ACME"), entity_type=None),
            provenance=_make_provenance(chunk_start=50, chunk_end=100),
        ),
        # Another unique triple
        Triple(
            subject=Entity(name=EntityName("bob"), entity_type=None),
            predicate=RelationshipLabel("reports-to"),
            object_entity=Entity(name=EntityName("alice"), entity_type=None),
            provenance=_make_provenance(chunk_start=100, chunk_end=150),
        ),
    ]
    normalized = normalize_triples(raw_triples)
    deduplicated = deduplicate_triples(normalized)
    duplicates_removed = len(normalized) - len(deduplicated)
    assert duplicates_removed == 1, (
        "Exactly one duplicate should have been removed from the three raw triples"
    )
    assert len(deduplicated) == 2, "Two unique triples should remain after deduplication"

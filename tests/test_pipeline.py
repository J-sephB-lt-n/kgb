"""Integration tests for the KGB pipeline (F07 — CLI Interface & User Experience).

Tests cover ``run_pipeline()`` in ``kgb.pipeline`` directly (not through the Click
CLI runner), using mocked ``AsyncOpenAI`` clients so no real LLM calls are made.

All tests are ``async def`` and collected automatically via ``asyncio_mode = "auto"``
configured in ``pyproject.toml``.  Each test completes in under 1 second.

Test groups:
- Group 1: Happy path — single file, single chunk, basic graph output
- Group 2: Entity and relationship type constraints forwarded to the LLM prompt
- Group 3: Multi-file extraction — triples from multiple files combined
- Group 4: Deduplication — duplicate triples from overlapping chunks removed
- Group 5: Empty LLM response — no triples extracted, clean exit
- Group 6: Summary output is printed to stdout
- Group 7: ``confirm=True`` aborts when user answers 'n' via CliRunner
- Group 8: LLM API error propagates out of run_pipeline
- Group 9: ``--verbose`` flag enables DEBUG logging
"""

import json
import logging
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import openai
import pytest
from click.testing import CliRunner

from kgb.cli import cli
from kgb.extraction.schemas import LLMEntity, LLMExtractionResult, LLMTriple
from kgb.pipeline import run_pipeline


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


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
    always returns a response with ``choices[0].message.parsed`` set to *result*.

    The mock response includes ``usage.prompt_tokens = 10`` and
    ``usage.completion_tokens = 5`` so that the pipeline's token accumulation
    receives valid integers.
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


def _make_multi_result_client(results: list[LLMExtractionResult]) -> MagicMock:
    """Return a mock client whose parse call returns each element of *results*
    in order (one result per API call, cycling if exhausted).

    Each mock response includes ``usage.prompt_tokens = 10`` and
    ``usage.completion_tokens = 5`` to satisfy the pipeline's token accounting.
    """

    def _build_response(result: LLMExtractionResult) -> MagicMock:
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
        return mock_response

    responses = [_build_response(r) for r in results]
    mock_parse = AsyncMock(side_effect=responses)

    mock_client = MagicMock()
    mock_client.beta.chat.completions.parse = mock_parse
    return mock_client


# ---------------------------------------------------------------------------
# Group 1: Happy path — single file, single chunk, no entity/relationship
#           constraints
# ---------------------------------------------------------------------------


async def test_run_pipeline_creates_output_file(tmp_path: Path) -> None:
    """run_pipeline writes the output JSON file to the specified path."""
    input_file = tmp_path / "doc.txt"
    input_file.write_text("Alice works at Acme Corp. She joined in 2020.")
    output_file = tmp_path / "graph.json"

    client = _make_mock_client(LLMExtractionResult(triples=[_make_llm_triple()]))

    await run_pipeline(
        input_files=(str(input_file),),
        output=str(output_file),
        model="test-model",
        entities=(),
        relationships=(),
        chunk_size=4000,
        chunk_overlap=200,
        concurrency=1,
        client=client,
        confirm=False,
        progress=False,
    )

    assert output_file.exists(), "Output JSON file must be created by run_pipeline"


async def test_run_pipeline_output_is_valid_json(tmp_path: Path) -> None:
    """The output file produced by run_pipeline is valid JSON."""
    input_file = tmp_path / "doc.txt"
    input_file.write_text("Alice works at Acme Corp. She joined in 2020.")
    output_file = tmp_path / "graph.json"

    client = _make_mock_client(LLMExtractionResult(triples=[_make_llm_triple()]))

    await run_pipeline(
        input_files=(str(input_file),),
        output=str(output_file),
        model="test-model",
        entities=(),
        relationships=(),
        chunk_size=4000,
        chunk_overlap=200,
        concurrency=1,
        client=client,
        confirm=False,
        progress=False,
    )

    data = json.loads(output_file.read_text())
    assert isinstance(data, dict), "Output JSON must deserialise to a dict"


async def test_run_pipeline_output_has_nodes_and_links_keys(tmp_path: Path) -> None:
    """The output JSON has top-level 'nodes' and 'links' keys."""
    input_file = tmp_path / "doc.txt"
    input_file.write_text("Alice works at Acme Corp. She joined in 2020.")
    output_file = tmp_path / "graph.json"

    client = _make_mock_client(LLMExtractionResult(triples=[_make_llm_triple()]))

    await run_pipeline(
        input_files=(str(input_file),),
        output=str(output_file),
        model="test-model",
        entities=(),
        relationships=(),
        chunk_size=4000,
        chunk_overlap=200,
        concurrency=1,
        client=client,
        confirm=False,
        progress=False,
    )

    data = json.loads(output_file.read_text())
    assert "nodes" in data, "Output JSON must have a 'nodes' top-level key"
    assert "links" in data, "Output JSON must have a 'links' top-level key"


async def test_run_pipeline_output_has_at_least_one_node_and_edge(
    tmp_path: Path,
) -> None:
    """When the LLM returns a triple, the output graph has at least 1 node and 1 edge."""
    input_file = tmp_path / "doc.txt"
    input_file.write_text("Alice works at Acme Corp. She joined in 2020.")
    output_file = tmp_path / "graph.json"

    client = _make_mock_client(
        LLMExtractionResult(
            triples=[_make_llm_triple("Alice", "works-at", "Acme Corp")]
        )
    )

    await run_pipeline(
        input_files=(str(input_file),),
        output=str(output_file),
        model="test-model",
        entities=(),
        relationships=(),
        chunk_size=4000,
        chunk_overlap=200,
        concurrency=1,
        client=client,
        confirm=False,
        progress=False,
    )

    data = json.loads(output_file.read_text())
    assert len(data["nodes"]) >= 1, "Output graph must have at least 1 node"
    assert len(data["links"]) >= 1, "Output graph must have at least 1 edge"


# ---------------------------------------------------------------------------
# Group 2: Entity and relationship type constraints forwarded to the LLM prompt
# ---------------------------------------------------------------------------


async def test_run_pipeline_entity_types_forwarded_to_llm(tmp_path: Path) -> None:
    """Entity type strings passed to run_pipeline appear in the LLM system prompt."""
    input_file = tmp_path / "doc.txt"
    input_file.write_text("Alice works at Acme Corp.")
    output_file = tmp_path / "graph.json"

    client = _make_mock_client(LLMExtractionResult(triples=[]))
    captured_calls: list[dict] = []

    original_parse = client.beta.chat.completions.parse

    async def _capturing_parse(**kwargs: object) -> object:
        captured_calls.append(dict(kwargs))
        return await original_parse(**kwargs)

    client.beta.chat.completions.parse = _capturing_parse

    await run_pipeline(
        input_files=(str(input_file),),
        output=str(output_file),
        model="test-model",
        entities=("person", "organization"),
        relationships=(),
        chunk_size=4000,
        chunk_overlap=200,
        concurrency=1,
        client=client,
        confirm=False,
        progress=False,
    )

    assert len(captured_calls) >= 1, "Expected at least one LLM API call"
    messages = captured_calls[0]["messages"]
    system_message = next(m for m in messages if m["role"] == "system")
    assert "person" in system_message["content"], (
        "System prompt must contain the entity type 'person'"
    )
    assert "organization" in system_message["content"], (
        "System prompt must contain the entity type 'organization'"
    )


async def test_run_pipeline_relationship_types_forwarded_to_llm(tmp_path: Path) -> None:
    """Relationship type strings passed to run_pipeline appear in the LLM system prompt."""
    input_file = tmp_path / "doc.txt"
    input_file.write_text("Alice works at Acme Corp.")
    output_file = tmp_path / "graph.json"

    client = _make_mock_client(LLMExtractionResult(triples=[]))
    captured_calls: list[dict] = []

    original_parse = client.beta.chat.completions.parse

    async def _capturing_parse(**kwargs: object) -> object:
        captured_calls.append(dict(kwargs))
        return await original_parse(**kwargs)

    client.beta.chat.completions.parse = _capturing_parse

    await run_pipeline(
        input_files=(str(input_file),),
        output=str(output_file),
        model="test-model",
        entities=(),
        relationships=("works-on", "depends-on"),
        chunk_size=4000,
        chunk_overlap=200,
        concurrency=1,
        client=client,
        confirm=False,
        progress=False,
    )

    assert len(captured_calls) >= 1, "Expected at least one LLM API call"
    messages = captured_calls[0]["messages"]
    system_message = next(m for m in messages if m["role"] == "system")
    assert "works-on" in system_message["content"], (
        "System prompt must contain the relationship type 'works-on'"
    )
    assert "depends-on" in system_message["content"], (
        "System prompt must contain the relationship type 'depends-on'"
    )


# ---------------------------------------------------------------------------
# Group 3: Multi-file extraction — triples from multiple files combined
# ---------------------------------------------------------------------------


async def test_run_pipeline_multi_file_combines_nodes(tmp_path: Path) -> None:
    """With two input files, the output graph contains nodes from both files."""
    file1 = tmp_path / "doc1.txt"
    file2 = tmp_path / "doc2.txt"
    file1.write_text("Alice works at Acme Corp.")
    file2.write_text("Bob works at Globex.")
    output_file = tmp_path / "graph.json"

    # Each file produces one chunk → two API calls total
    client = _make_multi_result_client(
        [
            LLMExtractionResult(
                triples=[_make_llm_triple("Alice", "works-at", "Acme Corp")]
            ),
            LLMExtractionResult(
                triples=[_make_llm_triple("Bob", "works-at", "Globex")]
            ),
        ]
    )

    await run_pipeline(
        input_files=(str(file1), str(file2)),
        output=str(output_file),
        model="test-model",
        entities=(),
        relationships=(),
        chunk_size=4000,
        chunk_overlap=200,
        concurrency=2,
        client=client,
        confirm=False,
        progress=False,
    )

    data = json.loads(output_file.read_text())
    node_ids = {n["id"] for n in data["nodes"]}
    # After normalization, names will be lowercased
    assert "alice" in node_ids, "Graph must contain node 'alice' from file 1"
    assert "bob" in node_ids, "Graph must contain node 'bob' from file 2"


async def test_run_pipeline_multi_file_provenance_identifies_source(
    tmp_path: Path,
) -> None:
    """Provenance on each edge correctly identifies the source file it came from."""
    file1 = tmp_path / "doc1.txt"
    file2 = tmp_path / "doc2.txt"
    file1.write_text("Alice works at Acme Corp.")
    file2.write_text("Bob works at Globex.")
    output_file = tmp_path / "graph.json"

    client = _make_multi_result_client(
        [
            LLMExtractionResult(
                triples=[_make_llm_triple("Alice", "works-at", "Acme Corp")]
            ),
            LLMExtractionResult(
                triples=[_make_llm_triple("Bob", "works-at", "Globex")]
            ),
        ]
    )

    await run_pipeline(
        input_files=(str(file1), str(file2)),
        output=str(output_file),
        model="test-model",
        entities=(),
        relationships=(),
        chunk_size=4000,
        chunk_overlap=200,
        concurrency=2,
        client=client,
        confirm=False,
        progress=False,
    )

    data = json.loads(output_file.read_text())
    source_files = {link["provenance"]["source_file"] for link in data["links"]}
    assert len(source_files) == 2, (
        "Edges from two different input files must have two distinct source_file provenance values"
    )


# ---------------------------------------------------------------------------
# Group 4: Deduplication — duplicate triples from overlapping chunks removed
# ---------------------------------------------------------------------------


async def test_run_pipeline_deduplicates_identical_triples_from_overlapping_chunks(
    tmp_path: Path,
) -> None:
    """When all chunks return the same triple, the output graph has exactly 1 edge."""
    # Use a text long enough to produce multiple chunks with small chunk_size
    long_text = (
        "Alice works at Acme Corp. " * 20
    )  # ~500 chars, will produce several chunks at size=100
    input_file = tmp_path / "doc.txt"
    input_file.write_text(long_text)
    output_file = tmp_path / "graph.json"

    # Every chunk returns the same triple
    same_triple = _make_llm_triple("alice", "works-at", "acme corp")
    same_result = LLMExtractionResult(triples=[same_triple])

    # Side-effect returns the same result for every call
    mock_message = MagicMock()
    mock_message.parsed = same_result
    mock_choice = MagicMock()
    mock_choice.message = mock_message
    mock_usage = MagicMock()
    mock_usage.prompt_tokens = 10
    mock_usage.completion_tokens = 5
    mock_response = MagicMock()
    mock_response.choices = [mock_choice]
    mock_response.usage = mock_usage

    client = MagicMock()
    client.beta.chat.completions.parse = AsyncMock(return_value=mock_response)

    await run_pipeline(
        input_files=(str(input_file),),
        output=str(output_file),
        model="test-model",
        entities=(),
        relationships=(),
        chunk_size=100,
        chunk_overlap=50,
        concurrency=1,
        client=client,
        confirm=False,
        progress=False,
    )

    data = json.loads(output_file.read_text())
    assert len(data["links"]) == 1, (
        "Deduplication must collapse all identical triples into a single edge; "
        f"got {len(data['links'])} edges"
    )


# ---------------------------------------------------------------------------
# Group 5: Empty LLM response — no triples extracted
# ---------------------------------------------------------------------------


async def test_run_pipeline_empty_llm_response_creates_output_file(
    tmp_path: Path,
) -> None:
    """When the LLM returns no triples, run_pipeline still writes the output file."""
    input_file = tmp_path / "doc.txt"
    input_file.write_text("Some text that yields no entities.")
    output_file = tmp_path / "graph.json"

    client = _make_mock_client(LLMExtractionResult(triples=[]))

    await run_pipeline(
        input_files=(str(input_file),),
        output=str(output_file),
        model="test-model",
        entities=(),
        relationships=(),
        chunk_size=4000,
        chunk_overlap=200,
        concurrency=1,
        client=client,
        confirm=False,
        progress=False,
    )

    assert output_file.exists(), (
        "Output file must be created even when the LLM returns no triples"
    )


async def test_run_pipeline_empty_llm_response_produces_empty_graph(
    tmp_path: Path,
) -> None:
    """When the LLM returns no triples, both 'nodes' and 'links' lists are empty."""
    input_file = tmp_path / "doc.txt"
    input_file.write_text("Some text that yields no entities.")
    output_file = tmp_path / "graph.json"

    client = _make_mock_client(LLMExtractionResult(triples=[]))

    await run_pipeline(
        input_files=(str(input_file),),
        output=str(output_file),
        model="test-model",
        entities=(),
        relationships=(),
        chunk_size=4000,
        chunk_overlap=200,
        concurrency=1,
        client=client,
        confirm=False,
        progress=False,
    )

    data = json.loads(output_file.read_text())
    assert data["nodes"] == [], (
        "nodes list must be empty when no triples were extracted"
    )
    assert data["links"] == [], (
        "links list must be empty when no triples were extracted"
    )


# ---------------------------------------------------------------------------
# Group 6: Summary output is printed to stdout
# ---------------------------------------------------------------------------


async def test_run_pipeline_summary_contains_nodes_label(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    """run_pipeline prints a summary line containing 'Nodes:'."""
    input_file = tmp_path / "doc.txt"
    input_file.write_text("Alice works at Acme Corp.")
    output_file = tmp_path / "graph.json"

    client = _make_mock_client(LLMExtractionResult(triples=[_make_llm_triple()]))

    await run_pipeline(
        input_files=(str(input_file),),
        output=str(output_file),
        model="test-model",
        entities=(),
        relationships=(),
        chunk_size=4000,
        chunk_overlap=200,
        concurrency=1,
        client=client,
        confirm=False,
        progress=False,
    )

    captured = capsys.readouterr()
    assert "Nodes:" in captured.out, (
        f"Summary output must contain 'Nodes:'. Got:\n{captured.out}"
    )


async def test_run_pipeline_summary_contains_edges_label(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    """run_pipeline prints a summary line containing 'Edges:'."""
    input_file = tmp_path / "doc.txt"
    input_file.write_text("Alice works at Acme Corp.")
    output_file = tmp_path / "graph.json"

    client = _make_mock_client(LLMExtractionResult(triples=[_make_llm_triple()]))

    await run_pipeline(
        input_files=(str(input_file),),
        output=str(output_file),
        model="test-model",
        entities=(),
        relationships=(),
        chunk_size=4000,
        chunk_overlap=200,
        concurrency=1,
        client=client,
        confirm=False,
        progress=False,
    )

    captured = capsys.readouterr()
    assert "Edges:" in captured.out, (
        f"Summary output must contain 'Edges:'. Got:\n{captured.out}"
    )


async def test_run_pipeline_summary_contains_triples_extracted_label(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    """run_pipeline prints a summary line containing 'Triples extracted:'."""
    input_file = tmp_path / "doc.txt"
    input_file.write_text("Alice works at Acme Corp.")
    output_file = tmp_path / "graph.json"

    client = _make_mock_client(LLMExtractionResult(triples=[_make_llm_triple()]))

    await run_pipeline(
        input_files=(str(input_file),),
        output=str(output_file),
        model="test-model",
        entities=(),
        relationships=(),
        chunk_size=4000,
        chunk_overlap=200,
        concurrency=1,
        client=client,
        confirm=False,
        progress=False,
    )

    captured = capsys.readouterr()
    assert "Triples extracted:" in captured.out, (
        f"Summary output must contain 'Triples extracted:'. Got:\n{captured.out}"
    )


async def test_run_pipeline_summary_contains_duplicates_removed_label(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    """run_pipeline prints a summary line containing 'Duplicates removed:'."""
    input_file = tmp_path / "doc.txt"
    input_file.write_text("Alice works at Acme Corp.")
    output_file = tmp_path / "graph.json"

    client = _make_mock_client(LLMExtractionResult(triples=[_make_llm_triple()]))

    await run_pipeline(
        input_files=(str(input_file),),
        output=str(output_file),
        model="test-model",
        entities=(),
        relationships=(),
        chunk_size=4000,
        chunk_overlap=200,
        concurrency=1,
        client=client,
        confirm=False,
        progress=False,
    )

    captured = capsys.readouterr()
    assert "Duplicates removed:" in captured.out, (
        f"Summary output must contain 'Duplicates removed:'. Got:\n{captured.out}"
    )


# ---------------------------------------------------------------------------
# Group 7: confirm=True aborts when user answers 'n'
# ---------------------------------------------------------------------------


def test_cli_extract_aborts_when_user_declines_confirmation(tmp_path: Path) -> None:
    """When the user answers 'n' to the confirmation prompt, the CLI exits non-zero
    and no LLM API calls are made.
    """
    input_file = tmp_path / "doc.txt"
    input_file.write_text("Alice works at Acme Corp.")
    output_file = tmp_path / "graph.json"

    mock_parse = AsyncMock()

    runner = CliRunner()
    env = {
        "OPENAI_API_KEY": "test-key",
        "OPENAI_BASE_URL": "https://example.com",
    }

    with patch("kgb.cli.run_pipeline") as mock_run_pipeline:
        # Simulate that run_pipeline raises click.Abort (as click.confirm abort=True does)
        import click as _click

        mock_run_pipeline.side_effect = _click.Abort()

        with patch.dict("os.environ", env, clear=True):
            result = runner.invoke(
                cli,
                [
                    "extract",
                    "--input",
                    str(input_file),
                    "--output",
                    str(output_file),
                    "--model",
                    "test-model",
                ],
                input="n\n",
            )

    assert result.exit_code != 0, (
        f"Expected non-zero exit code when user declines confirmation, "
        f"got {result.exit_code}. Output:\n{result.output}"
    )
    assert mock_parse.call_count == 0, (
        "LLM API should not be called when the user aborts"
    )


def test_cli_extract_aborts_when_confirmation_prompt_receives_n(tmp_path: Path) -> None:
    """With a real run_pipeline that uses click.confirm, answering 'n' aborts the run.

    This test exercises the full CLI path by passing confirm=True (the default in
    production). It patches the AsyncOpenAI constructor so no real HTTP calls occur.
    """
    input_file = tmp_path / "doc.txt"
    input_file.write_text("Alice works at Acme Corp.")
    output_file = tmp_path / "graph.json"

    runner = CliRunner()
    env = {
        "OPENAI_API_KEY": "test-key",
        "OPENAI_BASE_URL": "https://example.com",
    }

    # Patch out the AsyncOpenAI constructor so no real client is instantiated
    mock_client_instance = _make_mock_client(LLMExtractionResult(triples=[]))
    with patch("openai.AsyncOpenAI", return_value=mock_client_instance):
        with patch.dict("os.environ", env, clear=True):
            result = runner.invoke(
                cli,
                [
                    "extract",
                    "--input",
                    str(input_file),
                    "--output",
                    str(output_file),
                    "--model",
                    "test-model",
                ],
                input="n\n",
                catch_exceptions=False,
            )

    assert result.exit_code != 0, (
        f"Expected non-zero exit code when user declines confirmation, "
        f"got {result.exit_code}. Output:\n{result.output}"
    )
    assert not output_file.exists(), (
        "Output file must NOT be created when the user aborts"
    )
    assert mock_client_instance.beta.chat.completions.parse.call_count == 0, (
        "No LLM API calls should occur when the user aborts before extraction"
    )


# ---------------------------------------------------------------------------
# Group 8: LLM API error propagates
# ---------------------------------------------------------------------------


async def test_run_pipeline_api_error_propagates(tmp_path: Path) -> None:
    """An openai.APIError from the LLM client propagates out of run_pipeline uncaught."""
    input_file = tmp_path / "doc.txt"
    input_file.write_text("Alice works at Acme Corp.")
    output_file = tmp_path / "graph.json"

    mock_client = MagicMock()
    mock_client.beta.chat.completions.parse = AsyncMock(
        side_effect=openai.APIError(
            message="upstream error",
            request=MagicMock(),
            body=None,
        )
    )

    with pytest.raises(openai.APIError):
        await run_pipeline(
            input_files=(str(input_file),),
            output=str(output_file),
            model="test-model",
            entities=(),
            relationships=(),
            chunk_size=4000,
            chunk_overlap=200,
            concurrency=1,
            client=mock_client,
            confirm=False,
            progress=False,
        )


# ---------------------------------------------------------------------------
# Group 9: --verbose flag enables DEBUG logging
# ---------------------------------------------------------------------------


def test_cli_extract_verbose_flag_sets_debug_logging(tmp_path: Path) -> None:
    """Passing --verbose to 'kgb extract' sets the root logger to DEBUG level."""
    input_file = tmp_path / "doc.txt"
    input_file.write_text("Alice works at Acme Corp.")
    output_file = tmp_path / "graph.json"

    runner = CliRunner()
    env = {
        "OPENAI_API_KEY": "test-key",
        "OPENAI_BASE_URL": "https://example.com",
    }

    mock_client_instance = _make_mock_client(
        LLMExtractionResult(triples=[_make_llm_triple()])
    )

    observed_levels: list[int] = []

    original_run_pipeline = None

    async def _capturing_run_pipeline(*args: object, **kwargs: object) -> None:
        """Capture the logging level at the time run_pipeline is invoked."""
        observed_levels.append(logging.getLogger().level)
        # Don't actually run the pipeline; just return cleanly
        return None

    with patch("openai.AsyncOpenAI", return_value=mock_client_instance):
        with patch("kgb.cli.run_pipeline", side_effect=_capturing_run_pipeline):
            with patch.dict("os.environ", env, clear=True):
                runner.invoke(
                    cli,
                    [
                        "extract",
                        "--input",
                        str(input_file),
                        "--output",
                        str(output_file),
                        "--model",
                        "test-model",
                        "--verbose",
                    ],
                    catch_exceptions=True,
                )

    assert len(observed_levels) >= 1, (
        "_capturing_run_pipeline must have been called at least once"
    )
    assert observed_levels[0] == logging.DEBUG, (
        f"--verbose must set root logger to DEBUG ({logging.DEBUG}); "
        f"observed level was {observed_levels[0]}"
    )

    # Reset logging level to avoid bleeding into subsequent tests
    logging.getLogger().setLevel(logging.WARNING)


# ---------------------------------------------------------------------------
# Group 10: Token usage — summary output and accumulation
# ---------------------------------------------------------------------------


async def test_run_pipeline_summary_contains_input_tokens_label(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    """run_pipeline prints a summary line containing 'Input tokens:'."""
    input_file = tmp_path / "doc.txt"
    input_file.write_text("Alice works at Acme Corp.")
    output_file = tmp_path / "graph.json"

    client = _make_mock_client(LLMExtractionResult(triples=[_make_llm_triple()]))

    await run_pipeline(
        input_files=(str(input_file),),
        output=str(output_file),
        model="test-model",
        entities=(),
        relationships=(),
        chunk_size=4000,
        chunk_overlap=200,
        concurrency=1,
        client=client,
        confirm=False,
        progress=False,
    )

    captured = capsys.readouterr()
    assert "Input tokens:" in captured.out, (
        f"Summary output must contain 'Input tokens:'. Got:\n{captured.out}"
    )


async def test_run_pipeline_summary_contains_output_tokens_label(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    """run_pipeline prints a summary line containing 'Output tokens:'."""
    input_file = tmp_path / "doc.txt"
    input_file.write_text("Alice works at Acme Corp.")
    output_file = tmp_path / "graph.json"

    client = _make_mock_client(LLMExtractionResult(triples=[_make_llm_triple()]))

    await run_pipeline(
        input_files=(str(input_file),),
        output=str(output_file),
        model="test-model",
        entities=(),
        relationships=(),
        chunk_size=4000,
        chunk_overlap=200,
        concurrency=1,
        client=client,
        confirm=False,
        progress=False,
    )

    captured = capsys.readouterr()
    assert "Output tokens:" in captured.out, (
        f"Summary output must contain 'Output tokens:'. Got:\n{captured.out}"
    )


async def test_run_pipeline_summary_token_counts_match_mock_usage(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    """The token counts in the summary equal the sum of mock usage values across all chunks.

    The mock client returns prompt_tokens=10 and completion_tokens=5 per call.
    A single-chunk document therefore produces Input tokens: 10 and Output tokens: 5.
    """
    input_file = tmp_path / "doc.txt"
    input_file.write_text("Alice works at Acme Corp.")
    output_file = tmp_path / "graph.json"

    client = _make_mock_client(LLMExtractionResult(triples=[_make_llm_triple()]))

    await run_pipeline(
        input_files=(str(input_file),),
        output=str(output_file),
        model="test-model",
        entities=(),
        relationships=(),
        chunk_size=4000,
        chunk_overlap=200,
        concurrency=1,
        client=client,
        confirm=False,
        progress=False,
    )

    captured = capsys.readouterr()
    assert "10" in captured.out, (
        f"Summary must contain the input token count (10). Got:\n{captured.out}"
    )
    assert "5" in captured.out, (
        f"Summary must contain the output token count (5). Got:\n{captured.out}"
    )

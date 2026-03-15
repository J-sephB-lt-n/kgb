"""Unit tests for the kgb visualise CLI subcommand.

Uses Click's CliRunner to invoke commands in-process without spawning subprocesses.
All tests must complete in under 1 second.
"""

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from click.testing import CliRunner

from kgb.cli import cli


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _write_valid_graph(path: Path) -> None:
    """Write a minimal valid kgb-extract graph JSON to *path*."""
    graph = {
        "directed": True,
        "multigraph": True,
        "graph": {},
        "nodes": [{"id": "alice", "type": "person"}, {"id": "bob", "type": None}],
        "links": [
            {
                "source": "alice",
                "target": "bob",
                "relationship": "knows",
                "provenance": {
                    "source_file": "doc.txt",
                    "chunk_start": 0,
                    "chunk_end": 100,
                },
            }
        ],
    }
    path.write_text(json.dumps(graph), encoding="utf-8")


# ---------------------------------------------------------------------------
# Group 1: kgb --help mentions visualise
# ---------------------------------------------------------------------------


def test_help_output_mentions_visualise() -> None:
    """kgb --help output lists the 'visualise' subcommand."""
    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    assert "visualise" in result.output, (
        f"Expected 'visualise' in --help output.\nOutput:\n{result.output}"
    )


# ---------------------------------------------------------------------------
# Group 2: kgb visualise --help
# ---------------------------------------------------------------------------


def test_visualise_help_exits_zero() -> None:
    """kgb visualise --help exits with code 0."""
    runner = CliRunner()
    result = runner.invoke(cli, ["visualise", "--help"])
    assert result.exit_code == 0, (
        f"Expected exit code 0, got {result.exit_code}.\nOutput:\n{result.output}"
    )


@pytest.mark.parametrize("expected_option", ["--input", "--output"])
def test_visualise_help_contains_option(expected_option: str) -> None:
    """kgb visualise --help lists --input and --output."""
    runner = CliRunner()
    result = runner.invoke(cli, ["visualise", "--help"])
    assert expected_option in result.output, (
        f"Expected '{expected_option}' in `kgb visualise --help`.\nOutput:\n{result.output}"
    )


# ---------------------------------------------------------------------------
# Group 3: Argument validation
# ---------------------------------------------------------------------------


def test_visualise_missing_input_exits_nonzero() -> None:
    """Omitting --input causes a non-zero exit."""
    runner = CliRunner()
    result = runner.invoke(cli, ["visualise", "--output", "out.html"])
    assert result.exit_code != 0, (
        f"Expected non-zero exit when --input is missing.\nOutput:\n{result.output}"
    )


def test_visualise_missing_output_exits_nonzero() -> None:
    """Omitting --output causes a non-zero exit."""
    runner = CliRunner()
    result = runner.invoke(cli, ["visualise", "--input", "graph.json"])
    assert result.exit_code != 0, (
        f"Expected non-zero exit when --output is missing.\nOutput:\n{result.output}"
    )


def test_visualise_input_file_not_found_exits_nonzero(tmp_path: Path) -> None:
    """Passing a non-existent --input path causes a non-zero exit with a clear message."""
    runner = CliRunner()
    result = runner.invoke(
        cli,
        [
            "visualise",
            "--input",
            str(tmp_path / "nonexistent.json"),
            "--output",
            str(tmp_path / "out.html"),
        ],
    )
    assert result.exit_code != 0, (
        f"Expected non-zero exit for missing input file.\nOutput:\n{result.output}"
    )


def test_visualise_invalid_json_input_exits_nonzero(tmp_path: Path) -> None:
    """Passing a file with invalid JSON as --input causes a non-zero exit."""
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("not json at all", encoding="utf-8")
    output = tmp_path / "out.html"
    runner = CliRunner()
    result = runner.invoke(
        cli,
        ["visualise", "--input", str(bad_json), "--output", str(output)],
    )
    assert result.exit_code != 0, (
        f"Expected non-zero exit for invalid JSON input.\nOutput:\n{result.output}"
    )


def test_visualise_invalid_schema_json_exits_nonzero_with_message(
    tmp_path: Path,
) -> None:
    """Passing JSON that doesn't match the kgb extract schema exits non-zero with actionable message."""
    bad_schema = tmp_path / "bad_schema.json"
    bad_schema.write_text(json.dumps({"foo": "bar"}), encoding="utf-8")
    output = tmp_path / "out.html"
    runner = CliRunner()
    result = runner.invoke(
        cli,
        ["visualise", "--input", str(bad_schema), "--output", str(output)],
    )
    assert result.exit_code != 0, (
        f"Expected non-zero exit for schema-invalid JSON.\nOutput:\n{result.output}"
    )
    # The error message should be actionable (mention what's wrong)
    assert len(result.output) > 0, "Error output must not be empty"


# ---------------------------------------------------------------------------
# Group 4: Successful execution
# ---------------------------------------------------------------------------


def test_visualise_valid_input_exits_zero(tmp_path: Path) -> None:
    """Valid input and output paths produce exit code 0."""
    input_path = tmp_path / "graph.json"
    output_path = tmp_path / "graph.html"
    _write_valid_graph(input_path)
    runner = CliRunner()
    result = runner.invoke(
        cli,
        ["visualise", "--input", str(input_path), "--output", str(output_path)],
    )
    assert result.exit_code == 0, (
        f"Expected exit code 0 for valid input.\nOutput:\n{result.output}"
    )


def test_visualise_creates_output_file(tmp_path: Path) -> None:
    """A successful run creates the HTML file at the specified --output path."""
    input_path = tmp_path / "graph.json"
    output_path = tmp_path / "graph.html"
    _write_valid_graph(input_path)
    runner = CliRunner()
    runner.invoke(
        cli,
        ["visualise", "--input", str(input_path), "--output", str(output_path)],
    )
    assert output_path.exists(), "Output HTML file must be created at the --output path"


def test_visualise_output_file_contains_html(tmp_path: Path) -> None:
    """The output file produced by a successful run is an HTML document."""
    input_path = tmp_path / "graph.json"
    output_path = tmp_path / "graph.html"
    _write_valid_graph(input_path)
    runner = CliRunner()
    runner.invoke(
        cli,
        ["visualise", "--input", str(input_path), "--output", str(output_path)],
    )
    content = output_path.read_text(encoding="utf-8")
    assert "<html" in content.lower(), "Output file must contain HTML content"


def test_visualise_output_file_contains_node_id(tmp_path: Path) -> None:
    """The output HTML embeds the node IDs from the input graph."""
    input_path = tmp_path / "graph.json"
    output_path = tmp_path / "graph.html"
    _write_valid_graph(input_path)
    runner = CliRunner()
    runner.invoke(
        cli,
        ["visualise", "--input", str(input_path), "--output", str(output_path)],
    )
    content = output_path.read_text(encoding="utf-8")
    assert "alice" in content, "Output HTML must embed node id 'alice'"


def test_visualise_prints_success_message(tmp_path: Path) -> None:
    """A successful run prints a message indicating the output path."""
    input_path = tmp_path / "graph.json"
    output_path = tmp_path / "graph.html"
    _write_valid_graph(input_path)
    runner = CliRunner()
    result = runner.invoke(
        cli,
        ["visualise", "--input", str(input_path), "--output", str(output_path)],
    )
    assert str(output_path) in result.output or "graph.html" in result.output, (
        f"Output should mention the output path.\nGot:\n{result.output}"
    )

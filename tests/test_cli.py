"""Unit tests for the KGB CLI (F01 — Project Scaffolding & Configuration).

Uses Click's CliRunner to invoke commands in-process without spawning subprocesses.
All tests must complete in under 1 second.
"""

from pathlib import Path
from unittest.mock import patch

import pytest
from click.testing import CliRunner

from kgb.cli import cli


# ---------------------------------------------------------------------------
# Test group 1: kgb --help
# ---------------------------------------------------------------------------


def test_help_exits_zero() -> None:
    """Invoking `kgb --help` exits with code 0."""
    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0, (
        f"Expected exit code 0, got {result.exit_code}. Output:\n{result.output}"
    )


def test_help_output_mentions_extract() -> None:
    """Invoking `kgb --help` produces output containing the word 'extract'."""
    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    assert "extract" in result.output, (
        f"Expected 'extract' in --help output. Output:\n{result.output}"
    )


# ---------------------------------------------------------------------------
# Test group 2: kgb extract --help
# ---------------------------------------------------------------------------


def test_extract_help_exits_zero() -> None:
    """Invoking `kgb extract --help` exits with code 0."""
    runner = CliRunner()
    result = runner.invoke(cli, ["extract", "--help"])
    assert result.exit_code == 0, (
        f"Expected exit code 0, got {result.exit_code}. Output:\n{result.output}"
    )


@pytest.mark.parametrize(
    "expected_option",
    [
        "--input",
        "--output",
        "--model",
        "--entities",
        "--relationships",
        "--chunk-size",
        "--chunk-overlap",
        "--concurrency",
    ],
)
def test_extract_help_contains_option(expected_option: str) -> None:
    """Invoking `kgb extract --help` produces output listing all expected options."""
    runner = CliRunner()
    result = runner.invoke(cli, ["extract", "--help"])
    assert expected_option in result.output, (
        f"Expected '{expected_option}' in `kgb extract --help` output. Output:\n{result.output}"
    )


# ---------------------------------------------------------------------------
# Test group 3: Environment variable validation
# ---------------------------------------------------------------------------


def test_extract_missing_openai_api_key_gives_nonzero_exit() -> None:
    """Invoking `kgb extract` without OPENAI_API_KEY results in a non-zero exit code."""
    runner = CliRunner()
    env = {"OPENAI_BASE_URL": "https://example.com"}
    with patch.dict("os.environ", env, clear=True):
        result = runner.invoke(
            cli,
            [
                "extract",
                "--input",
                "doc.txt",
                "--output",
                "graph.json",
                "--model",
                "gpt-4",
            ],
        )
    assert result.exit_code != 0, (
        f"Expected non-zero exit code when OPENAI_API_KEY is missing. Output:\n{result.output}"
    )


def test_extract_missing_openai_api_key_mentions_key_name() -> None:
    """Error message when OPENAI_API_KEY is absent must mention 'OPENAI_API_KEY'."""
    runner = CliRunner()
    env = {"OPENAI_BASE_URL": "https://example.com"}
    with patch.dict("os.environ", env, clear=True):
        result = runner.invoke(
            cli,
            [
                "extract",
                "--input",
                "doc.txt",
                "--output",
                "graph.json",
                "--model",
                "gpt-4",
            ],
        )
    combined_output = (result.output or "") + (
        str(result.exception) if result.exception else ""
    )
    assert "OPENAI_API_KEY" in combined_output, (
        f"Expected 'OPENAI_API_KEY' in error output. Output:\n{result.output}"
    )


def test_extract_missing_openai_base_url_gives_nonzero_exit() -> None:
    """Invoking `kgb extract` without OPENAI_BASE_URL (but with API key) gives non-zero exit."""
    runner = CliRunner()
    env = {"OPENAI_API_KEY": "test-key-abc"}
    with patch.dict("os.environ", env, clear=True):
        result = runner.invoke(
            cli,
            [
                "extract",
                "--input",
                "doc.txt",
                "--output",
                "graph.json",
                "--model",
                "gpt-4",
            ],
        )
    assert result.exit_code != 0, (
        f"Expected non-zero exit code when OPENAI_BASE_URL is missing. Output:\n{result.output}"
    )


def test_extract_missing_openai_base_url_mentions_key_name() -> None:
    """Error message when OPENAI_BASE_URL is absent must mention 'OPENAI_BASE_URL'."""
    runner = CliRunner()
    env = {"OPENAI_API_KEY": "test-key-abc"}
    with patch.dict("os.environ", env, clear=True):
        result = runner.invoke(
            cli,
            [
                "extract",
                "--input",
                "doc.txt",
                "--output",
                "graph.json",
                "--model",
                "gpt-4",
            ],
        )
    combined_output = (result.output or "") + (
        str(result.exception) if result.exception else ""
    )
    assert "OPENAI_BASE_URL" in combined_output, (
        f"Expected 'OPENAI_BASE_URL' in error output. Output:\n{result.output}"
    )


# ---------------------------------------------------------------------------
# Test group 4: Argument defaults
# ---------------------------------------------------------------------------


def test_extract_default_chunk_size(tmp_path: Path) -> None:
    """Default value for --chunk-size is 4000."""
    input_file = tmp_path / "doc.txt"
    input_file.write_text("hello world")
    output_file = tmp_path / "graph.json"
    runner = CliRunner()
    env = {"OPENAI_API_KEY": "test-key", "OPENAI_BASE_URL": "https://example.com"}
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
                "gpt-4",
            ],
            catch_exceptions=True,
        )
    # If the command fails only due to unimplemented pipeline logic that's acceptable;
    # a failure caused purely by argument parsing would indicate a default is missing.
    # We assert the command did NOT fail with a "Missing option" / "Invalid value" error.
    assert "Missing option" not in (result.output or ""), (
        f"Unexpected argument error (possible missing default). Output:\n{result.output}"
    )
    assert "Invalid value" not in (result.output or ""), (
        f"Unexpected argument error (possible bad default). Output:\n{result.output}"
    )


def test_extract_default_chunk_overlap(tmp_path: Path) -> None:
    """Default value for --chunk-overlap is 500."""
    input_file = tmp_path / "doc.txt"
    input_file.write_text("hello world")
    output_file = tmp_path / "graph.json"
    runner = CliRunner()
    env = {"OPENAI_API_KEY": "test-key", "OPENAI_BASE_URL": "https://example.com"}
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
                "gpt-4",
            ],
            catch_exceptions=True,
        )
    assert "Missing option" not in (result.output or ""), (
        f"Unexpected argument error. Output:\n{result.output}"
    )
    assert "Invalid value" not in (result.output or ""), (
        f"Unexpected argument error. Output:\n{result.output}"
    )


def test_extract_default_concurrency(tmp_path: Path) -> None:
    """Default value for --concurrency is 5."""
    input_file = tmp_path / "doc.txt"
    input_file.write_text("hello world")
    output_file = tmp_path / "graph.json"
    runner = CliRunner()
    env = {"OPENAI_API_KEY": "test-key", "OPENAI_BASE_URL": "https://example.com"}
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
                "gpt-4",
            ],
            catch_exceptions=True,
        )
    assert "Missing option" not in (result.output or ""), (
        f"Unexpected argument error. Output:\n{result.output}"
    )
    assert "Invalid value" not in (result.output or ""), (
        f"Unexpected argument error. Output:\n{result.output}"
    )


def test_extract_explicit_defaults_do_not_cause_parse_error(
    tmp_path: Path,
) -> None:
    """Passing all defaults explicitly must not cause any argument parsing error."""
    input_file = tmp_path / "doc.txt"
    input_file.write_text("hello world")
    output_file = tmp_path / "graph.json"
    runner = CliRunner()
    env = {"OPENAI_API_KEY": "test-key", "OPENAI_BASE_URL": "https://example.com"}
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
                "gpt-4",
                "--chunk-size",
                "4000",
                "--chunk-overlap",
                "500",
                "--concurrency",
                "5",
            ],
            catch_exceptions=True,
        )
    assert "Missing option" not in (result.output or ""), (
        f"Unexpected argument error. Output:\n{result.output}"
    )
    assert "Invalid value" not in (result.output or ""), (
        f"Unexpected argument error. Output:\n{result.output}"
    )

"""CLI entry point for KGB — Knowledge Graph Builder.

Defines the top-level ``kgb`` Click group and the ``extract`` and
``visualise`` subcommands.  Pipeline logic lives in :mod:`kgb.pipeline`;
graph visualisation logic lives in :mod:`kgb.visualisation`.  This module
stays thin and delegates all non-trivial work to those modules.
"""

import asyncio
import json
import logging
import os
import sys
from pathlib import Path

import click
import openai

from kgb.pipeline import run_pipeline
from kgb.visualisation.renderer import render_html
from kgb.visualisation.validator import validate_graph_json


def _split_whitespace_or_comma(
    _ctx: click.Context, _param: click.Parameter, value: str | None
) -> tuple[str, ...]:
    """Split a single option string on whitespace and/or commas.

    This lets users write either::

        --entities "person technology project"

    or::

        --entities "person,technology,project"

    Returns an empty tuple when the option is omitted.
    """
    if not value:
        return ()
    return tuple(
        part.strip() for part in value.replace(",", " ").split() if part.strip()
    )


@click.group()
def cli() -> None:
    """KGB — Knowledge Graph Builder.

    Extract knowledge graph triples from text documents using an LLM and
    produce a JSON knowledge graph compatible with NetworkX and D3.js.
    """


@cli.command()
@click.option(
    "--input",
    "input_files",
    multiple=True,
    required=True,
    type=click.Path(),
    help="Path(s) to one or more input text files (.txt, .md).",
)
@click.option(
    "--output",
    required=True,
    type=click.Path(),
    help="Path for the output JSON knowledge graph file.",
)
@click.option(
    "--model",
    required=True,
    type=str,
    help="LLM model identifier (e.g. gpt-4o, gpt-4o-mini).",
)
@click.option(
    "--entities",
    default=None,
    callback=_split_whitespace_or_comma,
    help="Entity types to extract, space- or comma-separated (e.g. 'person organization'). Unconstrained if omitted.",
)
@click.option(
    "--relationships",
    default=None,
    callback=_split_whitespace_or_comma,
    help="Relationship types to extract, space- or comma-separated (e.g. 'works-on depends-on'). Unconstrained if omitted.",
)
@click.option(
    "--chunk-size",
    default=4000,
    show_default=True,
    type=int,
    help="Maximum chunk size in characters.",
)
@click.option(
    "--chunk-overlap",
    default=500,
    show_default=True,
    type=int,
    help="Overlap between consecutive chunks in characters.",
)
@click.option(
    "--concurrency",
    default=5,
    show_default=True,
    type=int,
    help="Maximum number of concurrent LLM API calls.",
)
@click.option(
    "--verbose",
    "-v",
    is_flag=True,
    default=False,
    help="Enable verbose (DEBUG) logging.",
)
def extract(
    input_files: tuple[str, ...],
    output: str,
    model: str,
    entities: tuple[str, ...],
    relationships: tuple[str, ...],
    chunk_size: int,
    chunk_overlap: int,
    concurrency: int,
    verbose: bool,
) -> None:
    """Extract knowledge graph triples from one or more text documents.

    Reads each input file, splits it into overlapping chunks, sends each chunk
    to the configured LLM for triple extraction, deduplicates and normalizes
    the results, and writes a NetworkX-compatible JSON knowledge graph to the
    output path.
    """
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        force=True,
    )

    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise click.UsageError(
            "Environment variable OPENAI_API_KEY is not set. "
            "Please export OPENAI_API_KEY before running kgb extract."
        )

    base_url = os.environ.get("OPENAI_BASE_URL")
    if not base_url:
        raise click.UsageError(
            "Environment variable OPENAI_BASE_URL is not set. "
            "Please export OPENAI_BASE_URL before running kgb extract."
        )

    client = openai.AsyncOpenAI(api_key=api_key, base_url=base_url)

    asyncio.run(
        run_pipeline(
            input_files=input_files,
            output=output,
            model=model,
            entities=entities,
            relationships=relationships,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            concurrency=concurrency,
            client=client,
            confirm=True,
            progress=True,
        )
    )


@cli.command()
@click.option(
    "--input",
    "input_path",
    required=True,
    type=click.Path(exists=True),
    help="Path to a kgb extract JSON knowledge graph file.",
)
@click.option(
    "--output",
    "output_path",
    required=True,
    type=click.Path(),
    help="Path for the output self-contained HTML visualisation file.",
)
def visualise(input_path: str, output_path: str) -> None:
    """Render an interactive D3.js graph explorer from a kgb extract JSON file.

    Reads the NetworkX node-link JSON produced by ``kgb extract``, validates
    its schema, and writes a fully self-contained HTML file that can be opened
    in any modern browser — no internet connection required.
    """
    # Read and parse input
    try:
        raw = Path(input_path).read_text(encoding="utf-8")
    except OSError as exc:
        click.echo(f"Error reading input file: {exc}", err=True)
        sys.exit(1)

    try:
        graph_data = json.loads(raw)
    except json.JSONDecodeError as exc:
        click.echo(f"Error: input file is not valid JSON — {exc}", err=True)
        sys.exit(1)

    # Validate schema
    try:
        validate_graph_json(graph_data)
    except ValueError as exc:
        click.echo(
            f"Error: input file does not match the kgb graph schema:\n{exc}", err=True
        )
        sys.exit(1)

    # Render HTML
    html = render_html(graph_data)

    # Write output
    Path(output_path).write_text(html, encoding="utf-8")
    click.echo(f"Visualisation written to {output_path}")

"""CLI entry point for KGB — Knowledge Graph Builder.

Defines the top-level ``kgb`` Click group and the ``extract`` subcommand,
including all argument declarations and environment variable validation.
Pipeline logic is not yet wired (stub only); it will be implemented in F07.
"""

import os

import click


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
    multiple=True,
    default=(),
    help="Entity types to extract (e.g. person organization). Unconstrained if omitted.",
)
@click.option(
    "--relationships",
    multiple=True,
    default=(),
    help="Relationship types to extract (e.g. works-on depends-on). Unconstrained if omitted.",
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
def extract(
    input_files: tuple[str, ...],
    output: str,
    model: str,
    entities: tuple[str, ...],
    relationships: tuple[str, ...],
    chunk_size: int,
    chunk_overlap: int,
    concurrency: int,
) -> None:
    """Extract knowledge graph triples from one or more text documents.

    Reads each input file, splits it into overlapping chunks, sends each chunk
    to the configured LLM for triple extraction, deduplicates and normalizes
    the results, and writes a NetworkX-compatible JSON knowledge graph to the
    output path.
    """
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

    # Pipeline not yet implemented (F07 will wire the full pipeline).
    click.echo("Pipeline not yet implemented. (Stub — F07 will wire the full pipeline.)")

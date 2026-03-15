"""KGB extraction pipeline — core async orchestration logic.

This module contains :func:`run_pipeline`, the single async function that wires
together all pipeline stages:

1. **Ingestion**: Read each input file and split it into overlapping chunks.
2. **Cost estimation & confirmation**: Print chunk count, ask y/n before any
   LLM calls.
3. **Triple extraction**: Dispatch all chunks concurrently via
   ``asyncio.gather`` with a caller-supplied ``asyncio.Semaphore``.
4. **Normalization & deduplication**: Canonicalize extracted triples and remove
   duplicates.
5. **Graph construction & output**: Build a NetworkX graph and serialize it to
   JSON.
6. **Summary**: Print node count, edge count, triples extracted, and duplicates
   removed.

Keeping this logic here (rather than directly in ``cli.py``) makes the pipeline
testable without going through Click's ``CliRunner``.
"""

import asyncio
import contextlib
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Any

import click
import openai

from kgb.extraction.extractor import ExtractionResult, extract_triples
from kgb.ingestion.chunking import chunk_text
from kgb.ingestion.reader import read_file
from kgb.models import Chunk, FilePath, Triple
from kgb.output.graph import build_graph, write_graph
from kgb.postprocessing.deduplication import deduplicate_triples
from kgb.postprocessing.normalization import normalize_triples


async def run_pipeline(
    input_files: tuple[str, ...],
    output: str,
    model: str,
    entities: tuple[str, ...],
    relationships: tuple[str, ...],
    chunk_size: int,
    chunk_overlap: int,
    concurrency: int,
    client: openai.AsyncOpenAI,
    *,
    confirm: bool = True,
    progress: bool = True,
) -> None:
    """Orchestrate the full KGB extraction pipeline.

    Reads all *input_files*, splits them into chunks, extracts triples from
    each chunk via the LLM (up to *concurrency* calls in flight simultaneously),
    normalizes and deduplicates the results, builds a NetworkX graph, and writes
    the JSON output to *output*.

    Args:
        input_files: Paths to one or more input text files (.txt or .md).
        output: Destination path for the output JSON knowledge graph file.
        model: LLM model identifier (e.g. ``"gpt-4o"``).
        entities: Optional entity type constraint strings.  Empty tuple means
            unconstrained.
        relationships: Optional relationship type constraint strings.  Empty
            tuple means unconstrained.
        chunk_size: Maximum characters per chunk when splitting documents.
        chunk_overlap: Characters of overlap between consecutive chunks.
        concurrency: Maximum number of simultaneous LLM API calls.
        client: Injected ``openai.AsyncOpenAI`` instance.  Tests supply a mock.
        confirm: When ``True`` (production default), display chunk count and
            ask the user to confirm before making any LLM calls.  Pass
            ``False`` in tests to skip the prompt.
        progress: When ``True`` (production default), display a Rich progress
            bar during extraction.  Pass ``False`` in tests to suppress Rich
            output.

    Raises:
        openai.APIError: Propagated uncaught if the LLM API returns an error.
        click.Abort: Raised (and propagated) when the user declines the
            confirmation prompt.
    """
    # ------------------------------------------------------------------
    # Stage 1: Ingest all files and build the flat chunk list
    # ------------------------------------------------------------------
    # List of (1-based document index, chunk) pairs.  Document index is used
    # for progress bar display text.
    all_chunks: list[tuple[int, Chunk]] = []

    for doc_index, file_path in enumerate(input_files, start=1):
        text = read_file(file_path)
        file_path_str = FilePath(str(Path(file_path)))
        chunks = chunk_text(
            text=text,
            source_file=file_path_str,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        for chunk in chunks:
            all_chunks.append((doc_index, chunk))

    total_chunks = len(all_chunks)
    num_files = len(input_files)

    # ------------------------------------------------------------------
    # Stage 2: Cost estimation and confirmation (FR-3)
    # ------------------------------------------------------------------
    if confirm:
        click.echo(
            f"{total_chunks} chunk(s) across {num_files} file(s) will require "
            f"{total_chunks} API call(s)."
        )
        click.confirm("Proceed?", abort=True)

    # ------------------------------------------------------------------
    # Stage 3: Async triple extraction with progress bar (FR-4, FR-8)
    # ------------------------------------------------------------------
    semaphore = asyncio.Semaphore(concurrency)
    entity_types: list[str] | None = list(entities) if entities else None
    relationship_types: list[str] | None = (
        list(relationships) if relationships else None
    )

    progress_ctx: AbstractContextManager[Any]
    if progress:
        from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn

        progress_ctx = Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
        )
    else:
        progress_ctx = contextlib.nullcontext()

    total_input_tokens: int = 0
    total_output_tokens: int = 0
    task_id: Any = None

    with progress_ctx as rich_progress:
        if progress and rich_progress is not None:
            task_id = rich_progress.add_task(
                description="Extracting triples...", total=total_chunks
            )

        async def _extract_with_progress(
            chunk_num: int, doc_idx: int, chunk: Chunk
        ) -> ExtractionResult:
            """Call extract_triples, update the progress description, and advance the bar."""
            nonlocal total_input_tokens, total_output_tokens
            result = await extract_triples(
                chunk=chunk,
                client=client,
                model=model,
                semaphore=semaphore,
                entity_types=entity_types,
                relationship_types=relationship_types,
            )
            total_input_tokens += result.input_tokens
            total_output_tokens += result.output_tokens
            if progress and rich_progress is not None:
                assert task_id is not None, (
                    "task_id must be set when progress=True and rich_progress is not None"
                )
                description = (
                    f"chunk {chunk_num}/{total_chunks} in document {doc_idx}/{num_files}"
                    f" | in_tokens: {total_input_tokens:,} out_tokens: {total_output_tokens:,}"
                )
                rich_progress.update(task_id, description=description)
                rich_progress.advance(task_id)
            return result

        coroutines = [
            _extract_with_progress(chunk_num=chunk_num, doc_idx=doc_idx, chunk=chunk)
            for chunk_num, (doc_idx, chunk) in enumerate(all_chunks, start=1)
        ]
        extraction_results: list[ExtractionResult] = await asyncio.gather(*coroutines)

    # ------------------------------------------------------------------
    # Stage 4: Flatten, normalize, and deduplicate (FR-5)
    # ------------------------------------------------------------------
    all_triples: list[Triple] = [t for er in extraction_results for t in er.triples]
    triples_extracted = len(all_triples)

    normalized = normalize_triples(all_triples)
    deduplicated = deduplicate_triples(normalized)
    duplicates_removed = len(normalized) - len(deduplicated)

    # ------------------------------------------------------------------
    # Stage 5: Graph construction and output (FR-7)
    # ------------------------------------------------------------------
    graph = build_graph(deduplicated)
    write_graph(graph, output)

    node_count = graph.number_of_nodes()
    edge_count = graph.number_of_edges()

    # ------------------------------------------------------------------
    # Stage 6: Summary output
    # ------------------------------------------------------------------
    click.echo("Extraction complete.")
    click.echo(f"  Nodes:              {node_count}")
    click.echo(f"  Edges:              {edge_count}")
    click.echo(f"  Triples extracted:  {triples_extracted}")
    click.echo(f"  Duplicates removed: {duplicates_removed}")
    click.echo(f"  Input tokens:       {total_input_tokens:,}")
    click.echo(f"  Output tokens:      {total_output_tokens:,}")

# KGB — Knowledge Graph Builder

**KGB** is a Python CLI tool that extracts knowledge graph triples from raw text documents using a Large Language Model (LLM). It produces a JSON knowledge graph file compatible with both [NetworkX](https://networkx.org/) and [D3.js](https://d3js.org/).

WARNING: This codebase was created by LLM coding agents without supervision - I wanted to test out my [Ralph Wiggum](https://ghuntley.com/loop/) agent harness. All features listed in [./features_list.json](./features_list.json) were created by my agent loop - subsequent features were created by hand-held agents.

## Setup and Installation

### Prerequisites

- Python 3.13+
- An OpenAI-compatible API endpoint

### Install

```bash
uv sync
```

### Environment Variables

```bash
export OPENAI_API_KEY="your-api-key"
export OPENAI_BASE_URL="your-openai-base-url"
```

### Usage

#### Extract a knowledge graph

```bash
uv run kgb extract \
  --input document.txt \
  --output output/graph.json \
  --model azure.gpt-5-mini \
  --entities "person organization technology" \
  --relationships "works-on depends-on" \
  --concurrency 5 \
  [--chunk-size 4000] \
  [--chunk-overlap 500] \
  [--verbose]
```

#### Visualise a knowledge graph

```bash
uv run kgb visualise \
  --input output/graph.json \
  --output output/graph.html
```

Opens `graph.html` in any modern browser — no internet connection required.
The file is fully self-contained: D3.js v7 and all graph data are embedded inline.

Features: force-directed layout, node drag, pan/zoom, always-visible labels,
node/edge hover tooltips with provenance, and case-insensitive search with
highlight.

### Running Tests

```bash
uv run pytest tests/
```

The test suite uses `pytest-asyncio` in `auto` mode (configured in `pyproject.toml`).
No environment variables are required to run the tests — all LLM calls are mocked.

## Codebase Layout

```
kgb/
├── src/kgb/                      # Main package
│   ├── __init__.py               # Package initialization
│   ├── cli.py                    # CLI entry point (click-based command interface)
│   ├── pipeline.py               # Async pipeline orchestration (run_pipeline)
│   ├── models.py                 # Core Pydantic domain models (Chunk, Triple, Provenance, etc.)
│   │
│   ├── ingestion/                # Document input and chunking
│   │   ├── __init__.py
│   │   ├── reader.py             # File reading logic (.txt, .md) with UTF-8 handling
│   │   └── chunking.py           # Rolling-window chunking with configurable size/overlap
│   │
│   ├── extraction/               # LLM-based triple extraction
│   │   ├── __init__.py
│   │   ├── schemas.py            # Pydantic models for LLM structured output
│   │   ├── prompts.py            # Prompt templates for triple extraction
│   │   └── extractor.py          # Async LLM client (openai.chat.completions.parse)
│   │
│   ├── postprocessing/           # Data cleaning and deduplication
│   │   ├── __init__.py
│   │   ├── normalization.py      # Text normalization (whitespace, case, Unicode NFC)
│   │   └── deduplication.py      # Exact deduplication of normalized triples
│   │
│   └── output/                   # Graph construction and serialization
│       ├── __init__.py
│       └── graph.py              # NetworkX graph building and node-link JSON export
│
└── tests/                        # Test suite
    ├── __init__.py
    ├── conftest.py               # Pytest fixtures and configuration
    ├── test_cli.py               # Unit tests for CLI scaffolding (F01)
    ├── test_models.py            # Unit tests for core domain models (F02)
    ├── test_ingestion.py         # Unit tests for file reading and chunking (F03)
    ├── test_chunking.py          # Focused unit tests for chunking algorithm and _snap_to_boundary (F08)
    ├── test_normalization.py     # Unit tests for text normalization
    ├── test_deduplication.py     # Unit tests for deduplication
    ├── test_extraction.py        # Integration tests with mocked LLM responses
    ├── test_graph.py             # Unit tests for NetworkX graph construction
    └── test_pipeline.py          # Integration tests for run_pipeline() (F07)
```

## Architecture

The pipeline follows a linear flow through four feature packages:

1. **ingestion** → Reads files and chunks them into overlapping windows
2. **extraction** → Sends chunks to LLM (async with concurrency control) and parses triples
3. **postprocessing** → Normalizes and deduplicates extracted triples
4. **output** → Builds NetworkX graph with provenance metadata and exports to JSON

**Design principles:**

- Clean module boundaries with minimal coupling between packages
- Async processing with configurable concurrency (`asyncio.Semaphore`)
- Fail-fast error handling (crashes with full stack trace on LLM failures)
- Pydantic models for all domain data structures
- Python logging with INFO default, DEBUG via `--verbose` flag

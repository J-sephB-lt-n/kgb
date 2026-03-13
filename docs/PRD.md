# KGB — Knowledge Graph Builder

## Introduction / Overview

**KGB** is a Python CLI tool that extracts knowledge graph triples from raw text documents using a Large Language Model (LLM). It produces a JSON knowledge graph file compatible with both [NetworkX](https://networkx.org/) and [D3.js](https://d3js.org/), enabling downstream visualization and analysis.

The tool is designed for developers and researchers who want to convert unstructured text into structured, queryable knowledge graphs with minimal configuration.

## Background and Problem Statement

Unstructured text (reports, notes, documentation) contains valuable relational knowledge — who works on what, which technologies depend on each other, which projects involve which people — but this knowledge is locked in prose. Manually extracting and structuring it is tedious and error-prone.

Modern LLMs are capable of extracting structured information from text, but there is no lightweight, developer-friendly CLI tool that:

- Accepts raw text files and produces a standard graph format.
- Lets the user control which entity and relationship types to extract.
- Handles document chunking transparently.
- Produces deduplicated, normalized output with provenance metadata.
- Outputs a format consumable by both Python graph libraries and JavaScript visualization frameworks.

## Goals / Objectives

1. **Accurate extraction**: Extracted triples should be highly accurate, with no triples missing from the source material.
2. **Developer ergonomics**: A single CLI command converts one or more text files into a knowledge graph JSON file.
3. **Flexibility**: Users can constrain extraction to specific entity types and/or relationship types, or leave both unconstrained.
4. **Quality**: Rule-based normalization and deduplication produce a clean, consistent graph.
5. **Transparency**: Every triple carries provenance metadata (source file, character offsets) so the user can trace it back to the original text.
6. **Interoperability**: Output format is natively loadable by NetworkX and directly consumable by D3.js force-directed graph visualizations.
7. **Distribution**: Packaged as a distributable Python package installable via `uv` / `pip`.

## Target Audience / User Personas

| Persona | Description |
|---|---|
| **Developer/Researcher** | A technical user comfortable with the command line, who has text documents and wants to extract structured knowledge for analysis or visualization. They have access to an OpenAI-compatible LLM API. |

## CLI Interface and User Flow

### Command Structure

```bash
kgb extract \
  --input <file1> [<file2> ...] \
  --output <output.json> \
  --model <model-name> \
  [--entities <type1> [<type2> ...]] \
  [--relationships <rel1> [<rel2> ...]] \
  [--chunk-size <chars>] \
  [--chunk-overlap <chars>]
```

### Arguments

| Argument | Required | Default | Description |
|---|---|---|---|
| `--input` | Yes | — | Paths to one or more input text files (.txt, .md), space-separated |
| `--output` | Yes | — | Path for the output JSON knowledge graph file |
| `--model` | Yes | — | LLM model identifier (e.g. `gpt-4o`, `gpt-4o-mini`) |
| `--entities` | No | Unconstrained | Entity types to extract (e.g. `people technologies projects`) |
| `--relationships` | No | Unconstrained | Relationship types to extract (e.g. `works-on depends-on`) |
| `--chunk-size` | No | 4000 | Maximum chunk size in characters |
| `--chunk-overlap` | No | 500 | Overlap between consecutive chunks in characters |

### User Flow

1. User invokes `kgb extract` with the required arguments.
2. The tool reads all input files and computes the chunking plan.
3. The tool displays the **estimated number of chunks and LLM API calls** and prompts the user for confirmation before proceeding.
4. Upon confirmation, the tool processes each chunk sequentially:
   - Sends the chunk to the LLM with a structured extraction prompt.
   - Parses the response into a list of triples using `chat.completions.parse()` with a Pydantic model.
   - A **Rich progress bar** is displayed with contextual text (e.g. `chunk 3/12 in document 1/5`).
5. After all chunks are processed, the tool runs rule-based normalization and deduplication.
6. The final knowledge graph is written to the specified output path in NetworkX node-link JSON format.
7. A summary is printed (number of nodes, edges, triples extracted, duplicates removed).

## User Stories / Use Cases

1. **Basic extraction**: _As a developer, I want to run `kgb extract --input meeting_notes.md --output graph.json --model gpt-4o` and get a knowledge graph of all entities and relationships found in my meeting notes._

2. **Constrained extraction**: _As a researcher, I want to specify `--entities people organizations --relationships "affiliated-with"` so that the tool only extracts the specific knowledge I care about, reducing noise._

3. **Multi-file extraction**: _As a developer, I want to pass multiple input files and get a single merged knowledge graph, with provenance metadata telling me which file each triple came from._

4. **Cost awareness**: _As a user, I want to see how many API calls will be made before the tool starts processing, so I can cancel if the cost would be too high._

5. **Provenance tracing**: _As a developer, I want to load the output graph in Python and, for any given edge, find the exact location in the source document where it was extracted from._

6. **D3.js visualization**: _As a frontend developer, I want to load the output JSON directly into a D3.js force-directed graph without any transformation._

## Functional Requirements

### FR-1: File Input

- Accept one or more input files via `--input`.
- Supported formats: `.txt`, `.md` (plain text).
- Files are read as UTF-8 text.
- The tool must crash with a clear error message if a file does not exist or cannot be read.

### FR-2: Document Chunking

- Split each input document into chunks of at most `--chunk-size` characters.
- Consecutive chunks overlap by `--chunk-overlap` characters (rolling window) to avoid missing entities at chunk boundaries.
- Chunk boundaries should prefer splitting at paragraph or sentence boundaries where possible (i.e. not mid-word).

### FR-3: Cost Estimation and User Confirmation

- Before making any LLM calls, display the total number of chunks across all files and the corresponding number of API calls.
- Require the user to confirm (y/n) before proceeding.

### FR-4: LLM-Based Triple Extraction

- Use the `openai` Python library's `chat.completions.parse()` method with a Pydantic `BaseModel` to extract a list of triples from each chunk.
- A triple consists of: `(subject, predicate, object)` where:
  - `subject` and `object` are entities (with an entity type if entity types are specified).
  - `predicate` is the relationship between them.
- The extraction prompt must incorporate user-specified entity types and/or relationship types as constraints when provided.
- LLM is called with `temperature=0` for deterministic output.
- API credentials are read from environment variables:
  - `OPENAI_API_KEY` (required, crash if missing)
  - `OPENAI_BASE_URL` (required, crash if missing)

### FR-5: Rule-Based Normalization and Deduplication

- **Normalization**:
  - Strip leading/trailing whitespace from all entity names and relationship labels.
  - Normalize Unicode (NFC normalization).
  - Collapse internal whitespace to single spaces.
  - Convert entity names and relationship labels to a canonical case (lowercase).
- **Deduplication**:
  - Exact deduplication: remove triples that are identical after normalization.
  - Fuzzy deduplication: merge entities that are near-matches (e.g. "javascript" vs "js", "bob smith" vs "bob"). Strategy TBD — at minimum, exact-match dedup must be implemented. Fuzzy matching is a stretch goal for v1.

### FR-6: Provenance Metadata

- Each triple in the output graph carries provenance metadata:
  - `source_file`: the input filename.
  - `chunk_start`: start character index of the chunk in the source file.
  - `chunk_end`: end character index of the chunk in the source file.

### FR-7: Output Format

- Output is a JSON file in NetworkX's `node_link_data()` format:
  ```json
  {
    "directed": true,
    "multigraph": true,
    "graph": {},
    "nodes": [
      { "id": "entity_name", "type": "person", ... }
    ],
    "links": [
      {
        "source": "entity_a",
        "target": "entity_b",
        "relationship": "works-on",
        "provenance": {
          "source_file": "notes.md",
          "chunk_start": 0,
          "chunk_end": 4000
        }
      }
    ]
  }
  ```
- The graph is **directed** (subject → object) and supports **multigraph** (multiple edges between the same pair of nodes).
- Written to the path specified by `--output`.

### FR-8: Progress Reporting

- Display a Rich progress bar during extraction.
- Progress text shows current position: e.g. `chunk 3/12 in document 1/5`.
- The progress bar advances once per completed chunk.

## Non-Functional Requirements

### NFR-1: Performance

- The bottleneck is LLM API latency. The tool should not introduce meaningful overhead beyond the API calls themselves.
- File I/O and normalization/deduplication should complete in negligible time relative to LLM calls.

### NFR-2: Usability

- Clear, actionable error messages for common failure modes (missing env vars, file not found, invalid arguments).
- LLM failures (API errors, malformed responses) cause the program to crash with the full stack trace — no silent failures.

### NFR-3: Compatibility

- Python 3.14.
- Cross-platform (Linux, macOS, Windows) — no platform-specific path handling.

### NFR-4: Packaging

- Distributed as a Python package using `uv`.
- Installable via `uv pip install` or `pip install`.
- The `kgb` command is registered as a console entry point.

## Out of Scope / Non-Goals (v1)

- **LLM-assisted deduplication/normalization** — future enhancement.
- **Retry/resilience logic** for LLM failures — future enhancement.
- **Visualization layer** — separate future project (D3.js).
- **Incremental extraction** — appending new triples to an existing graph.
- **Streaming / real-time processing**.
- **Non-text input formats** (PDF, DOCX, HTML, etc.).
- **Authentication beyond environment variables**.
- **Configurable LLM parameters** beyond model name (temperature is hardcoded to 0).

## Assumptions

1. The user has access to an OpenAI-compatible API and has set `OPENAI_API_KEY` and `OPENAI_BASE_URL` as environment variables.
2. Input documents are UTF-8 encoded plain text.
3. The chosen LLM model supports structured output / function calling (required by `chat.completions.parse()`).
4. Documents are small enough to be read entirely into memory.

## Constraints

1. **Python 3.14** — the project targets this specific version.
2. **OpenAI library only** — no other LLM client libraries.
3. **No database** — output is a flat JSON file, not a graph database.

## Success Metrics

1. **Qualitative accuracy**: Manual inspection of output from sample documents confirms that extracted triples are highly accurate and no triples are missing.
2. **Format compatibility**: Output JSON loads successfully into NetworkX via `node_link_graph()` and renders in a D3.js force-directed graph without transformation.
3. **Provenance correctness**: For any triple in the output, the provenance metadata correctly identifies the source text passage.

## Acceptance Criteria

- [ ] `kgb extract` can process one or more `.txt` / `.md` files and produce a valid JSON knowledge graph.
- [ ] The user can specify entity types and/or relationship types to constrain extraction.
- [ ] The user can specify the LLM model.
- [ ] Chunk count and API call estimate is displayed, and user confirmation is required before proceeding.
- [ ] A Rich progress bar with contextual text (chunk X/Y in document A/B) is displayed during processing.
- [ ] Output JSON is loadable by `networkx.node_link_graph()`.
- [ ] Output JSON is directly consumable by D3.js (nodes + links structure).
- [ ] Each link in the output carries provenance metadata (source file, start/end char indices).
- [ ] Rule-based normalization and exact deduplication are applied to the extracted triples.
- [ ] The tool crashes with a clear error if `OPENAI_API_KEY` or `OPENAI_BASE_URL` are not set.

## Dependencies and Integrations

| Dependency | Purpose |
|---|---|
| `openai` | LLM API client |
| `pydantic` | Structured output schema for triple extraction |
| `networkx` | Graph construction and JSON serialization |
| `rich` | CLI progress bars and styled output |
| `click` or `argparse` | CLI argument parsing (TBD) |

## Risks and Mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| LLM produces low-quality or hallucinated triples | Medium | High | Use temperature=0, structured output with Pydantic, constrained entity/relationship types |
| Rate limiting on LLM API | Medium | Medium | Known limitation for v1; user can reduce batch size. Retry logic is a future enhancement. |
| Fuzzy dedup is hard to get right | High | Low | Exact dedup only for v1; fuzzy matching is a stretch goal |
| Rolling-window chunking produces many duplicates | Medium | Low | Deduplication step handles this; overlap size is configurable |

## Decomposition into Epics

### Epic 1: Project Scaffolding
- Set up `uv` project with `pyproject.toml`.
- Configure console entry point for `kgb`.
- Set up project structure and dependencies.

### Epic 2: Document Ingestion and Chunking
- File reading (single and multi-file).
- Rolling-window chunking with configurable size and overlap.
- Smart boundary detection (prefer paragraph/sentence breaks).

### Epic 3: LLM Triple Extraction
- Pydantic model for triple schema.
- Prompt engineering for triple extraction (with optional entity/relationship constraints).
- Integration with `openai` `chat.completions.parse()`.

### Epic 4: Normalization and Deduplication
- Text normalization (whitespace, case, Unicode).
- Exact deduplication.
- (Stretch) Fuzzy deduplication.

### Epic 5: Graph Construction and Output
- Build NetworkX graph from extracted triples.
- Attach provenance metadata to edges.
- Serialize to node-link JSON format.

### Epic 6: CLI Interface and UX
- CLI argument parsing (`kgb extract` subcommand).
- Cost estimation and user confirmation prompt.
- Rich progress bar with contextual text.
- Summary output on completion.

### Epic 7: Testing and Documentation
- Unit tests for chunking, normalization, deduplication.
- Integration test with mocked LLM responses.
- README with setup and usage instructions.

## Milestones and Phasing

| Milestone | Epics | Description |
|---|---|---|
| **M1: Walking skeleton** | 1, 6 | Project scaffolded, `kgb extract` command parses args and prints them. |
| **M2: Core pipeline** | 2, 3, 5 | End-to-end extraction from a single file, producing a valid JSON graph (no dedup, no progress bar). |
| **M3: Quality and UX** | 4, 6 | Normalization, deduplication, progress bar, cost estimation, multi-file support. |
| **M4: Polish** | 7 | Tests, documentation, packaging verification. |

## Open Questions / Future Considerations

1. **CLI framework**: `click` vs `argparse` — `click` is more ergonomic for subcommand patterns but adds a dependency. To be decided during implementation.
2. **Fuzzy deduplication**: What similarity threshold and algorithm to use (Levenshtein, Jaro-Winkler, etc.)? Deferred to implementation of the stretch goal.
3. **LLM-assisted normalization (v2)**: A second LLM pass to canonicalize entities (e.g. merging "React.js", "ReactJS", "React" into one node). Design TBD.
4. **Incremental extraction (v2)**: Appending to an existing graph — requires merge logic and conflict resolution.
5. **D3.js visualization layer**: Separate project, consuming the JSON output of `kgb`. Likely a standalone web app.
6. **Token-based chunking**: Switching from character-based to token-based chunking for more accurate context window management. Requires a tokenizer dependency.

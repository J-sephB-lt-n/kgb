"""Unit tests for kgb.visualisation.renderer — HTML generation from graph data.

Tests cover:
- ``render_html``: returns a non-empty string, valid HTML structure, embedded graph data,
  self-contained (no CDN links), D3.js embedded, and required UI affordances present.

All tests complete in under 1 second (in-memory rendering, no I/O).
"""

import json

import pytest

from kgb.visualisation.renderer import render_html


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _minimal_graph() -> dict:
    """Return a minimal valid graph dict (empty nodes/links)."""
    return {
        "directed": True,
        "multigraph": True,
        "graph": {},
        "nodes": [],
        "links": [],
    }


def _graph_with_data() -> dict:
    """Return a valid graph dict with one node and one link."""
    return {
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


# ---------------------------------------------------------------------------
# Group 1: Return type and basic structure
# ---------------------------------------------------------------------------


def test_render_html_returns_a_string() -> None:
    """render_html returns a str."""
    result = render_html(_minimal_graph())
    assert isinstance(result, str), "render_html must return a str"


def test_render_html_returns_non_empty_string() -> None:
    """render_html returns a non-empty string."""
    result = render_html(_minimal_graph())
    assert len(result) > 0, "render_html must not return an empty string"


def test_render_html_output_starts_with_doctype_or_html_tag() -> None:
    """The output begins with a standard HTML doctype or <html> opening."""
    result = render_html(_minimal_graph()).lstrip()
    assert result.lower().startswith("<!doctype") or result.lower().startswith(
        "<html"
    ), "HTML output should start with <!DOCTYPE or <html"


def test_render_html_contains_html_tag() -> None:
    """The output contains an <html> tag."""
    result = render_html(_minimal_graph())
    assert "<html" in result.lower(), "Output must contain an <html> tag"


def test_render_html_contains_head_tag() -> None:
    """The output contains a <head> section."""
    result = render_html(_minimal_graph())
    assert "<head" in result.lower(), "Output must contain a <head> tag"


def test_render_html_contains_body_tag() -> None:
    """The output contains a <body> section."""
    result = render_html(_minimal_graph())
    assert "<body" in result.lower(), "Output must contain a <body> tag"


# ---------------------------------------------------------------------------
# Group 2: Self-contained / no external dependencies (FR-VIS-03)
# ---------------------------------------------------------------------------


def test_render_html_contains_no_cdn_links() -> None:
    """The output contains no references to CDN URLs (cdn.jsdelivr.net, unpkg.com, etc.)."""
    result = render_html(_minimal_graph())
    cdn_patterns = [
        "cdn.jsdelivr.net",
        "unpkg.com",
        "cdnjs.cloudflare.com",
        "cdn.skypack.dev",
    ]
    for pattern in cdn_patterns:
        assert pattern not in result, f"Output must not reference CDN: {pattern}"


def test_render_html_contains_no_external_script_src() -> None:
    """No <script src='http...'>  external script tags are present."""
    result = render_html(_minimal_graph()).lower()
    # A script with an http(s) src is an external dependency
    import re

    external_scripts = re.findall(r'<script[^>]+src=["\']https?://', result)
    assert len(external_scripts) == 0, (
        f"Output must not contain external script src tags; found: {external_scripts}"
    )


def test_render_html_contains_embedded_d3_code() -> None:
    """D3.js is embedded inline (the output contains D3.js source text)."""
    result = render_html(_minimal_graph())
    # D3.js v7 always contains the string "d3" and force simulation references
    assert "forceSimulation" in result, (
        "Embedded D3.js must include 'forceSimulation' (force layout function)"
    )


def test_render_html_contains_no_link_rel_stylesheet_with_href() -> None:
    """No external stylesheets are loaded via <link rel='stylesheet' href='http...'>."""
    result = render_html(_minimal_graph()).lower()
    import re

    external_css = re.findall(
        r'<link[^>]+rel=["\']stylesheet["\'][^>]+href=["\']https?://', result
    )
    assert len(external_css) == 0, "Output must not load external stylesheets"


# ---------------------------------------------------------------------------
# Group 3: Graph data embedding (FR-VIS-03)
# ---------------------------------------------------------------------------


def test_render_html_embeds_node_id_from_graph_data() -> None:
    """The graph's node IDs appear in the rendered HTML (embedded as data)."""
    graph = _graph_with_data()
    result = render_html(graph)
    assert "alice" in result, "Node id 'alice' must be present in the rendered HTML"
    assert "bob" in result, "Node id 'bob' must be present in the rendered HTML"


def test_render_html_embeds_relationship_label_from_graph_data() -> None:
    """The relationship label appears in the rendered HTML."""
    graph = _graph_with_data()
    result = render_html(graph)
    assert "knows" in result, (
        "Relationship label 'knows' must appear in the rendered HTML"
    )


def test_render_html_embeds_provenance_source_file() -> None:
    """The provenance source_file value appears in the rendered HTML."""
    graph = _graph_with_data()
    result = render_html(graph)
    assert "doc.txt" in result, (
        "Provenance source_file 'doc.txt' must appear in the rendered HTML"
    )


def test_render_html_graph_data_is_valid_json_in_output() -> None:
    """The graph data embedded in the HTML is parseable as JSON."""
    import re

    graph = _graph_with_data()
    result = render_html(graph)
    # Look for the JSON assignment pattern used to embed graph data
    # e.g. const GRAPH_DATA = {...};  or window.GRAPH_DATA = {...};
    match = re.search(
        r"(?:const|var|let|window\.)\s*GRAPH_DATA\s*=\s*(\{.*?\});", result, re.DOTALL
    )
    assert match is not None, (
        "HTML must embed graph data as a JS variable named GRAPH_DATA"
    )
    json_str = match.group(1)
    parsed = json.loads(json_str)
    assert "nodes" in parsed, "Embedded GRAPH_DATA must contain 'nodes'"
    assert "links" in parsed, "Embedded GRAPH_DATA must contain 'links'"


# ---------------------------------------------------------------------------
# Group 4: UI affordances present in the HTML (FR-VIS-04 through FR-VIS-09)
# ---------------------------------------------------------------------------


def test_render_html_contains_svg_element() -> None:
    """The HTML contains an SVG element (used by D3 force graph rendering)."""
    result = render_html(_minimal_graph())
    assert "<svg" in result.lower(), (
        "Output must contain an <svg> element for the force graph"
    )


def test_render_html_contains_search_input() -> None:
    """The HTML contains a search input element (FR-VIS-09)."""
    result = render_html(_minimal_graph())
    assert 'type="text"' in result.lower() or "input" in result.lower(), (
        "Output must contain a search <input> element"
    )


def test_render_html_references_drag_behaviour() -> None:
    """The embedded JS references drag behaviour (FR-VIS-04)."""
    result = render_html(_minimal_graph())
    assert "drag" in result.lower(), (
        "Rendered HTML JS must reference drag behaviour for node dragging"
    )


def test_render_html_references_zoom_behaviour() -> None:
    """The embedded JS references zoom behaviour (FR-VIS-05)."""
    result = render_html(_minimal_graph())
    assert "zoom" in result.lower(), (
        "Rendered HTML JS must reference zoom behaviour for pan/zoom"
    )


# ---------------------------------------------------------------------------
# Group 5: Security — HTML/JS escaping (NFR-VIS-05)
# ---------------------------------------------------------------------------


def test_render_html_escapes_angle_brackets_in_node_ids() -> None:
    """Node IDs containing < > are safely escaped and do not appear as raw HTML tags."""
    graph = _minimal_valid_graph_with_node("<script>alert(1)</script>")
    result = render_html(graph)
    assert "<script>alert(1)</script>" not in result, (
        "Raw <script> injection from node id must be escaped/neutralised"
    )


def test_render_html_escapes_quotes_in_relationship_labels() -> None:
    """Relationship labels containing quotes are safely escaped."""
    graph = _minimal_graph()
    graph["nodes"] = [{"id": "alice"}, {"id": "bob"}]
    graph["links"] = [
        {
            "source": "alice",
            "target": "bob",
            "relationship": 'breaks"quotes',
            "provenance": {"source_file": "x.txt", "chunk_start": 0, "chunk_end": 1},
        }
    ]
    result = render_html(graph)
    # The raw unescaped string should not break out of a JS string context
    assert 'breaks"quotes' not in result or (
        # acceptable if it is safely embedded inside JSON (which escapes quotes)
        json.dumps('breaks"quotes') in result
    ), "Unescaped double-quote in relationship label could be an injection risk"


# ---------------------------------------------------------------------------
# Helpers for security tests
# ---------------------------------------------------------------------------


def _minimal_valid_graph_with_node(node_id: str) -> dict:
    return {
        "directed": True,
        "multigraph": True,
        "graph": {},
        "nodes": [{"id": node_id}],
        "links": [],
    }

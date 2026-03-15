"""HTML rendering for the kgb visualise command.

Provides a single public function :func:`render_html` that produces a fully
self-contained, offline-capable HTML page containing a D3.js v7 force-directed
graph explorer from a validated kgb extract graph dict.

The D3.js v7 minified source is read from the package's ``static/`` directory
(stored at ``kgb/visualisation/static/d3.v7.min.js``) and embedded inline so
that the generated HTML has no external dependencies.  Graph data is embedded
via :func:`json.dumps`, which safely escapes ``<``, ``>``, ``&``, and ``"``
within JSON string values, preventing XSS injection.
"""

import importlib.resources
import json

import jinja2


def _load_d3_source() -> str:
    """Read the bundled D3.js v7 minified source from the package static dir.

    Returns:
        The full D3.js v7 source as a string.
    """
    package_files = importlib.resources.files("kgb.visualisation")
    d3_path = package_files.joinpath("static/d3.v7.min.js")
    return d3_path.read_text(encoding="utf-8")


def _build_jinja_env() -> jinja2.Environment:
    """Construct a Jinja2 :class:`~jinja2.Environment` backed by the package templates.

    ``autoescape`` is disabled because graph data is embedded via
    :func:`json.dumps` (which provides its own escaping), and the D3.js source
    is trusted static content stored in the package.

    Returns:
        A configured :class:`~jinja2.Environment` instance.
    """
    loader = jinja2.PackageLoader("kgb.visualisation", "templates")
    return jinja2.Environment(loader=loader, autoescape=False)


def render_html(graph_data: dict) -> str:
    """Render a self-contained HTML graph explorer from a kgb extract graph dict.

    The caller is responsible for validating *graph_data* before passing it
    here (see :func:`kgb.visualisation.validator.validate_graph_json`).

    Args:
        graph_data: A dict conforming to the kgb extract NetworkX node-link
            JSON schema.  Must contain at minimum ``"nodes"`` and ``"links"``
            lists.

    Returns:
        A complete HTML document as a string.  The document is self-contained:
        all JavaScript (D3.js v7 + graph logic) and styles are inline.  No
        network requests are made when the file is opened in a browser.
    """
    assert isinstance(graph_data, dict), "graph_data must be a dict"

    d3_source = _load_d3_source()
    env = _build_jinja_env()
    template = env.get_template("graph.html.j2")

    # json.dumps alone does not escape `<`, `>`, or `&`, which allows a node
    # id like `</script><script>` to break out of the embedding script block.
    # We post-process the JSON string to replace these characters with their
    # Unicode escape sequences — this keeps the JSON valid while neutralising
    # any HTML injection.
    graph_data_json = (
        json.dumps(graph_data)
        .replace("<", r"\u003c")
        .replace(">", r"\u003e")
        .replace("&", r"\u0026")
    )

    return template.render(
        graph_data_json=graph_data_json,
        d3_source=d3_source,
    )

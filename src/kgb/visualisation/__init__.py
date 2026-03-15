"""kgb.visualisation — interactive HTML graph explorer.

Exposes the ``kgb visualise`` CLI subcommand which converts a ``kgb extract``
NetworkX node-link JSON file into a fully self-contained, offline-capable
HTML page with a D3.js v7 force-directed graph.

Public surface:
    - :func:`kgb.visualisation.validator.validate_graph_json`
    - :func:`kgb.visualisation.renderer.render_html`
"""

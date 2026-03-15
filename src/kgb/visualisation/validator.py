"""Schema validation for kgb extract JSON graph documents.

Provides a single public function :func:`validate_graph_json` that checks
whether a Python object conforms to the NetworkX node-link JSON schema
produced by ``kgb extract``.  All validation issues are collected and
reported together in a single :class:`ValueError` rather than failing on
the first error — this gives users actionable, complete feedback.
"""

from typing import cast


def validate_graph_json(data: object) -> None:
    """Validate that *data* conforms to the kgb extract graph JSON schema.

    Checks performed (in order):
    1. Top-level value must be a ``dict``.
    2. Required top-level keys: ``directed``, ``multigraph``, ``nodes``, ``links``.
    3. ``directed`` must be ``True``; ``multigraph`` must be ``True``.
    4. ``nodes`` must be a ``list``; ``links`` must be a ``list``.
    5. Each node must be a ``dict`` with a non-empty string ``id``.
    6. Each link must be a ``dict`` with:
       - ``source``: string
       - ``target``: string
       - ``relationship``: non-empty string
       - ``provenance``: ``dict`` with
           - ``source_file``: string
           - ``chunk_start``: int
           - ``chunk_end``: int

    Extra fields on nodes, links, or provenance dicts are tolerated for
    forward compatibility.

    Args:
        data: The object to validate (typically the result of ``json.loads``
            on a ``kgb extract`` output file).

    Raises:
        ValueError: If one or more validation issues are found.  The error
            message contains all issues joined by newlines so that the caller
            can display them to the user without further parsing.
    """
    issues: list[str] = []

    if not isinstance(data, dict):
        issues.append(
            "Top-level value must be a dict (JSON object); "
            f"got {type(data).__name__!r} instead."
        )
        raise ValueError("\n".join(issues))

    # From here on `data` is known to be a dict; use cast so the type checker
    # can resolve key access and iteration correctly.
    graph: dict[str, object] = cast("dict[str, object]", data)

    # -----------------------------------------------------------------------
    # Required top-level keys
    # -----------------------------------------------------------------------
    for required_key in ("directed", "multigraph", "nodes", "links"):
        if required_key not in graph:
            issues.append(f"Missing required top-level key: {required_key!r}.")

    if issues:
        raise ValueError("\n".join(issues))

    # -----------------------------------------------------------------------
    # directed and multigraph must both be True
    # -----------------------------------------------------------------------
    if graph["directed"] is not True:
        issues.append(
            f"'directed' must be True (kgb extract always produces directed graphs); "
            f"got {graph['directed']!r}."
        )

    if graph["multigraph"] is not True:
        issues.append(
            f"'multigraph' must be True (kgb extract always produces multigraphs); "
            f"got {graph['multigraph']!r}."
        )

    # -----------------------------------------------------------------------
    # nodes and links must be lists
    # -----------------------------------------------------------------------
    if not isinstance(graph["nodes"], list):
        issues.append(f"'nodes' must be a list; got {type(graph['nodes']).__name__!r}.")

    if not isinstance(graph["links"], list):
        issues.append(f"'links' must be a list; got {type(graph['links']).__name__!r}.")

    if issues:
        raise ValueError("\n".join(issues))

    # -----------------------------------------------------------------------
    # Validate each node
    # -----------------------------------------------------------------------
    for index, node in enumerate(cast("list[object]", graph["nodes"])):
        prefix = f"nodes[{index}]"

        if not isinstance(node, dict):
            issues.append(
                f"{prefix}: each node must be a dict; got {type(node).__name__!r}."
            )
            continue

        node_dict: dict[str, object] = cast("dict[str, object]", node)

        if "id" not in node_dict:
            issues.append(f"{prefix}: node is missing required field 'id'.")
        elif not isinstance(node_dict["id"], str):
            issues.append(
                f"{prefix}: node 'id' must be a string; "
                f"got {type(node_dict['id']).__name__!r}."
            )
        elif node_dict["id"] == "":
            issues.append(f"{prefix}: node 'id' must be a non-empty string.")

    # -----------------------------------------------------------------------
    # Validate each link
    # -----------------------------------------------------------------------
    for index, link in enumerate(cast("list[object]", graph["links"])):
        prefix = f"links[{index}]"

        if not isinstance(link, dict):
            issues.append(
                f"{prefix}: each link must be a dict; got {type(link).__name__!r}."
            )
            continue

        link_dict: dict[str, object] = cast("dict[str, object]", link)

        # --- source ---
        if "source" not in link_dict:
            issues.append(f"{prefix}: link is missing required field 'source'.")
        elif not isinstance(link_dict["source"], str):
            issues.append(
                f"{prefix}: link 'source' must be a string; "
                f"got {type(link_dict['source']).__name__!r}."
            )

        # --- target ---
        if "target" not in link_dict:
            issues.append(f"{prefix}: link is missing required field 'target'.")
        elif not isinstance(link_dict["target"], str):
            issues.append(
                f"{prefix}: link 'target' must be a string; "
                f"got {type(link_dict['target']).__name__!r}."
            )

        # --- relationship ---
        if "relationship" not in link_dict:
            issues.append(f"{prefix}: link is missing required field 'relationship'.")
        elif not isinstance(link_dict["relationship"], str):
            issues.append(
                f"{prefix}: link 'relationship' must be a string; "
                f"got {type(link_dict['relationship']).__name__!r}."
            )
        elif link_dict["relationship"] == "":
            issues.append(f"{prefix}: link 'relationship' must be a non-empty string.")

        # --- provenance ---
        if "provenance" not in link_dict:
            issues.append(f"{prefix}: link is missing required field 'provenance'.")
        elif not isinstance(link_dict["provenance"], dict):
            issues.append(
                f"{prefix}: link 'provenance' must be a dict; "
                f"got {type(link_dict['provenance']).__name__!r}."
            )
        else:
            prov: dict[str, object] = cast("dict[str, object]", link_dict["provenance"])
            prov_prefix = f"{prefix}.provenance"

            if "source_file" not in prov:
                issues.append(f"{prov_prefix}: missing required field 'source_file'.")
            elif not isinstance(prov["source_file"], str):
                issues.append(
                    f"{prov_prefix}: 'source_file' must be a string; "
                    f"got {type(prov['source_file']).__name__!r}."
                )

            if "chunk_start" not in prov:
                issues.append(f"{prov_prefix}: missing required field 'chunk_start'.")
            elif not isinstance(prov["chunk_start"], int) or isinstance(
                prov["chunk_start"], bool
            ):
                issues.append(
                    f"{prov_prefix}: 'chunk_start' must be an int; "
                    f"got {type(prov['chunk_start']).__name__!r}."
                )

            if "chunk_end" not in prov:
                issues.append(f"{prov_prefix}: missing required field 'chunk_end'.")
            elif not isinstance(prov["chunk_end"], int) or isinstance(
                prov["chunk_end"], bool
            ):
                issues.append(
                    f"{prov_prefix}: 'chunk_end' must be an int; "
                    f"got {type(prov['chunk_end']).__name__!r}."
                )

    if issues:
        raise ValueError("\n".join(issues))

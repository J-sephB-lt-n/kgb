"""File reading utilities for the KGB ingestion layer.

Reads plain-text documents (.txt, .md) as UTF-8 strings. Fails fast with
descriptive exceptions when a file is missing, unreadable, or has an
unsupported extension — consistent with the project's fail-fast error policy.
"""

import pathlib

# Extensions accepted for reading (case-insensitive comparison used at runtime).
_SUPPORTED_EXTENSIONS: frozenset[str] = frozenset({".txt", ".md"})


def read_file(path: pathlib.Path | str) -> str:
    """Read a single text file and return its UTF-8 content as a string.

    Only ``.txt`` and ``.md`` files (case-insensitive) are accepted.  Any
    other extension raises :class:`ValueError`.  Missing or unreadable files
    propagate the natural :class:`FileNotFoundError` / :class:`OSError` from
    :meth:`pathlib.Path.read_text`.

    Args:
        path: Filesystem path to the file, either as a :class:`pathlib.Path`
            or a plain string.

    Returns:
        The full UTF-8 text content of the file.

    Raises:
        ValueError: If the file extension is not ``.txt`` or ``.md``.
        FileNotFoundError: If the file does not exist at *path*.
        OSError: If the file exists but cannot be read (e.g. permission error).
    """
    file_path = pathlib.Path(path)
    extension = file_path.suffix.lower()

    if extension not in _SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file extension '{file_path.suffix}'. "
            f"Only {sorted(_SUPPORTED_EXTENSIONS)} files are accepted."
        )

    return file_path.read_text(encoding="utf-8")

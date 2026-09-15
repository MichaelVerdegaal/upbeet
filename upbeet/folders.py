"""Source-folder suggestions for the import view.

Filesystem-derived, so kept apart from ``suggestions.py``, which offers values
already in the library. New music is dropped under ``UPBEET_MUSIC_DIR/_inbox``
(the README worked example), so that is where the import view looks first for a
starting point and folder suggestions.
"""

from __future__ import annotations

import os
from pathlib import Path

# Two levels reach both a flat drop (``_inbox/hiphop-es``) and an artist/album
# layout (``_inbox/artist/album``). The cap keeps a large inbox from stalling
# the event loop the suggestions are built on.
_MAX_DEPTH = 2
_MAX_ENTRIES = 500


def source_root() -> Path | None:
    """Return the folder the import view should anchor the source input at.

    Prefers the ``_inbox`` convention under ``UPBEET_MUSIC_DIR``, falling back
    to the music dir itself. Returns ``None`` when the variable is unset or does
    not point at a directory, so a dev run without it degrades to a plain input.
    """
    music_dir = os.environ.get("UPBEET_MUSIC_DIR")
    if not music_dir:
        return None

    root = Path(music_dir)
    if not root.is_dir():
        return None

    inbox = root / "_inbox"
    return inbox if inbox.is_dir() else root


def folder_suggestions(root: Path | None) -> list[str]:
    """Directory paths under ``root``, relative to it, for input autocomplete.

    The import input hides ``root`` behind a prefix and edits only the part
    inside it, so the suggestions are relative (``hiphop-es``, ``artist/album``)
    rather than absolute.

    Walks up to ``_MAX_DEPTH`` levels deep and stops at ``_MAX_ENTRIES`` so the
    list stays bounded. Hidden directories are skipped. Returns an empty list
    when ``root`` is missing.
    """
    if root is None or not root.is_dir():
        return []

    found: list[str] = []
    stack: list[tuple[Path, int]] = [(root, 0)]
    while stack and len(found) < _MAX_ENTRIES:
        current, depth = stack.pop()
        try:
            children = sorted(current.iterdir())
        except OSError:
            continue
        for child in children:
            if child.name.startswith(".") or not child.is_dir():
                continue
            found.append(str(child.relative_to(root)))
            if depth + 1 < _MAX_DEPTH:
                stack.append((child, depth + 1))

    return sorted(found)

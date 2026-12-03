"""What is waiting on disk to be imported.

Filesystem-derived, so kept apart from ``suggestions.py``, which offers values
already in the library. New music is dropped under ``UPBEET_MUSIC_DIR/_inbox``
(the README worked example), so that is where the import view looks first for a
starting point and for the folders to offer.
"""

from __future__ import annotations

import os
from pathlib import Path

from beets.importer.tasks import albums_in_dir
from beets.util import bytestring_path

# Two levels reach both a flat drop (``_inbox/hiphop-es``) and an artist/album
# layout (``_inbox/artist/album``). The cap keeps a large inbox from stalling
# the event loop the suggestions are built on.
_MAX_DEPTH = 2
_MAX_ENTRIES = 500

# File suffixes of the formats beets can import. ``mediafile.TYPES`` names the
# formats, not their suffixes: an ``.m4a`` file is type ``aac`` or ``alac``.
_AUDIO_SUFFIXES = frozenset(
    {
        ".aac",
        ".aif",
        ".aifc",
        ".aiff",
        ".alac",
        ".ape",
        ".asf",
        ".dsf",
        ".flac",
        ".m4a",
        ".m4b",
        ".mp3",
        ".mp4",
        ".mpc",
        ".oga",
        ".ogg",
        ".opus",
        ".wav",
        ".wma",
        ".wv",
    }
)

# The entry of ``waiting_folders`` for the root itself. It resolves to the root
# when joined to it.
WHOLE_ROOT = "."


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


def count_audio_files(paths: list[Path]) -> int:
    """Count the importable audio files under ``paths``.

    The walk is beets' own ``albums_in_dir``, so the ``ignore`` patterns,
    ``ignore_hidden`` and multi-disc grouping match what the importer will see.
    A missing path or an unreadable folder counts as zero rather than raising.
    """
    total = 0
    for path in paths:
        if path.is_file():
            total += path.suffix.lower() in _AUDIO_SUFFIXES
        elif path.is_dir():
            for _, files in albums_in_dir(bytestring_path(path)):
                total += sum(
                    Path(os.fsdecode(file)).suffix.lower() in _AUDIO_SUFFIXES
                    for file in files
                )
    return total


def _folders(root: Path) -> list[str]:
    """Directories under ``root``, relative to it, hidden ones left out.

    Walks ``_MAX_DEPTH`` levels deep and stops at ``_MAX_ENTRIES``.
    """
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


def waiting_folders(root: Path) -> dict[str, int]:
    """The folders under ``root`` that hold audio files, with how many.

    Keys are relative to ``root`` (``hiphop-es``, ``artist/album``), and
    ``WHOLE_ROOT`` stands for ``root`` itself when anything is waiting at all.
    A folder's count includes its subfolders. Empty folders are left out, so
    the result is what still has to be imported.
    """
    if not root.is_dir():
        return {}
    waiting: dict[str, int] = {}
    total = count_audio_files([root])
    if total:
        waiting[WHOLE_ROOT] = total
    for folder in _folders(root):
        count = count_audio_files([root / folder])
        if count:
            waiting[folder] = count
    return waiting

"""Bootstrap the beets process-global singletons once per process."""

from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path

import beets
from beets import plugins
from beets.library import Library
from beets.ui import _open_library

_library: Library | None = None
_log = logging.getLogger(__name__)


def _resolve_beetsdir() -> str | None:
    """Return the config directory beets will read, setting ``BEETSDIR`` if needed.

    ``UPBEET_MUSIC_DIR`` is the single variable a deployment sets: the music
    root, mounted into the container at its host path. beets itself only reads
    ``BEETSDIR``, so it is derived here, before ``beets.config.read()``. An
    explicit ``BEETSDIR`` wins, and with neither set beets falls back to its own
    default location.
    """
    beetsdir = os.environ.get("BEETSDIR")
    if beetsdir:
        return beetsdir

    music_dir = os.environ.get("UPBEET_MUSIC_DIR")
    if not music_dir:
        return None

    if not Path(music_dir).is_dir():
        raise RuntimeError(
            f"UPBEET_MUSIC_DIR is {music_dir}, which does not exist. "
            "In Docker, mount it at the same path it has on the host."
        )

    beetsdir = str(Path(music_dir) / "beets-config")
    os.environ["BEETSDIR"] = beetsdir
    return beetsdir


def _check_library_directory() -> None:
    """Fail loudly when the library database's directory is not there.

    beets would otherwise offer to create it interactively, and with no stdin
    that prompt dies on EOF inside a restart loop. In a container the directory
    is almost always a mount the deployment forgot, so creating it silently
    would hide the real problem behind an empty library.
    """
    dbpath = Path(os.fsdecode(beets.config["library"].as_filename()))
    if not dbpath.parent.is_dir():
        raise RuntimeError(
            f"The library database directory {dbpath.parent} does not exist. "
            f"beets config.yaml points its `library` at {dbpath}; either mount "
            "that directory into the container at the same path or point "
            "`library` somewhere already mounted."
        )


def bootstrap() -> Library:
    """Load plugins, open the library, and return the Library instance.

    This follows the CLI bootstrap in ``beets/ui/__init__.py::_setup``.
    ``_open_library`` is private; isolating it here keeps the workaround in one
    place.
    """
    global _library
    if _library is not None:
        return _library

    beetsdir = _resolve_beetsdir()
    if beetsdir and not Path(beetsdir, "config.yaml").is_file():
        # beets would fall back to its built-in defaults and open an empty
        # library somewhere else, which looks like data loss rather than a
        # missing file.
        raise RuntimeError(f"No config.yaml in {beetsdir}.")

    beets.config.read()
    _check_library_directory()
    plugins.load_plugins()
    _library = _open_library(beets.config)
    plugins.send("library_opened", lib=_library)

    fpcalc = shutil.which("fpcalc")
    if fpcalc:
        _log.debug("fpcalc found at %s", fpcalc)
    else:
        _log.warning("fpcalc not found on PATH; chroma fingerprinting is disabled")

    return _library


def library() -> Library:
    """Return the bootstrapped library, raising if ``bootstrap`` was not called."""
    if _library is None:
        raise RuntimeError("Library not bootstrapped. Call bootstrap() first.")
    return _library

"""Bootstrap the beets process-global singletons once per process."""

from __future__ import annotations

import logging
import shutil

import beets
from beets import plugins
from beets.library import Library
from beets.ui import _open_library

_library: Library | None = None
_log = logging.getLogger(__name__)


def bootstrap() -> Library:
    """Load plugins, open the library, and return the Library instance.

    This follows the CLI bootstrap in ``beets/ui/__init__.py::_setup``.
    ``_open_library`` is private; isolating it here keeps the workaround in one
    place.
    """
    global _library
    if _library is not None:
        return _library

    beets.config.read()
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

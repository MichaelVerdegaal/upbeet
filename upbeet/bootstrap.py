"""Bootstrap the beets process-global singletons once per process."""

from __future__ import annotations

from beets import plugins
from beets.ui import _open_library
from beets.util import config as beets_config

_library: object | None = None


def bootstrap() -> object:
    """Load plugins, open the library, and return the Library instance.

    This follows the CLI bootstrap in ``beets/ui/__init__.py::_setup``.
    ``_open_library`` is private; isolating it here keeps the workaround in one
    place.
    """
    global _library
    if _library is None:
        plugins.load_plugins()
        _library = _open_library(beets_config)
        plugins.send("library_opened", lib=_library)
    return _library


def library() -> object:
    """Return the bootstrapped library, raising if ``bootstrap`` was not called."""
    if _library is None:
        raise RuntimeError("Library not bootstrapped. Call bootstrap() first.")
    return _library

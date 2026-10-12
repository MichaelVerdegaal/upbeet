"""Snapshot and restore beets import config between sessions.

beets' importer reads ``config["import"]`` globally while it runs, so there is no
per-session config to hand it. These values are written for the length of one
session, from the importer thread only (see ``ImportRunner``); the session adds
``set_fields`` as the user answers, and ``import_config`` puts it back.
"""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager

import beets

_SNAPSHOT_KEYS = ("singletons", "autotag", "set_fields", "copy", "move")


@contextmanager
def import_config(
    *,
    singletons: bool = True,
    autotag: bool = False,
    copy: bool = False,
    move: bool = True,
) -> Generator[None]:
    """Temporarily override the ``config["import"]`` values for one session.

    ``set_fields`` is snapshotted and cleared too: the session writes the
    current Genres into it as the user answers, and it must not outlive the run.

    Args:
        singletons: Import files as singletons, not as albums.
        autotag: Look up candidates via autotaggers.
        copy: Copy imported files into the library.
        move: Move imported files into the library.
    """
    import_cfg = beets.config["import"]
    original = {key: import_cfg[key].get() for key in _SNAPSHOT_KEYS}

    import_cfg["singletons"] = singletons
    import_cfg["autotag"] = autotag
    import_cfg["set_fields"] = {}
    import_cfg["copy"] = copy
    import_cfg["move"] = move

    try:
        yield
    finally:
        for key, value in original.items():
            import_cfg[key] = value

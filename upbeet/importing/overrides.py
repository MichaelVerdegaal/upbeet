"""Snapshot and restore beets import config between sessions."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

import beets

_SNAPSHOT_KEYS = ("singletons", "autotag", "set_fields", "copy", "move")


@contextmanager
def import_config(
    *,
    singletons: bool = True,
    autotag: bool = False,
    set_fields: dict[str, Any] | None = None,
    copy: bool = False,
    move: bool = True,
) -> Generator[None]:
    """Temporarily override the ``config["import"]`` values for one session.

    Args:
        singletons: Import files as singletons.
        autotag: Look up candidates via autotaggers.
        set_fields: Fields to set on every imported item.
        copy: Copy imported files into the library.
        move: Move imported files into the library.
    """
    import_cfg = beets.config["import"]
    original = {key: import_cfg[key].get() for key in _SNAPSHOT_KEYS}

    import_cfg["singletons"] = singletons
    import_cfg["autotag"] = autotag
    import_cfg["set_fields"] = set_fields or {}
    import_cfg["copy"] = copy
    import_cfg["move"] = move

    try:
        yield
    finally:
        for key, value in original.items():
            import_cfg[key] = value

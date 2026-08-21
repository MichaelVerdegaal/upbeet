"""Lifecycle helpers for starting and reattaching to import sessions."""

from __future__ import annotations

import queue
import threading
from pathlib import Path
from typing import Any

from beets.library import Library

from .overrides import import_config
from .session import ABORT, UpbeetImportSession

_current: UpbeetImportSession | None = None
_current_lock = threading.Lock()


def _run_and_clear(session: UpbeetImportSession) -> None:
    """Run the session and clear the module-level reference on completion."""
    try:
        session.run()
    finally:
        clear_session()


def start_import(
    lib: Library,
    paths: list[Path],
    *,
    autotag: bool = False,
    genre: str = "",
    genres: str = "",
) -> UpbeetImportSession:
    """Start a new import session in a background thread.

    Args:
        lib: Bootstrapped beets Library.
        paths: Folders or files to import.
        autotag: Look up candidates via autotaggers.
        genre: Flexible attribute value to set on imported items.
        genres: Multi-valued genres to set on imported items.

    Returns:
        The session instance, which carries the UI/importer queues.
    """
    global _current
    with _current_lock:
        if _current is not None:
            raise RuntimeError("An import session is already running.")

        to_ui: queue.Queue[Any] = queue.Queue()
        from_ui: queue.Queue[Any] = queue.Queue()
        session = UpbeetImportSession(lib, paths, to_ui, from_ui)
        _current = session

        set_fields: dict[str, str] = {}
        if genre:
            set_fields["genre"] = genre
        if genres:
            set_fields["genres"] = genres

        # Apply config overrides in the importer thread so the global state is
        # mutated only while the session runs.
        thread = threading.Thread(
            target=_run_with_overrides,
            args=(session, autotag, set_fields),
            daemon=True,
        )
        thread.start()
        return session


def _run_with_overrides(
    session: UpbeetImportSession,
    autotag: bool,
    set_fields: dict[str, str],
) -> None:
    """Run the session with temporary import config overrides."""
    with import_config(singletons=True, autotag=autotag, set_fields=set_fields):
        _run_and_clear(session)


def current_session() -> UpbeetImportSession | None:
    """Return the running session, or None if no session is active."""
    with _current_lock:
        return _current


def abort_current_session() -> None:
    """Unwind the running session, if any.

    Safe to call when no session is active or when the importer is not waiting
    on a decision: the sentinel is consumed by the next decision it reaches.
    """
    session = current_session()
    if session is not None:
        session.from_ui.put(ABORT)


def clear_session() -> None:
    """Clear the module-level session reference after it ends."""
    global _current
    with _current_lock:
        _current = None

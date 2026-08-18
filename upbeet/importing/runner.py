"""Lifecycle helpers for starting and reattaching to import sessions."""

from __future__ import annotations

import queue
import threading
from pathlib import Path
from typing import Any

from upbeet.importing.session import UpbeetImportSession

_current: UpbeetImportSession | None = None
_current_lock = threading.Lock()


def _run_and_clear(session: UpbeetImportSession) -> None:
    """Run the session and clear the module-level reference on completion."""
    try:
        session.run()
    finally:
        clear_session()


def start_import(
    lib: Any,
    paths: list[Path],
) -> UpbeetImportSession:
    """Start a new import session in a background thread.

    Args:
        lib: Bootstrapped beets Library.
        paths: Folders or files to import.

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

        thread = threading.Thread(target=_run_and_clear, args=(session,), daemon=True)
        thread.start()
        return session


def current_session() -> UpbeetImportSession | None:
    """Return the running session, or None if no session is active."""
    with _current_lock:
        return _current


def clear_session() -> None:
    """Clear the module-level session reference after it ends."""
    global _current
    with _current_lock:
        _current = None

"""Lifecycle of the one import session Upbeet allows at a time."""

from __future__ import annotations

import queue
import threading
from pathlib import Path

from beets.library import Library
from loguru import logger

from .messages import ABORT, FromUi, ToUi
from .overrides import import_config
from .session import UpbeetImportSession


class ImportRunner:
    """Starts, tracks, and aborts import sessions on a background thread.

    beets' importer reads its config globally while it runs, so only one session
    can exist at a time; ``start`` refuses a second one. The config overrides
    are applied inside the importer thread, never from the UI thread.
    """

    def __init__(self, lib: Library) -> None:
        self._lib = lib
        self._current: UpbeetImportSession | None = None
        self._lock = threading.Lock()

    @property
    def current(self) -> UpbeetImportSession | None:
        """The running session, or None if no session is active."""
        with self._lock:
            return self._current

    def start(
        self,
        paths: list[Path],
        *,
        singletons: bool = True,
        autotag: bool = False,
        genres: str = "",
    ) -> UpbeetImportSession:
        """Start a new import session in a background thread.

        Args:
            paths: Folders or files to import.
            singletons: Import every file on its own, not grouped as albums.
            autotag: Look up candidates via autotaggers.
            genres: Multi-valued genres to set on imported items.

        Returns:
            The session instance, which carries the UI/importer queues.

        Raises:
            RuntimeError: If a session is already running.
        """
        with self._lock:
            if self._current is not None:
                raise RuntimeError("An import session is already running.")

            logger.info(
                "Starting import: paths={}, singletons={}, autotag={}, genres={!r}",
                [str(p) for p in paths],
                singletons,
                autotag,
                genres,
            )

            to_ui: queue.Queue[ToUi] = queue.Queue()
            from_ui: queue.Queue[FromUi] = queue.Queue()
            session = UpbeetImportSession(self._lib, paths, to_ui, from_ui, genres)
            self._current = session

            thread = threading.Thread(
                target=self._run,
                args=(session, singletons, autotag),
                daemon=True,
            )
            try:
                thread.start()
            except RuntimeError:
                # _run is what releases the session, so without a thread to run
                # it every later import would report one already running.
                self._current = None
                raise
            return session

    def _run(
        self, session: UpbeetImportSession, singletons: bool, autotag: bool
    ) -> None:
        """Run the session under temporary config overrides, then release it.

        The reference is dropped after the overrides are restored, so the next
        session cannot install its own while this one is unwinding.
        """
        logger.info(
            "Import thread started (singletons={}, autotag={})", singletons, autotag
        )
        try:
            with import_config(singletons=singletons, autotag=autotag):
                session.run()
        finally:
            logger.info("Import thread finished")
            with self._lock:
                self._current = None

    def abort(self) -> None:
        """Unwind the running session, if any.

        Safe to call when no session is active or when the importer is not
        waiting on a decision: the sentinel is consumed by the next decision it
        reaches.
        """
        session = self.current
        if session is not None:
            logger.info("Aborting the running import session")
            session.from_ui.put(ABORT)

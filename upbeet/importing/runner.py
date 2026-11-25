"""Lifecycle of the one import session Upbeet allows at a time."""

from __future__ import annotations

import threading
from pathlib import Path

from beets.library import Library
from loguru import logger

from .overrides import import_config
from .session import UpbeetImportSession


class ImportRunner:
    """Starts import sessions on a background thread and keeps the latest one.

    beets' importer reads its config globally while it runs, so only one session
    can exist at a time; ``start`` refuses a second one. The config overrides
    are applied inside the importer thread, never from the UI thread.

    Attributes:
        session: The running session, or the last one that ran, or None.
    """

    def __init__(self, lib: Library) -> None:
        self._lib = lib
        self.session: UpbeetImportSession | None = None

    def start(
        self,
        paths: list[Path],
        *,
        singletons: bool = True,
        autotag: bool = False,
        auto_apply: bool = False,
        genres: str = "",
    ) -> UpbeetImportSession:
        """Start a new import session in a background thread.

        Call it from one thread only (the UI's event loop).

        Args:
            paths: Folders or files to import.
            singletons: Import every file on its own, not grouped as albums.
            autotag: Look up candidates via autotaggers.
            auto_apply: Apply matches beets rates strong without asking.
            genres: Multi-valued genres to set on imported items.

        Raises:
            RuntimeError: If a session is already running.
        """
        if self.session is not None and not self.session.finished:
            raise RuntimeError("An import session is already running.")

        logger.info(
            "Starting import: paths={}, singletons={}, autotag={}, auto_apply={}, "
            "genres={!r}",
            [str(p) for p in paths],
            singletons,
            autotag,
            auto_apply,
            genres,
        )
        session = UpbeetImportSession(self._lib, paths, genres, auto_apply=auto_apply)
        threading.Thread(
            target=self._run, args=(session, singletons, autotag), daemon=True
        ).start()
        self.session = session
        return session

    def _run(
        self, session: UpbeetImportSession, singletons: bool, autotag: bool
    ) -> None:
        """Run the session under temporary config overrides.

        ``finished`` is set after the overrides are restored, so the next
        session cannot install its own while this one is unwinding.
        """
        try:
            with import_config(singletons=singletons, autotag=autotag):
                session.run()
        finally:
            logger.info("Import finished: {} of {}", session.tagged, session.total)
            session.finished = True

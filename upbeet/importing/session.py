"""ImportSession subclass that bridges the blocking importer to the UI."""

from __future__ import annotations

import queue
from pathlib import Path
from typing import Any

from beets import importer
from beets.library import Library
from beets.util import bytestring_path
from loguru import logger

ABORT = object()
"""Sentinel put on ``from_ui`` to unwind a session waiting on a decision."""


class UpbeetImportSession(importer.ImportSession):
    """Bridge between beets' blocking ImportSession and NiceGUI's event loop.

    The importer calls ``choose_item`` from a worker thread. We push the task
    onto ``to_ui`` and block on ``from_ui`` until the user makes a choice.
    """

    def __init__(
        self,
        lib: Library,
        paths: list[Path],
        to_ui: queue.Queue[Any],
        from_ui: queue.Queue[Any],
    ) -> None:
        super().__init__(
            lib=lib,
            paths=[bytestring_path(p) for p in paths],
            query=None,
            loghandler=None,
        )
        self.to_ui = to_ui
        self.from_ui = from_ui

    def _wait_for_choice(self) -> Any:
        """Block until the UI answers, translating ``ABORT`` into an unwind."""
        choice = self.from_ui.get()
        if choice is ABORT:
            logger.info("Import aborted while waiting for a choice")
            raise importer.ImportAbortError
        logger.debug("Received choice from UI: {}", choice)
        return choice

    def choose_item(self, task: importer.SingletonImportTask) -> Any:
        logger.info(
            "Awaiting choice for {} - {} ({} candidates)",
            task.item.artist,
            task.item.title,
            len(task.candidates),
        )
        self.to_ui.put(task)
        logger.debug(
            "Queued task on to_ui (qsize={}); blocking for a choice",
            self.to_ui.qsize(),
        )
        return self._wait_for_choice()

    def choose_match(self, task: importer.ImportTask) -> Any:
        # Singleton-only pipeline; this should not be reached.
        logger.warning("choose_match reached in a singleton-only pipeline")
        self.to_ui.put(task)
        return self._wait_for_choice()

    def get_duplicate_action(
        self,
        task: importer.ImportTask,
        found_duplicates: list[Any],
    ) -> Any:
        logger.info("Duplicate detected for {} - {}", task.item.artist, task.item.title)
        self.to_ui.put(("duplicate", task))
        return self._wait_for_choice()

    def should_resume(self, path: Any) -> bool:
        return False

    def run(self) -> None:
        """Run the session, reporting failure then completion on ``to_ui``.

        beets swallows ``ImportAbortError`` inside its own ``run``, so an abort
        arrives at the UI as an ordinary completion.
        """
        logger.info("Import session run() started")
        try:
            super().run()
        except Exception as exc:  # noqa: BLE001 - surfaced to the browser
            logger.exception("Import session failed")
            self.to_ui.put(exc)
        else:
            logger.info("Import session run() finished")
        finally:
            self.to_ui.put(None)

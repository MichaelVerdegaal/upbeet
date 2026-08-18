"""ImportSession subclass that bridges the blocking importer to the UI."""

from __future__ import annotations

import queue
from pathlib import Path
from typing import Any

from beets import importer
from beets.util import bytestring_path


class UpbeetImportSession(importer.ImportSession):
    """Bridge between beets' blocking ImportSession and NiceGUI's event loop.

    The importer calls ``choose_item`` from a worker thread. We push the task
    onto ``to_ui`` and block on ``from_ui`` until the user makes a choice.
    """

    def __init__(
        self,
        lib: Any,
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

    def choose_item(self, task: importer.SingletonImportTask) -> Any:
        self.to_ui.put(task)
        return self.from_ui.get()

    def choose_match(self, task: importer.ImportTask) -> Any:
        # Singleton-only pipeline; this should not be reached.
        self.to_ui.put(task)
        return self.from_ui.get()

    def get_duplicate_action(self, task: importer.ImportTask) -> Any:
        self.to_ui.put(("duplicate", task))
        return self.from_ui.get()

    def should_resume(self, path: Any) -> bool:
        return False

    def run(self) -> None:
        """Run the session and signal completion on ``to_ui``."""
        try:
            super().run()
        finally:
            self.to_ui.put(None)

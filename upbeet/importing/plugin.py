"""The beets plugin through which Upbeet follows its own import sessions."""

from __future__ import annotations

import os
from pathlib import Path

import beets
from beets import importer
from beets.plugins import BeetsPlugin

from .session import UpbeetImportSession


def _write_genres(session: importer.ImportSession, task: importer.ImportTask) -> None:
    """Write the files of an as-is task when the session carries Genres.

    beets writes tags only for an applied match or a retag, so an as-is task,
    whether answered at a prompt or run with Autotag off, would otherwise end
    with the Genres in the library database and nowhere else.
    """
    if not isinstance(session, UpbeetImportSession) or not session.genres.strip():
        return
    if task.skip or task.choice_flag is not importer.Action.ASIS:
        return
    if not beets.config["import"]["write"].get(bool):
        return
    for item in task.imported_items():
        item.try_write()


def _record_destinations(
    session: importer.ImportSession, task: importer.ImportTask
) -> None:
    """Note where beets put each file of a task, for the page to show."""
    if not isinstance(session, UpbeetImportSession) or task.skip:
        return
    library_dir = Path(os.fsdecode(session.lib.directory))
    for item in task.imported_items():
        path = Path(os.fsdecode(item.path))
        if path.is_relative_to(library_dir):
            path = path.relative_to(library_dir)
        session.imported.append(str(path))


class UpbeetPlugin(BeetsPlugin):
    """Listens for the files of each import task once beets has placed them."""

    def __init__(self) -> None:
        super().__init__()
        self.register_listener("import_task_files", _write_genres)
        self.register_listener("import_task_files", _record_destinations)

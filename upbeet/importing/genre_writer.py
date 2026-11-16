"""Write Genres to the file tags of as-is imports."""

from __future__ import annotations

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


class GenreWriterPlugin(BeetsPlugin):
    """Registers the listener that makes Genres reach the files."""

    def __init__(self) -> None:
        super().__init__()
        self.register_listener("import_task_files", _write_genres)

"""ImportSession subclass that bridges the blocking importer to the UI."""

from __future__ import annotations

import os
import queue
from pathlib import Path

import beets
import mediafile
from beets import importer
from beets.autotag import AlbumMatch, TrackMatch
from beets.importer.tasks import albums_in_dir
from beets.library import Library
from beets.util import bytestring_path, displayable_path
from loguru import logger

from .messages import (
    Abort,
    ChoicePrompt,
    Decision,
    DuplicatePrompt,
    Failed,
    Finished,
    FromUi,
    ToUi,
)

# Suffixes beets can import, used to size the progress counter up front.
_AUDIO_SUFFIXES = frozenset(f".{ext}" for ext in mediafile.TYPES)


def _count_audio_files(paths: list[Path]) -> int:
    """Estimate the importable audio files under ``paths``.

    The walk is beets' own ``albums_in_dir``, so the ``ignore`` patterns,
    ``ignore_hidden`` and multi-disc grouping match what the importer will see.
    It is only a total for the progress counter, so a missing path or an
    unreadable folder counts as zero rather than raising.
    """
    total = 0
    for path in paths:
        if path.is_file():
            total += path.suffix.lower() in _AUDIO_SUFFIXES
        elif path.is_dir():
            for _, files in albums_in_dir(bytestring_path(path)):
                total += sum(
                    Path(os.fsdecode(file)).suffix.lower() in _AUDIO_SUFFIXES
                    for file in files
                )
    return total


class UpbeetImportSession(importer.ImportSession):
    """Bridge between beets' blocking ImportSession and NiceGUI's event loop.

    The importer calls ``choose_item`` or ``choose_match`` from a worker thread.
    We push the task onto ``to_ui`` and block on ``from_ui`` until the user
    makes a choice.
    """

    def __init__(
        self,
        lib: Library,
        paths: list[Path],
        to_ui: queue.Queue[ToUi],
        from_ui: queue.Queue[FromUi],
        genres: str = "",
    ) -> None:
        super().__init__(
            lib=lib,
            paths=[bytestring_path(p) for p in paths],
            query=None,
            loghandler=None,
        )
        self.to_ui = to_ui
        self.from_ui = from_ui
        self.genres = genres
        self._applied_genres: str | None = None
        # Progress counters read by the UI poll loop. ``total`` is the files
        # found up front; ``tagged`` counts the tracks resolved so far.
        self.total = _count_audio_files(paths)
        self.tagged = 0

    def _set_genres(self, genres: str) -> None:
        """Make ``genres`` the value beets writes onto items it imports next.

        beets reads ``set_fields`` in the same stage that called the choice
        method, right after it returns, so setting it while the answer is
        handled applies it to exactly that task and the ones after it.
        """
        self.genres = genres
        # Every assignment to the config adds a source to it that is never
        # removed, so only write when the value changed.
        if genres == self._applied_genres:
            return
        self._applied_genres = genres
        beets.config["import"]["set_fields"] = (
            {"genres": genres} if genres.strip() else {}
        )

    def _writes_tags(self, choice: object) -> object:
        """Turn an as-is choice into one that also writes the genres to the file.

        beets writes tags only for an applied match or a retag, so an as-is
        import would keep the genres in the library database alone.
        """
        if choice is importer.Action.ASIS and self.genres.strip():
            return importer.Action.RETAG
        return choice

    def _wait_for_choice(self) -> Decision:
        """Block until the UI answers, translating ``ABORT`` into an unwind."""
        reply = self.from_ui.get()
        if isinstance(reply, Abort):
            logger.info("Import aborted while waiting for a choice")
            raise importer.ImportAbortError
        logger.debug("Received choice from UI: {}", reply.choice)
        self._set_genres(reply.genres)
        return reply

    def choose_item(
        self, task: importer.SingletonImportTask
    ) -> TrackMatch | importer.Action:
        logger.info(
            "Awaiting choice for {} - {} ({} candidates)",
            task.item.artist,
            task.item.title,
            len(task.candidates or []),
        )
        self.to_ui.put(ChoicePrompt(task))
        choice = self._wait_for_choice().choice
        # Reached only when the reply is not ABORT (that raises), so every
        # resolved track counts once, whether imported, edited, or skipped.
        self.tagged += 1
        return self._writes_tags(choice)

    def choose_match(self, task: importer.ImportTask) -> AlbumMatch | importer.Action:
        logger.info(
            "Awaiting choice for album {} - {} ({} tracks, {} candidates)",
            task.cur_artist,
            task.cur_album,
            len(task.items),
            len(task.candidates or []),
        )
        self.to_ui.put(ChoicePrompt(task))
        choice = self._wait_for_choice().choice
        # "Import as tracks" re-queues every file as a singleton, which count
        # themselves as they are answered.
        if choice is not importer.Action.TRACKS:
            self.tagged += len(task.items)
        return self._writes_tags(choice)

    def get_duplicate_action(
        self,
        task: importer.ImportTask,
        found_duplicates: list[object],
    ) -> importer.DuplicateAction:
        logger.info("Duplicate detected for {}", displayable_path(task.paths))
        self.to_ui.put(DuplicatePrompt(task))
        action = self._wait_for_choice().choice
        if action is importer.DuplicateAction.MERGE:
            # beets re-queues the new files together with the library's copies
            # as one task, which choose_match counts from scratch.
            self.tagged -= len(task.items)
            self.total += len(task.duplicate_items(self.lib))
        return action

    def should_resume(self, path: object) -> bool:
        return False

    def run(self) -> None:
        """Run the session, reporting failure then completion on ``to_ui``.

        beets swallows ``ImportAbortError`` inside its own ``run``, so an abort
        arrives at the UI as an ordinary completion.
        """
        logger.info("Import session run() started")
        self._set_genres(self.genres)
        try:
            super().run()
        except Exception as exc:  # noqa: BLE001 - surfaced to the browser
            logger.exception("Import session failed")
            self.to_ui.put(Failed(exc))
        else:
            logger.info("Import session run() finished")
        finally:
            self.to_ui.put(Finished())

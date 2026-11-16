"""ImportSession subclass that bridges the blocking importer to the UI."""

from __future__ import annotations

import os
import queue
import threading
from pathlib import Path

import beets
import mediafile
from beets import importer
from beets.autotag import AlbumMatch, TrackMatch
from beets.importer.tasks import albums_in_dir
from beets.library import Library
from beets.util import bytestring_path, displayable_path
from loguru import logger

from .messages import Choice, ChoicePrompt, Decision, DuplicatePrompt, Prompt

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

    The importer calls ``choose_item``, ``choose_match`` or
    ``get_duplicate_action`` from a worker thread. Each one publishes what it
    asks as ``prompt`` and blocks until ``answer`` or ``abort`` is called. The
    session's state is plain attributes, so every open page can render the
    same prompt, and a page that loads mid-import picks it up.

    Attributes:
        prompt: What the importer is waiting on, or None while it works.
        total: Audio files found up front, for the progress counter.
        tagged: Tracks resolved so far, whether imported or skipped.
        error: What ended the session, if it failed.
        aborted: Whether the user stopped the session.
        finished: Set by the runner once the session is over, however it ended.
    """

    def __init__(self, lib: Library, paths: list[Path], genres: str = "") -> None:
        super().__init__(
            lib=lib,
            paths=[bytestring_path(p) for p in paths],
            query=None,
            loghandler=None,
        )
        self.genres = genres
        self._applied_genres: str | None = None
        self.prompt: Prompt | None = None
        self.total = _count_audio_files(paths)
        self.tagged = 0
        self.error: Exception | None = None
        self.aborted = False
        self.finished = False
        # A Decision answers the prompt; None unwinds the session.
        self._replies: queue.Queue[Decision | None] = queue.Queue()
        self._lock = threading.Lock()

    def answer(self, prompt: Prompt, choice: Choice, genres: str) -> bool:
        """Answer ``prompt``; False if the importer is not waiting on it.

        Two pages can show the same prompt, and only the first answer counts.
        """
        with self._lock:
            if self.prompt is not prompt:
                return False
            self.prompt = None
        logger.info("Import choice: {}", choice)
        self._replies.put(Decision(choice, genres))
        return True

    def abort(self) -> None:
        """Unwind the session at the prompt it is on, or at the next one."""
        logger.info("Import abort requested")
        self._replies.put(None)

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

    def _ask(self, prompt: Prompt) -> Choice:
        """Publish ``prompt`` and block until it is answered or the session aborted."""
        self.prompt = prompt
        reply = self._replies.get()
        self.prompt = None
        if reply is None:
            self.aborted = True
            raise importer.ImportAbortError
        self._set_genres(reply.genres)
        return reply.choice

    def choose_item(
        self, task: importer.SingletonImportTask
    ) -> TrackMatch | importer.Action:
        logger.info(
            "Awaiting choice for {} - {} ({} candidates)",
            task.item.artist,
            task.item.title,
            len(task.candidates or []),
        )
        choice = self._ask(ChoicePrompt(task))
        self.tagged += 1
        return choice

    def choose_match(self, task: importer.ImportTask) -> AlbumMatch | importer.Action:
        logger.info(
            "Awaiting choice for album {} - {} ({} tracks, {} candidates)",
            task.cur_artist,
            task.cur_album,
            len(task.items),
            len(task.candidates or []),
        )
        choice = self._ask(ChoicePrompt(task))
        # "Import as tracks" re-queues every file as a singleton, which count
        # themselves as they are answered.
        if choice is not importer.Action.TRACKS:
            self.tagged += len(task.items)
        return choice

    def get_duplicate_action(
        self,
        task: importer.ImportTask,
        found_duplicates: list[object],
    ) -> importer.DuplicateAction:
        logger.info("Duplicate detected for {}", displayable_path(task.paths))
        action = self._ask(DuplicatePrompt(task))
        if action is importer.DuplicateAction.MERGE:
            # beets re-queues the new files together with the library's copies
            # as one task, which choose_match counts from scratch.
            self.tagged -= len(task.items)
            self.total += len(task.duplicate_items(self.lib))
        return action

    def should_resume(self, path: object) -> bool:
        return False

    def run(self) -> None:
        """Run the session, keeping a failure as ``error`` instead of raising.

        beets swallows ``ImportAbortError`` inside its own ``run``, so an abort
        ends here as an ordinary return with ``aborted`` set.
        """
        self._set_genres(self.genres)
        try:
            super().run()
        except Exception as exc:  # noqa: BLE001 - surfaced to the browser
            logger.exception("Import session failed")
            self.error = exc

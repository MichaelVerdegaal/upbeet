"""ImportSession subclass that bridges the blocking importer to the UI."""

from __future__ import annotations

import queue
import threading
from pathlib import Path

import beets
from beets import importer
from beets.autotag import AlbumMatch, Recommendation, TrackMatch
from beets.library import Library
from beets.util import bytestring_path, displayable_path
from loguru import logger

from ..folders import count_audio_files
from .messages import Choice, ChoicePrompt, Decision, DuplicatePrompt, Prompt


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
        auto_applied: How many of those went in on a strong match, unasked.
        imported: Where each imported file ended up, relative to the library
            directory, oldest first.
        error: What ended the session, if it failed.
        aborted: Whether the user stopped the session.
        finished: Set by the runner once the session is over, however it ended.
    """

    def __init__(
        self,
        lib: Library,
        paths: list[Path],
        genres: str = "",
        *,
        auto_apply: bool = False,
    ) -> None:
        super().__init__(
            lib=lib,
            paths=[bytestring_path(p) for p in paths],
            query=None,
            loghandler=None,
        )
        self.genres = genres
        self._applied_genres: str | None = None
        self.prompt: Prompt | None = None
        self.total = count_audio_files(paths)
        self.tagged = 0
        self._auto_apply = auto_apply
        self.auto_applied = 0
        self.imported: list[str] = []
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

    def _strong_match(
        self, task: importer.ImportTask, tracks: int
    ) -> TrackMatch | AlbumMatch | None:
        """The best candidate, if beets rates it strong and auto-apply is on.

        This is the rule of ``beet import`` without ``--timid``: a strong
        recommendation is applied without asking. beets computes the rating
        from ``match.strong_rec_thresh`` and friends; nothing is judged here.
        """
        if not (self._auto_apply and task.candidates):
            return None
        if task.rec is not Recommendation.strong:
            return None
        self.tagged += tracks
        self.auto_applied += tracks
        return task.candidates[0]

    def choose_item(
        self, task: importer.SingletonImportTask
    ) -> TrackMatch | importer.Action:
        if match := self._strong_match(task, 1):
            return match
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
        if match := self._strong_match(task, len(task.items)):
            return match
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

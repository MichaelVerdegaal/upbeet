"""What the importer thread and the UI say to each other.

``ToUi`` goes from the importer thread to the UI's poll loop, ``FromUi`` goes
back. Both are plain data, so a new kind of message shows up as a new class here
and as a ``match`` case the type checker can see is missing.
"""

from __future__ import annotations

from dataclasses import dataclass

from beets import importer
from beets.autotag import AlbumMatch, TrackMatch


@dataclass(frozen=True)
class ChoicePrompt:
    """A task waiting on the user to pick a match or an action."""

    task: importer.ImportTask


@dataclass(frozen=True)
class DuplicatePrompt:
    """A task that matches something already in the library."""

    task: importer.ImportTask


@dataclass(frozen=True)
class Failed:
    """The session raised; ``Finished`` still follows."""

    error: Exception


@dataclass(frozen=True)
class Finished:
    """The session is over, whether it completed, failed, or was aborted."""


ToUi = ChoicePrompt | DuplicatePrompt | Failed | Finished


@dataclass(frozen=True)
class Decision:
    """The user's answer to a prompt.

    ``genres`` is the Genres field as it reads when the user answers, so a
    correction made mid-run applies from that track on.
    """

    choice: TrackMatch | AlbumMatch | importer.Action | importer.DuplicateAction
    genres: str = ""


@dataclass(frozen=True)
class Abort:
    """Unwinds a session that is waiting on a decision."""


ABORT = Abort()

FromUi = Decision | Abort

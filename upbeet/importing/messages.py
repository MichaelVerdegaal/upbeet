"""What the importer thread asks the UI, and what the UI answers."""

from __future__ import annotations

from dataclasses import dataclass

from beets import importer
from beets.autotag import AlbumMatch, TrackMatch

Choice = TrackMatch | AlbumMatch | importer.Action | importer.DuplicateAction


# Prompts compare by identity: the UI answers the prompt it rendered, and the
# session only accepts an answer to the one it is waiting on.
@dataclass(frozen=True, eq=False)
class ChoicePrompt:
    """A task waiting on the user to pick a match or an action."""

    task: importer.ImportTask


@dataclass(frozen=True, eq=False)
class DuplicatePrompt:
    """A task that matches something already in the library."""

    task: importer.ImportTask


Prompt = ChoicePrompt | DuplicatePrompt


@dataclass(frozen=True)
class Decision:
    """The user's answer to a prompt.

    ``genres`` is the Genres field as it reads when the user answers, so a
    correction made mid-run applies from that track on.
    """

    choice: Choice
    genres: str = ""

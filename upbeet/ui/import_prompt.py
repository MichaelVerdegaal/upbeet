"""The prompts the import view shows while the importer waits for an answer.

Each render function fills a container with one prompt and reports the user's
choice through ``answer``. The view turns that into a reply for the importer
thread, so nothing here touches a queue.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from beets import importer
from beets.autotag import AlbumMatch, Distance, TrackMatch
from beets.library import Item
from nicegui import ui

from ..importing.messages import ABORT, Abort
from ..items import apply_edits
from ..services import Services
from .item_editor import build_editor_form, changed_values

Choice = TrackMatch | AlbumMatch | importer.Action | importer.DuplicateAction | Abort
Answer = Callable[[Choice], None]

# The import editors show only the multi-valued name fields; the display names
# follow from them (see ``apply_edits``), so the user tags each track once.
_TRACK_EDIT_FIELDS = ("title", "artists", "albumartists", "album", "year")
_ALBUM_EDIT_FIELDS = ("albumartists", "album", "year")

# ASK is the "prompt the user" default, not a resolution: beets has no handler
# for it, so choosing it would silently mean "keep all". Its own CLI drops it
# the same way, via DuplicateAction.strict_options().
_DUPLICATE_ACTIONS = tuple(
    action
    for action in importer.DuplicateAction
    if action is not importer.DuplicateAction.ASK
)


def describe_task(task: importer.ImportTask) -> str:
    """A one-line name for what the importer is asking about."""
    if isinstance(task, importer.SingletonImportTask):
        return f"{task.item.artist} - {task.item.title}"
    artist, album = _album_names(task)
    return f"{artist} - {album} ({len(task.items)} tracks)"


def _album_names(task: importer.ImportTask) -> tuple[str, str]:
    """The artist and album a folder goes by.

    beets fills ``cur_artist`` and ``cur_album`` in when it looks candidates
    up, which an import without Autotag never does, so fall back to the tags of
    the first file.
    """
    first = task.items[0]
    artist = task.cur_artist or first.albumartist or first.artist
    return artist or "", task.cur_album or first.album or ""


def _format_distance(distance: Distance) -> str:
    penalties = "; ".join(f"{key}: {value:.2f}" for key, value in distance.items())
    return penalties or "No penalties"


def _render_header(title: str, answer: Answer) -> None:
    """The prompt's title, with the way out of the whole session beside it."""
    with ui.row().classes("w-full items-center justify-between no-wrap"):
        ui.label(title).classes("text-h6")
        stop = ui.button(
            "Stop import", on_click=lambda: answer(ABORT), color="negative"
        )
        stop.props("flat")
        stop.tooltip("Stop the whole import session now.")


def _render_track_candidate(candidate: TrackMatch, index: int, answer: Answer) -> None:
    info = candidate.info
    with ui.card().classes("w-full"):
        ui.label(f"Candidate {index + 1}: {info.artist} - {info.title}").classes(
            "text-subtitle1"
        )
        ui.label(f"Album: {info.album or ''}")
        ui.label(f"Distance: {candidate.distance.distance:.3f}")
        ui.label(_format_distance(candidate.distance)).classes("text-caption")
        ui.button("Apply", on_click=lambda: answer(candidate))


def _render_album_candidate(candidate: AlbumMatch, index: int, answer: Answer) -> None:
    info = candidate.info
    with ui.card().classes("w-full"):
        ui.label(f"Candidate {index + 1}: {info.artist} - {info.album}").classes(
            "text-subtitle1"
        )
        year = f" ({info.year})" if info.year else ""
        ui.label(f"{len(info.tracks)} tracks{year}")
        ui.label(f"Distance: {candidate.distance.distance:.3f}")
        ui.label(_format_distance(candidate.distance)).classes("text-caption")
        if candidate.extra_items:
            ui.label(
                f"{len(candidate.extra_items)} of your files have no matching track."
            ).classes("text-caption")
        if candidate.extra_tracks:
            ui.label(
                f"{len(candidate.extra_tracks)} tracks of this album are missing "
                "from your files."
            ).classes("text-caption")
        ui.button("Apply", on_click=lambda: answer(candidate))


def _render_edit_panel(
    services: Services,
    items: list[Item],
    fields: tuple[str, ...],
    display_names: tuple[str, ...],
    caption: str,
    open_by_default: bool,
    answer: Answer,
) -> None:
    """Edit tags by hand, then import with them.

    Editing the fields yourself, then importing as-is, is the way out when
    autotag has nothing to offer. Open by default in that case, since the only
    other options are import-untouched or skip-and-fix-later. The worker is
    parked on its reply queue, so mutating the items here is safe: the queue
    hand-off publishes the edits before the importer reads them back.
    """
    with ui.expansion("Edit tags yourself", icon="edit", value=open_by_default).classes(
        "w-full"
    ):
        ui.label(caption).classes("text-caption")
        inputs = build_editor_form(
            services.suggestions, items[0], fields, display_names
        )

        def import_with_edits() -> None:
            # Judged against the first item the form was filled from, so
            # tracks that differ from each other keep their own values for
            # every field left alone.
            changes = changed_values(inputs, items[0])
            for item in items:
                apply_edits(item, changes)
            # RETAG is "keep what is there but record these tags": unlike ASIS
            # it writes the edited tags into the file.
            answer(importer.Action.RETAG)

        ui.button("Import with edits", on_click=import_with_edits)


def render_track_prompt(
    container: ui.element,
    services: Services,
    task: importer.SingletonImportTask,
    answer: Answer,
) -> None:
    """Show one file with its candidates, an edit form, and the plain actions."""
    container.clear()
    with container:
        item = task.item
        _render_header("Current file", answer)
        ui.label(f"{item.artist} - {item.title}")
        ui.label(f"Album: {item.album or ''}").classes("text-caption")
        ui.label(Path(os.fsdecode(item.path)).name).classes("text-caption")

        ui.label("Candidates").classes("text-subtitle1")
        if task.candidates:
            for index, candidate in enumerate(task.candidates):
                _render_track_candidate(candidate, index, answer)
        else:
            ui.label("No candidates")

        _render_edit_panel(
            services,
            [item],
            _TRACK_EDIT_FIELDS,
            ("artist", "albumartist"),
            "Set the tags yourself, then import with your values. The display "
            "names are filled in from Artists and Album artists.",
            not task.candidates,
            answer,
        )

        with ui.row().classes("q-gutter-sm"):
            asis = ui.button(
                "Import as-is", on_click=lambda: answer(importer.Action.ASIS)
            )
            asis.props("outline")
            asis.tooltip(
                "Add the file with its current tags. Genres, if filled in, are "
                "added to them."
            )
            skip = ui.button(
                "Skip", on_click=lambda: answer(importer.Action.SKIP), color="grey"
            )
            skip.props("flat")
            skip.tooltip(
                "Do not import this file. It stays where it is; move on to the "
                "next one."
            )


def render_album_prompt(
    container: ui.element,
    services: Services,
    task: importer.ImportTask,
    answer: Answer,
) -> None:
    """Show one folder of tracks with album candidates and the plain actions."""
    container.clear()
    with container:
        _render_header("Current album", answer)
        artist, album = _album_names(task)
        ui.label(f"{artist} - {album}")
        ui.label(
            f"{len(task.items)} tracks in {Path(os.fsdecode(task.paths[0])).name}"
        ).classes("text-caption")

        ui.label("Candidates").classes("text-subtitle1")
        if task.candidates:
            for index, candidate in enumerate(task.candidates):
                _render_album_candidate(candidate, index, answer)
        else:
            ui.label("No candidates")

        _render_edit_panel(
            services,
            task.items,
            _ALBUM_EDIT_FIELDS,
            ("albumartist",),
            "Set the album tags yourself, then import with your values. They "
            "apply to every track in the folder.",
            not task.candidates,
            answer,
        )

        with ui.row().classes("q-gutter-sm"):
            asis = ui.button(
                "Import as-is", on_click=lambda: answer(importer.Action.ASIS)
            )
            asis.props("outline")
            asis.tooltip(
                "Add the folder as one album with its current tags. Genres, if "
                "filled in, are added to them."
            )
            tracks = ui.button(
                "Import as tracks", on_click=lambda: answer(importer.Action.TRACKS)
            )
            tracks.props("outline")
            tracks.tooltip(
                "Treat every file in the folder as a single track and ask about "
                "each one."
            )
            skip = ui.button(
                "Skip", on_click=lambda: answer(importer.Action.SKIP), color="grey"
            )
            skip.props("flat")
            skip.tooltip(
                "Do not import this folder. It stays where it is; move on to the "
                "next one."
            )


def render_choice_prompt(
    container: ui.element,
    services: Services,
    task: importer.ImportTask,
    answer: Answer,
) -> None:
    """Show the prompt that fits the task: one file, or one folder as an album."""
    if isinstance(task, importer.SingletonImportTask):
        render_track_prompt(container, services, task, answer)
    else:
        render_album_prompt(container, services, task, answer)


def render_duplicate_prompt(
    container: ui.element, task: importer.ImportTask, answer: Answer
) -> None:
    """Ask what to do with something that is already in the library."""
    container.clear()
    with container:
        _render_header("Duplicate detected", answer)
        ui.label(describe_task(task))
        with ui.row().classes("q-gutter-sm"):
            for action in _DUPLICATE_ACTIONS:
                ui.button(action.text, on_click=lambda a=action: answer(a))

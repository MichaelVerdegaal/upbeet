"""The prompts the import view shows while the importer waits for an answer.

Each render function fills a container with one prompt and reports the user's
choice through ``answer``. The view passes that on to the session.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from beets import importer
from beets.autotag import AlbumMatch, TrackMatch
from nicegui import ui

from ..importing.messages import Choice
from ..items import apply_edits
from ..services import Services
from .item_editor import build_editor_form, changed_values

Answer = Callable[[Choice], None]

# The import editors show only the multi-valued name fields; the display names
# follow from them (see ``apply_edits``), so the user tags each track once.
_TRACK_EDIT_FIELDS = ("title", "artists", "albumartists", "album", "year")
_ALBUM_EDIT_FIELDS = ("albumartists", "album", "year")

# ASK is the "prompt the user" default, not a resolution: beets has no handler
# for it, so choosing it would silently mean "keep all". Its own CLI drops it
# the same way, via DuplicateAction.strict_options().
_DUPLICATE_HELP = {
    importer.DuplicateAction.SKIP: "Do not import it. The library keeps what it has.",
    importer.DuplicateAction.KEEP: "Import it next to what the library has.",
    importer.DuplicateAction.REMOVE: "Import it and remove the library's copy.",
    importer.DuplicateAction.MERGE: (
        "Put the new files and the library's copy together as one album."
    ),
}


def _is_album(task: importer.ImportTask) -> bool:
    return not isinstance(task, importer.SingletonImportTask)


def describe_task(task: importer.ImportTask) -> str:
    """A one-line name for what the importer is asking about."""
    if not _is_album(task):
        return f"{task.item.artist} - {task.item.title}"
    # beets fills ``cur_artist`` and ``cur_album`` in when it looks candidates
    # up, which an import without Autotag never does, so fall back to the tags
    # of the first file.
    first = task.items[0]
    artist = task.cur_artist or first.albumartist or first.artist or ""
    album = task.cur_album or first.album or ""
    return f"{artist} - {album} ({len(task.items)} tracks)"


def _describe_source(task: importer.ImportTask) -> str:
    """Where the task's files are, so the user can tell which ones they are."""
    if _is_album(task):
        folder = Path(os.fsdecode(task.paths[0])).name
        return f"{len(task.items)} tracks in {folder}"
    album = f"  ·  Album: {task.item.album}" if task.item.album else ""
    return f"{Path(os.fsdecode(task.item.path)).name}{album}"


def _render_candidate(candidate: TrackMatch | AlbumMatch, answer: Answer) -> None:
    """One match beets found, with how close it is and what it differs in."""
    info = candidate.info
    details: list[str] = []
    if isinstance(candidate, AlbumMatch):
        name = info.album
        details.append(f"{len(info.tracks)} tracks")
        if info.year:
            details.append(str(info.year))
        if candidate.extra_items:
            details.append(f"{len(candidate.extra_items)} of your files unmatched")
        if candidate.extra_tracks:
            details.append(f"{len(candidate.extra_tracks)} tracks missing")
    else:
        name = info.title
        if info.album:
            details.append(f"Album: {info.album}")
    differs = ", ".join(key for key, _ in candidate.distance.items())
    if differs:
        details.append(f"Differs in: {differs}")

    similarity = round((1 - candidate.distance.distance) * 100)
    with ui.row().classes("w-full items-center no-wrap q-py-xs"):
        ui.badge(f"{similarity}% match").props("outline")
        with ui.column().classes("grow gap-0"):
            ui.label(f"{info.artist} - {name}")
            ui.label("  ·  ".join(details)).classes("text-caption text-grey")
        ui.button("Apply", on_click=lambda: answer(candidate))


def render_choice_prompt(
    container: ui.element,
    services: Services,
    task: importer.ImportTask,
    answer: Answer,
) -> None:
    """Ask what to do with one file, or with one folder as an album."""
    album = _is_album(task)
    items = task.items if album else [task.item]

    container.clear()
    with container, ui.card().classes("w-full"):
        ui.label(describe_task(task)).classes("text-h6")
        ui.label(_describe_source(task)).classes("text-caption text-grey")

        if task.candidates:
            ui.label("Matches").classes("text-subtitle2")
            for candidate in task.candidates:
                _render_candidate(candidate, answer)
        else:
            ui.label("No matches found. Set the tags yourself, or import as-is.")

        # With nothing to pick from, editing is the likely next step, so the
        # form is open already.
        with ui.expansion(
            "Edit tags yourself", icon="edit", value=not task.candidates
        ).classes("w-full"):
            if album:
                ui.label("These apply to every track in the folder.").classes(
                    "text-caption text-grey"
                )
            inputs = build_editor_form(
                services.suggestions,
                items[0],
                _ALBUM_EDIT_FIELDS if album else _TRACK_EDIT_FIELDS,
                ("albumartist",) if album else ("artist", "albumartist"),
            )

            def import_with_edits() -> None:
                # The importer thread is parked on this prompt, so the items
                # are safe to change here. The changes are judged against the
                # first item, which the form was filled from, so tracks that
                # differ from each other keep their own values for every
                # field left alone.
                changes = changed_values(inputs, items[0])
                for item in items:
                    apply_edits(item, changes)
                # RETAG is "apply no match, but write these tags to the file".
                answer(importer.Action.RETAG)

            ui.button("Import with edits", on_click=import_with_edits)

        ui.separator()
        with ui.row().classes("items-center"):
            asis = ui.button(
                "Import as-is", on_click=lambda: answer(importer.Action.ASIS)
            ).props("outline")
            asis.tooltip("Import with the tags the files have now, plus the Genres.")
            if album:
                tracks = ui.button(
                    "Import as tracks", on_click=lambda: answer(importer.Action.TRACKS)
                ).props("outline")
                tracks.tooltip("Ask about every file in the folder on its own.")
            skip = ui.button(
                "Skip", on_click=lambda: answer(importer.Action.SKIP)
            ).props("flat")
            skip.tooltip("Leave it in the source folder and go to the next one.")


def render_duplicate_prompt(
    container: ui.element, task: importer.ImportTask, answer: Answer
) -> None:
    """Ask what to do with something that is already in the library."""
    container.clear()
    with container, ui.card().classes("w-full"):
        ui.label("Already in the library").classes("text-h6")
        ui.label(describe_task(task))
        with ui.row().classes("items-center"):
            for action, help_text in _DUPLICATE_HELP.items():
                button = ui.button(action.text, on_click=lambda a=action: answer(a))
                button.props("outline").tooltip(help_text)

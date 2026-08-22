"""Interactive import view."""

from __future__ import annotations

import queue
from collections.abc import Callable
from pathlib import Path
from typing import Any

from beets import importer
from beets.autotag import Distance, TrackMatch
from nicegui import ui

from ..bootstrap import library
from ..importing.runner import current_session, start_import
from ..importing.session import ABORT, UpbeetImportSession
from ..suggestions import (
    genre_suggestions,
    genres_suggestions,
    invalidate_suggestions,
)

_POLL_INTERVAL = 0.1

# ASK is the "prompt the user" default, not a resolution: beets has no handler
# for it, so choosing it would silently mean "keep all". Its own CLI drops it
# the same way, via DuplicateAction.strict_options().
_DUPLICATE_ACTIONS = tuple(
    action
    for action in importer.DuplicateAction
    if action is not importer.DuplicateAction.ASK
)


def _format_distance(distance: Distance) -> str:
    penalties = "; ".join(f"{key}: {value:.2f}" for key, value in distance.items())
    return penalties or "No penalties"


def _render_candidate(
    candidate: TrackMatch,
    index: int,
    on_choice: Callable[[TrackMatch], None],
) -> None:
    info = candidate.info
    with ui.card().classes("w-full"):
        ui.label(f"Candidate {index + 1}: {info.artist} - {info.title}").classes(
            "text-subtitle1"
        )
        ui.label(f"Album: {info.album or ''}")
        ui.label(f"Distance: {candidate.distance.distance:.3f}")
        ui.label(_format_distance(candidate.distance)).classes("text-caption")
        ui.button("Apply", on_click=lambda: on_choice(candidate))


def _render_task(
    task: importer.SingletonImportTask,
    session: UpbeetImportSession,
    container: ui.element,
) -> None:
    container.clear()
    with container:
        item = task.item
        ui.label("Current file").classes("text-h6")
        ui.label(f"{item.artist} - {item.title}")
        ui.label(f"Album: {item.album or ''}").classes("text-caption")

        # A TrackMatch, an importer.Action, or the ABORT sentinel.
        def choose(value: Any) -> None:
            session.from_ui.put(value)
            container.clear()

        ui.label("Candidates").classes("text-h6")
        if task.candidates:
            for index, candidate in enumerate(task.candidates):
                _render_candidate(candidate, index, choose)
        else:
            ui.label("No candidates")

        with ui.row().classes("q-gutter-sm"):
            ui.button("As-is", on_click=lambda: choose(importer.Action.ASIS))
            ui.button("Skip", on_click=lambda: choose(importer.Action.SKIP))
            ui.button("Abort", on_click=lambda: choose(ABORT), color="negative")


def _render_duplicate(
    task: importer.SingletonImportTask,
    session: UpbeetImportSession,
    container: ui.element,
) -> None:
    container.clear()
    with container:
        ui.label("Duplicate detected").classes("text-h6")
        ui.label(f"{task.item.artist} - {task.item.title}")

        # A DuplicateAction or the ABORT sentinel.
        def choose(action: Any) -> None:
            session.from_ui.put(action)
            container.clear()

        with ui.row().classes("q-gutter-sm"):
            for action in _DUPLICATE_ACTIONS:
                ui.button(action.text, on_click=lambda a=action: choose(a))


def _refresh_genre_inputs(genre_input: ui.input, genres_input: ui.input) -> None:
    """Rebuild the suggestion caches once an import has added items."""
    invalidate_suggestions()
    genre_input.set_autocomplete(genre_suggestions())
    genres_input.set_autocomplete(genres_suggestions())


def _start_poll(
    container: ui.element,
    status: ui.label,
    genre_input: ui.input,
    genres_input: ui.input,
) -> None:
    # The runner drops its reference to the session as soon as run() returns,
    # so hold onto it here until the completion sentinel has been drained.
    tracked: UpbeetImportSession | None = None
    failed = False

    def poll() -> None:
        nonlocal tracked, failed

        session = current_session() or tracked
        if session is None:
            return
        if session is not tracked:
            tracked, failed = session, False

        try:
            message = session.to_ui.get_nowait()
        except queue.Empty:
            return

        # The message protocol is the one UpbeetImportSession puts on to_ui:
        # an exception, the None completion sentinel, a tagged duplicate
        # prompt, or a task awaiting a choice.
        match message:
            case Exception():
                failed = True
                status.set_text(f"Import failed: {message}")
                ui.notify(f"Import failed: {message}", type="negative")
                container.clear()
            case None:
                tracked = None
                _refresh_genre_inputs(genre_input, genres_input)
                if not failed:
                    status.set_text("Import finished.")
                container.clear()
            case ("duplicate", duplicate_task):
                _render_duplicate(duplicate_task, session, container)
            case task:
                _render_task(task, session, container)

    ui.timer(interval=_POLL_INTERVAL, callback=poll)


def import_view() -> None:
    """Render the import interface."""
    ui.label("Import").classes("text-h4")

    path_input = ui.input(label="Source folder").classes("w-full")
    genre_input = ui.input(
        label="genre (path template)", autocomplete=genre_suggestions()
    ).classes("w-full")
    genres_input = ui.input(
        label="genres (downstream players)", autocomplete=genres_suggestions()
    ).classes("w-full")
    autotag_checkbox = ui.checkbox("Autotag", value=False)
    status = ui.label("No active import session.")
    task_container = ui.column().classes("w-full")

    def start() -> None:
        path = Path(path_input.value)
        if not path.exists():
            ui.notify(f"Path does not exist: {path}", type="negative")
            return
        try:
            start_import(
                library(),
                [path],
                autotag=autotag_checkbox.value,
                genre=genre_input.value,
                genres=genres_input.value,
            )
            status.set_text("Import running...")
        except Exception as exc:  # noqa: BLE001
            ui.notify(f"Failed to start import: {exc}", type="negative")

    ui.button("Start import", on_click=start)

    _start_poll(task_container, status, genre_input, genres_input)

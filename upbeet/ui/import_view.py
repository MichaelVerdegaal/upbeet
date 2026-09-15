"""Interactive import view."""

from __future__ import annotations

import os
import queue
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from beets import importer
from beets.autotag import Distance, TrackMatch
from loguru import logger
from nicegui import ui

from ..bootstrap import library
from ..folders import folder_suggestions, source_root
from ..importing.runner import current_session, start_import
from ..importing.session import ABORT, UpbeetImportSession
from ..items import field_text
from ..suggestions import invalidate_suggestions, suggestions
from .item_editor import build_field_inputs

_POLL_INTERVAL = 0.1

# ASK is the "prompt the user" default, not a resolution: beets has no handler
# for it, so choosing it would silently mean "keep all". Its own CLI drops it
# the same way, via DuplicateAction.strict_options().
_DUPLICATE_ACTIONS = tuple(
    action
    for action in importer.DuplicateAction
    if action is not importer.DuplicateAction.ASK
)


@dataclass(frozen=True)
class _Controls:
    """The import form's inputs, which travel together.

    ``root`` is the folder the source input is anchored at, kept alongside the
    widgets because the folder suggestions are rebuilt from it.
    """

    root: Path | None
    path: ui.input
    genre: ui.input
    genres: ui.input
    autotag: ui.checkbox

    def refresh_suggestions(self) -> None:
        """Refresh every input's suggestions once an import has added items.

        The genre caches are library-derived and now hold the new values; the
        imported folders have moved out of the inbox, so the source suggestions
        are rebuilt from disk too.
        """
        invalidate_suggestions()
        self.genre.set_autocomplete(suggestions("genre"))
        self.genres.set_autocomplete(suggestions("genres"))
        self.path.set_autocomplete(folder_suggestions(self.root))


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
            logger.info("Import choice sent from UI: {}", value)
            session.from_ui.put(value)
            container.clear()

        ui.label("Candidates").classes("text-h6")
        if task.candidates:
            for index, candidate in enumerate(task.candidates):
                _render_candidate(candidate, index, choose)
        else:
            ui.label("No candidates")

        # Editing the fields yourself, then importing as-is, is the way out when
        # autotag has nothing to offer. Open by default in that case, since the
        # only other options are import-untouched or skip-and-fix-later. The
        # worker is parked on from_ui, so mutating task.item here is safe: the
        # queue hand-off publishes the edits before choose_item reads them back.
        with ui.expansion(
            "Edit fields", icon="edit", value=not task.candidates
        ).classes("w-full"):
            ui.label("Set the tags yourself, then import with your values.").classes(
                "text-caption"
            )
            inputs = build_field_inputs(item)

            def import_with_edits() -> None:
                for field, input_ in inputs.items():
                    if input_.value != field_text(item, field):
                        item[field] = input_.value
                choose(importer.Action.ASIS)

            ui.button("Import with edits", on_click=import_with_edits)

        with ui.row().classes("q-gutter-sm"):
            asis = ui.button(
                "Import as-is", on_click=lambda: choose(importer.Action.ASIS)
            )
            asis.tooltip("Add the file with its current tags, unchanged.")
            skip = ui.button("Skip", on_click=lambda: choose(importer.Action.SKIP))
            skip.tooltip(
                "Do not import this file. It stays where it is; move on to the "
                "next one."
            )
            abort = ui.button("Abort", on_click=lambda: choose(ABORT), color="negative")
            abort.tooltip("Stop the whole import session now.")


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
            logger.info("Import duplicate action sent from UI: {}", action)
            session.from_ui.put(action)
            container.clear()

        with ui.row().classes("q-gutter-sm"):
            for action in _DUPLICATE_ACTIONS:
                ui.button(action.text, on_click=lambda a=action: choose(a))


def _start_poll(
    controls: _Controls,
    status: ui.label,
    container: ui.element,
) -> None:
    # The runner drops its reference to the session as soon as run() returns,
    # so hold onto it here until the completion sentinel has been drained.
    tracked: UpbeetImportSession | None = None
    failed = False
    ticks = 0

    def poll() -> None:
        nonlocal tracked, failed, ticks

        # If "import running" never turns into a prompt, the first suspect is a
        # dead poll loop. The first-tick line proves it started; the periodic
        # heartbeat (DEBUG) proves it is still ticking, and whether it can see
        # the running session at all.
        ticks += 1
        if ticks == 1:
            logger.info("Import poll loop started")
        elif ticks % 100 == 0:
            logger.debug(
                "Import poll alive (tick {}, session={})",
                ticks,
                "yes" if current_session() is not None else "no",
            )

        session = current_session() or tracked
        if session is None:
            return
        if session is not tracked:
            tracked, failed = session, False
            logger.info(
                "Import poll attached to session (to_ui qsize={})",
                session.to_ui.qsize(),
            )

        try:
            message = session.to_ui.get_nowait()
        except queue.Empty:
            return

        logger.info("Import poll received {} from to_ui", type(message).__name__)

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
                controls.refresh_suggestions()
                if not failed:
                    status.set_text("Import finished.")
                container.clear()
            case ("duplicate", duplicate_task):
                logger.info("Import poll rendering duplicate prompt")
                _render_duplicate(duplicate_task, session, container)
            case task:
                logger.info(
                    "Import poll rendering choice for {} - {}",
                    task.item.artist,
                    task.item.title,
                )
                _render_task(task, session, container)

    ui.timer(interval=_POLL_INTERVAL, callback=poll)


def _render_controls() -> _Controls:
    """Build the import form."""
    root = source_root()
    path_input = ui.input(
        label="Source folder",
        placeholder="my-folder" if root else "/music/_inbox/my-folder",
        autocomplete=folder_suggestions(root),
    ).classes("w-full")
    if root is not None:
        # Show the root as a fixed prefix so only the folder inside it is typed
        # or picked from the suggestions; the value stays relative to the root.
        path_input.props(f'prefix="{root}{os.sep}"')
        path_input.tooltip(
            "Folder to import, relative to your inbox. Pick one from the list or "
            "type its name."
        )
    else:
        path_input.tooltip(
            "Absolute path to the folder to import. Inside Docker it must match "
            "the host path."
        )

    genre_input = ui.input(
        label="Genre", placeholder="Techno", autocomplete=suggestions("genre")
    ).classes("w-full")
    genre_input.tooltip(
        "A single value written to each track. Fill this in only if your beets "
        "path template uses $genre to file music into folders."
    )
    genres_input = ui.input(
        label="Genres", placeholder="Rock; Jazz", autocomplete=suggestions("genres")
    ).classes("w-full")
    genres_input.tooltip(
        "One or more genres separated by '; ', written as tags for downstream "
        "players (Navidrome, Symfonium) to browse by."
    )
    autotag_checkbox = ui.checkbox("Autotag", value=True)
    autotag_checkbox.tooltip(
        "On: look up MusicBrainz/AcoustID matches and confirm each track from a "
        "diff. Off: import files as-is without changing tags."
    )
    return _Controls(
        root=root,
        path=path_input,
        genre=genre_input,
        genres=genres_input,
        autotag=autotag_checkbox,
    )


def _resolve_path(controls: _Controls) -> Path:
    """Full path to import from the (root-relative) source input.

    When a root is set the input holds only the part inside it (the prefix hides
    the root), so join the two; without a root the input is an absolute path.
    """
    value = controls.path.value.strip()
    if controls.root is not None:
        return controls.root / value
    return Path(value)


def _start(controls: _Controls, status: ui.label) -> None:
    path = _resolve_path(controls)
    if not path.exists():
        logger.warning("Import requested for missing path: {}", path)
        ui.notify(f"Path does not exist: {path}", type="negative")
        return
    try:
        start_import(
            library(),
            [path],
            autotag=controls.autotag.value,
            genre=controls.genre.value,
            genres=controls.genres.value,
        )
        status.set_text("Import running...")
    except Exception as exc:  # noqa: BLE001 - surfaced to the browser
        logger.exception("Failed to start import")
        ui.notify(f"Failed to start import: {exc}", type="negative")


def import_view() -> None:
    """Render the import interface."""
    ui.label("Import").classes("text-h4")
    ui.label(
        "Add music from a folder to your library. Only the source folder is required."
    ).classes("text-caption")

    controls = _render_controls()
    status = ui.label("No active import session.")
    task_container = ui.column().classes("w-full")

    ui.button("Start import", on_click=lambda: _start(controls, status))
    _start_poll(controls, status, task_container)

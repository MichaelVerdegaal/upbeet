"""Interactive import view."""

from __future__ import annotations

import os
import queue
from pathlib import Path

from loguru import logger
from nicegui import ui

from ..folders import folder_suggestions, source_root
from ..importing.messages import (
    Abort,
    ChoicePrompt,
    Decision,
    DuplicatePrompt,
    Failed,
    Finished,
)
from ..importing.session import UpbeetImportSession
from ..services import Services
from .import_prompt import (
    Choice,
    render_choice_prompt,
    render_duplicate_prompt,
)

_POLL_INTERVAL = 0.1

_MODES = {"tracks": "Tracks", "albums": "Albums"}


def _format_counts(session: UpbeetImportSession) -> str:
    """Progress line for one session: tagged so far and files left."""
    remaining = max(session.total - session.tagged, 0)
    return f"Tagged this session: {session.tagged}  ·  Remaining: {remaining}"


class ImportPanel:
    """The import page: a form, a progress line, and the prompt being answered."""

    def __init__(self, services: Services) -> None:
        self.services = services
        self.root = source_root()
        # The runner drops its reference to the session as soon as run()
        # returns, so the panel holds on to it until the Finished message has
        # been drained.
        self.tracked: UpbeetImportSession | None = None
        self.failed = False
        self.ticks = 0
        self._build()
        ui.timer(interval=_POLL_INTERVAL, callback=self._poll)

    def _build(self) -> None:
        ui.label("Import").classes("text-h4")
        ui.label(
            "Add music from a folder to your library. Only the source folder is "
            "required."
        ).classes("text-caption")

        self.path = self._build_source_folder()
        self.mode = ui.toggle(_MODES, value="tracks")
        self.mode.tooltip(
            "Tracks: every file is its own song and gets its own prompt. "
            "Albums: each folder is one album and gets one prompt."
        )
        self.genres = ui.input(
            label="Genres",
            placeholder="Rock; Jazz",
            autocomplete=self.services.suggestions.get("genres"),
        ).classes("w-full")
        self.genres.tooltip(
            "One or more genres separated by '; ', written as tags for downstream "
            "players (Navidrome, Symfonium) to browse by. You can change it "
            "during an import; it applies from the next answer."
        )
        self.autotag = ui.checkbox("Autotag", value=True)
        self.autotag.tooltip(
            "On: look up MusicBrainz/AcoustID matches and confirm each track from a "
            "diff. Off: import files as-is without changing tags. Fixed for the "
            "whole import."
        )

        self.start_button = ui.button("Start import", on_click=self._start)
        self.status = ui.label("No active import session.")
        self.counts = ui.label("").classes("text-caption")
        self.prompt_container = ui.column().classes("w-full")

    def _build_source_folder(self) -> ui.select | ui.input:
        """Build the source-folder control.

        With an inbox root, a dropdown of the folders inside it: the root shows
        as a fixed prefix and the value is the folder picked from it. Without a
        root (a dev run with ``UPBEET_MUSIC_DIR`` unset), a plain input for an
        absolute path.
        """
        if self.root is None:
            path_input = ui.input(
                label="Source folder", placeholder="/music/_inbox/my-folder"
            ).classes("w-full")
            path_input.tooltip(
                "Absolute path to the folder to import. Inside Docker it must "
                "match the host path."
            )
            return path_input

        path_select = ui.select(
            options=folder_suggestions(self.root), label="Source folder"
        ).classes("w-full")
        path_select.props(f'prefix="{self.root}{os.sep}"')
        path_select.tooltip("Pick the folder to import from your inbox.")
        return path_select

    def _resolve_path(self) -> Path:
        """Full path to import from the source control.

        With a root, the control holds the folder picked from inside it (the
        prefix shows the root), so join the two; without one, the input is an
        absolute path.
        """
        value = (self.path.value or "").strip()
        if self.root is not None:
            return self.root / value
        return Path(value)

    def _set_running(self, running: bool) -> None:
        """Lock the settings that are fixed for a run while one is going.

        Genres stays open: it is read again at every answer.
        """
        for control in (self.path, self.mode, self.autotag, self.start_button):
            control.set_enabled(not running)

    def _refresh_suggestions(self) -> None:
        """Refresh the inputs once an import has added items.

        The genre list is library-derived and now holds the new values; the
        imported folders have moved out of the inbox, so the source folder list
        is rebuilt from disk too.
        """
        self.genres.set_autocomplete(self.services.suggestions.get("genres"))
        folders = folder_suggestions(self.root)
        if isinstance(self.path, ui.select):
            self.path.set_options(folders)
        else:
            self.path.set_autocomplete(folders)

    def _start(self) -> None:
        path = self._resolve_path()
        if not path.exists():
            logger.warning("Import requested for missing path: {}", path)
            ui.notify(f"Path does not exist: {path}", type="negative")
            return
        try:
            self.services.imports.start(
                [path],
                singletons=self.mode.value == "tracks",
                autotag=self.autotag.value,
                genres=self.genres.value or "",
            )
        except Exception as exc:  # noqa: BLE001 - surfaced to the browser
            logger.exception("Failed to start import")
            ui.notify(f"Failed to start import: {exc}", type="negative")
            return
        self.status.set_text("Import running...")
        self._set_running(True)

    def _answer(self, session: UpbeetImportSession, choice: Choice) -> None:
        """Send the user's choice to the importer and take the prompt away."""
        logger.info("Import choice sent from UI: {}", choice)
        if isinstance(choice, Abort):
            session.from_ui.put(choice)
        else:
            session.from_ui.put(Decision(choice, self.genres.value or ""))
        self.prompt_container.clear()

    def _poll(self) -> None:
        # If "import running" never turns into a prompt, the first suspect is a
        # dead poll loop. The first-tick line proves it started; the periodic
        # heartbeat (DEBUG) proves it is still ticking, and whether it can see
        # the running session at all.
        self.ticks += 1
        current = self.services.imports.current
        if self.ticks == 1:
            logger.info("Import poll loop started")
        elif self.ticks % 100 == 0:
            logger.debug(
                "Import poll alive (tick {}, session={})",
                self.ticks,
                "yes" if current is not None else "no",
            )

        session = current or self.tracked
        if session is None:
            return
        if session is not self.tracked:
            self.tracked, self.failed = session, False
            self.status.set_text("Import running...")
            self._set_running(True)
            logger.info(
                "Import poll attached to session (to_ui qsize={})",
                session.to_ui.qsize(),
            )

        # Refresh the progress line every tick so it follows the worker's
        # counter without waiting for the next prompt to arrive.
        self.counts.set_text(_format_counts(session))

        try:
            message = session.to_ui.get_nowait()
        except queue.Empty:
            return

        logger.info("Import poll received {}", type(message).__name__)

        def answer(choice: Choice) -> None:
            self._answer(session, choice)

        match message:
            case Failed(error=error):
                self.failed = True
                self.status.set_text(f"Import failed: {error}")
                ui.notify(f"Import failed: {error}", type="negative")
                self.prompt_container.clear()
            case Finished():
                self.tracked = None
                self._set_running(False)
                self._refresh_suggestions()
                if not self.failed:
                    self.status.set_text("Import finished.")
                self.prompt_container.clear()
            case DuplicatePrompt(task=task):
                render_duplicate_prompt(self.prompt_container, task, answer)
            case ChoicePrompt(task=task):
                render_choice_prompt(self.prompt_container, self.services, task, answer)


def import_view(services: Services) -> None:
    """Render the import interface."""
    ImportPanel(services)

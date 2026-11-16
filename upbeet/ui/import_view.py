"""Interactive import view."""

from __future__ import annotations

import os
from pathlib import Path

from loguru import logger
from nicegui import ui

from ..folders import folder_suggestions, source_root
from ..importing.messages import Choice, ChoicePrompt, DuplicatePrompt, Prompt
from ..importing.session import UpbeetImportSession
from ..services import Services
from .import_prompt import render_choice_prompt, render_duplicate_prompt

_POLL_INTERVAL = 0.1

_MODES = {"tracks": "Tracks", "albums": "Albums"}
_MODE_HELP = {
    "tracks": "Every file is its own song and gets its own prompt.",
    "albums": "Each folder is one album and gets one prompt.",
}


def _format_progress(session: UpbeetImportSession) -> str:
    return f"{session.tagged} of {session.total} tracks done"


class ImportPanel:
    """The import page: the setup form, or the running import and its prompt."""

    def __init__(self, services: Services) -> None:
        self.services = services
        self.root = source_root()
        self._running = False
        # The prompt on screen, so a poll tick only renders a new one.
        self._shown: Prompt | None = None
        self._build()
        self._set_running(False)
        ui.timer(interval=_POLL_INTERVAL, callback=self._poll)

    def _build(self) -> None:
        # Shown while nothing runs: what to import and how.
        with ui.column().classes("w-full") as self.setup:
            self.path = self._build_source_folder()
            with ui.row().classes("items-center"):
                self.mode = ui.toggle(_MODES, value="tracks")
                ui.label().classes("text-caption text-grey").bind_text_from(
                    self.mode, "value", _MODE_HELP.get
                )
            with ui.row().classes("items-center"):
                self.autotag = ui.checkbox("Autotag", value=True)
                ui.label(
                    "Look up matches on MusicBrainz/AcoustID and confirm each "
                    "one. Off: import everything with the tags it has."
                ).classes("text-caption text-grey")

        # Shown while an import runs: progress and the way out.
        with ui.card().classes("w-full") as self.run_card:
            with ui.row().classes("w-full items-center justify-between no-wrap"):
                self.run_status = ui.label("Import running").classes("text-subtitle1")
                self.stop_button = ui.button(
                    "Stop import", on_click=self._stop, color="negative"
                ).props("flat")
                self.stop_button.tooltip(
                    "Stop the whole import. Tracks already answered stay "
                    "imported; the rest stay in the source folder."
                )
            self.progress = ui.linear_progress(value=0, show_value=False)
            self.counts = ui.label("").classes("text-caption")

        # In both states: the one setting that can change during a run.
        self.genres = ui.input(
            label="Genres",
            placeholder="Rock; Jazz",
            autocomplete=self.services.suggestions.get("genres"),
        ).classes("w-full")
        self.genres.tooltip(
            "One or more genres separated by '; ', set on every imported track. "
            "You can change it during an import; it applies from the next "
            "answer."
        )

        self.start_button = ui.button(
            "Start import", icon="play_arrow", on_click=self._start
        )
        self.outcome = ui.label("")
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
        """Switch between the setup form and the running import."""
        self._running = running
        self.setup.set_visibility(not running)
        self.start_button.set_visibility(not running)
        self.run_card.set_visibility(running)
        self.run_status.set_text("Import running")
        self.stop_button.set_enabled(True)
        # Without Autotag there are no prompts to read Genres at again.
        self.genres.set_enabled(not running or bool(self.autotag.value))
        if running:
            self.outcome.set_text("")
        self._show_prompt(None)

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
        if not (self.path.value or "").strip():
            ui.notify("Pick a source folder first.", type="warning")
            return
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
        self._set_running(True)

    def _stop(self) -> None:
        session = self.services.imports.session
        if session is not None:
            session.abort()
            # The importer only stops where it asks something.
            self.run_status.set_text("Stopping at the next prompt...")
            self.stop_button.set_enabled(False)

    def _finish(self, session: UpbeetImportSession) -> None:
        """Go back to the setup form and refresh what the import changed."""
        self._set_running(False)
        self._refresh_suggestions()
        progress = _format_progress(session)
        if session.error is not None:
            self.outcome.set_text(f"Import failed: {session.error}")
            ui.notify(f"Import failed: {session.error}", type="negative")
        elif session.aborted:
            self.outcome.set_text(f"Import stopped. {progress}.")
        else:
            self.outcome.set_text(f"Import finished. {progress}.")

    def _show_prompt(self, prompt: Prompt | None) -> None:
        """Render what the importer waits on, or that it is busy."""
        self._shown = prompt
        self.prompt_container.clear()
        session = self.services.imports.session

        def answer(choice: Choice) -> None:
            if not session.answer(prompt, choice, self.genres.value or ""):
                ui.notify("This prompt was already answered.", type="warning")
            self._show_prompt(None)

        match prompt:
            case DuplicatePrompt(task=task):
                render_duplicate_prompt(self.prompt_container, task, answer)
            case ChoicePrompt(task=task):
                render_choice_prompt(self.prompt_container, self.services, task, answer)
            case None if self._running:
                with self.prompt_container, ui.row().classes("items-center"):
                    ui.spinner()
                    ui.label("Working: looking up matches or moving files...")

    def _poll(self) -> None:
        """Bring the page in line with the session's state."""
        session = self.services.imports.session
        if session is None:
            return
        if not session.finished and not self._running:
            # Started from another page, or before this one loaded. Its Genres
            # are the ones to keep, not this page's empty field.
            self.genres.set_value(session.genres)
            self._set_running(True)
        if not self._running:
            return

        self.counts.set_text(_format_progress(session))
        self.progress.set_value(session.tagged / session.total if session.total else 0)
        if session.finished:
            self._finish(session)
        elif session.prompt is not self._shown:
            self._show_prompt(session.prompt)


def import_view(services: Services) -> None:
    """Render the import interface."""
    ImportPanel(services)

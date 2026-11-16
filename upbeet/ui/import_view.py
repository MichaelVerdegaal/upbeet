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


def _format_counts(session: UpbeetImportSession) -> str:
    """Progress line for one session: tagged so far and files left."""
    remaining = max(session.total - session.tagged, 0)
    return f"Tagged this session: {session.tagged}  ·  Remaining: {remaining}"


class ImportPanel:
    """The import page: a form, a progress line, and the prompt being answered."""

    def __init__(self, services: Services) -> None:
        self.services = services
        self.root = source_root()
        self._running = False
        # The prompt on screen, so a poll tick only renders a new one.
        self._shown: Prompt | None = None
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
            "during an import; it applies from the next answer. With Autotag "
            "off they are saved to the library only, not to the files."
        )
        self.autotag = ui.checkbox("Autotag", value=True)
        self.autotag.tooltip(
            "On: look up MusicBrainz/AcoustID matches and confirm each track from a "
            "diff. Off: import files as-is without changing tags. Fixed for the "
            "whole import."
        )

        with ui.row().classes("items-center"):
            self.start_button = ui.button("Start import", on_click=self._start)
            self.stop_button = ui.button(
                "Stop import", on_click=self._stop, color="negative"
            ).props("flat")
            self.stop_button.tooltip(
                "Stop the whole import. It ends at the prompt that is showing, or "
                "at the next one."
            )
            self.stop_button.set_visibility(False)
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

        Genres stays open while there are prompts to read it at, which is only
        so with Autotag on.
        """
        self._running = running
        for control in (self.path, self.mode, self.autotag, self.start_button):
            control.set_enabled(not running)
        self.genres.set_enabled(not running or bool(self.autotag.value))
        self.stop_button.set_visibility(running)
        if running:
            self.status.set_text("Import running...")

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
            self.status.set_text("Stopping...")

    def _finish(self, session: UpbeetImportSession) -> None:
        """Unlock the form and refresh what the import changed."""
        self._set_running(False)
        self._show_prompt(session, None)
        self._refresh_suggestions()
        if session.error is not None:
            self.status.set_text(f"Import failed: {session.error}")
            ui.notify(f"Import failed: {session.error}", type="negative")
        elif session.aborted:
            self.status.set_text("Import stopped.")
        else:
            self.status.set_text("Import finished.")

    def _show_prompt(self, session: UpbeetImportSession, prompt: Prompt | None) -> None:
        self._shown = prompt
        self.prompt_container.clear()

        def answer(choice: Choice) -> None:
            if not session.answer(prompt, choice, self.genres.value or ""):
                ui.notify("This prompt was already answered.", type="warning")
            self._show_prompt(session, None)

        match prompt:
            case DuplicatePrompt(task=task):
                render_duplicate_prompt(self.prompt_container, task, answer)
            case ChoicePrompt(task=task):
                render_choice_prompt(self.prompt_container, self.services, task, answer)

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

        self.counts.set_text(_format_counts(session))
        if session.finished:
            self._finish(session)
        elif session.prompt is not self._shown:
            self._show_prompt(session, session.prompt)


def import_view(services: Services) -> None:
    """Render the import interface."""
    ImportPanel(services)

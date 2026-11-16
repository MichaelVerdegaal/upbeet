"""Interactive import view."""

from __future__ import annotations

import os
from pathlib import Path

from loguru import logger
from nicegui import ui

from ..folders import WHOLE_ROOT, source_root, waiting_folders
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


def _files(count: int) -> str:
    return "1 file" if count == 1 else f"{count} files"


def _format_progress(session: UpbeetImportSession) -> str:
    progress = f"{session.tagged} of {session.total} tracks done"
    if session.auto_applied:
        progress += f", {session.auto_applied} applied without asking"
    return progress


class ImportPanel:
    """The import page: the setup form, or the running import and its prompt."""

    def __init__(self, services: Services, tab: ui.tab) -> None:
        self.services = services
        self.root = source_root()
        # On the tab itself, so the Library screen shows that music is waiting.
        with tab:
            self.waiting_badge = ui.badge().props("floating")
        self._running = False
        # The prompt on screen, so a poll tick only renders a new one.
        self._shown: Prompt | None = None
        self._build()
        self._set_running(False)
        self._refresh_waiting()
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
            with ui.row().classes("items-center"):
                self.auto_apply = ui.checkbox(
                    "Apply strong matches without asking", value=True
                ).bind_enabled_from(self.autotag, "value")
                ui.label(
                    "As beet import does: you are only asked about the matches "
                    "beets is not sure of (match.strong_rec_thresh)."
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
            self.last_imported = ui.label("").classes("text-caption text-grey")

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
        # Where the last import put its files, in the library directory.
        self.imported_list = ui.expansion("", icon="folder").classes("w-full")
        self.imported_list.set_visibility(False)
        self.prompt_container = ui.column().classes("w-full")

    def _build_source_folder(self) -> ui.select | ui.input:
        """Build the source-folder control.

        With an inbox root, a dropdown of the folders in it that have music
        waiting, filled by ``_refresh_waiting``. Without a root (a dev run with
        ``UPBEET_MUSIC_DIR`` unset), a plain input for an absolute path.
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

        with ui.row().classes("w-full items-center no-wrap"):
            path_select = ui.select(options={}, label="Source folder").classes("grow")
            ui.button(icon="refresh", on_click=self._refresh_waiting).props(
                "flat round"
            ).tooltip("Look in the inbox again.")
        self.nothing_waiting = ui.label(f"Nothing is waiting in {self.root}.").classes(
            "text-caption text-grey"
        )
        return path_select

    def _refresh_waiting(self) -> None:
        """Read from disk which inbox folders have music waiting, and how much."""
        if self.root is None:
            self.waiting_badge.set_visibility(False)
            return
        waiting = waiting_folders(self.root)
        self.path.set_options(
            {
                folder: (
                    f"Everything in {self.root.name}"
                    if folder == WHOLE_ROOT
                    else folder
                )
                + f"  ·  {_files(count)}"
                for folder, count in waiting.items()
            }
        )
        total = waiting.get(WHOLE_ROOT, 0)
        self.nothing_waiting.set_visibility(not total)
        self.waiting_badge.set_text(str(total))
        self.waiting_badge.set_visibility(bool(total))

    def _resolve_path(self) -> Path:
        """Full path to import from the source control.

        With a root, the control holds a folder relative to it; without one,
        the input is an absolute path.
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
            self.last_imported.set_text("")
            self.imported_list.set_visibility(False)
        self._show_prompt(None)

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
                auto_apply=self.auto_apply.value,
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
        self.genres.set_autocomplete(self.services.suggestions.get("genres"))
        self._refresh_waiting()
        self._show_imported(session)
        progress = _format_progress(session)
        if session.error is not None:
            self.outcome.set_text(f"Import failed: {session.error}")
            ui.notify(f"Import failed: {session.error}", type="negative")
        elif session.aborted:
            self.outcome.set_text(f"Import stopped. {progress}.")
        else:
            self.outcome.set_text(f"Import finished. {progress}.")

    def _show_imported(self, session: UpbeetImportSession) -> None:
        """List where the import put its files."""
        self.imported_list.set_visibility(bool(session.imported))
        self.imported_list.set_text(
            f"{_files(len(session.imported))} now in {os.fsdecode(self.services.lib.directory)}"
        )
        self.imported_list.clear()
        with self.imported_list:
            for path in session.imported:
                ui.label(path).classes("text-caption")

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
        if session.imported:
            self.last_imported.set_text(f"Last imported: {session.imported[-1]}")
        if session.finished:
            self._finish(session)
        elif session.prompt is not self._shown:
            self._show_prompt(session.prompt)


def import_view(services: Services, tab: ui.tab) -> None:
    """Render the import interface.

    Args:
        services: The library and what is derived from it.
        tab: The Import tab, which gets a badge with the number of files
            waiting in the inbox.
    """
    ImportPanel(services, tab)

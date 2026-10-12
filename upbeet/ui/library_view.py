"""Library browse/edit view."""

from __future__ import annotations

from collections.abc import Callable

from beets.dbcore.query import InvalidQueryError
from nicegui import ui
from nicegui.events import GenericEventArguments, KeyEventArguments

from ..browser import LibraryBrowser
from ..items import ROW_FIELDS, field_label, set_genres
from ..services import Services
from .item_editor import open_editor

_COLUMNS = [
    {"name": field, "label": field_label(field), "field": field, "sortable": True}
    for field in ROW_FIELDS
]

_ROWS_PER_PAGE = 50

_KEY_HELP = (
    "Up and Down move the cursor, Left and Right change page, Enter edits the "
    "row. Click a column header to sort."
)

# Single selection drives the keyboard cursor's row highlight, but its checkbox
# column is noise here, so collapse it and keep only the highlight.
_TABLE_CSS = """
    .upbeet-table .q-checkbox { display: none; }
    .upbeet-table th.q-table--col-auto-width,
    .upbeet-table td.q-table--col-auto-width { padding: 0; width: 0; }
    .upbeet-table tbody tr.selected td {
        background-color: rgba(125, 125, 125, 0.25) !important;
    }
"""

# Quasar keeps its pager at the bottom; mirror the page controls into the top
# slot so navigation is reachable without scrolling to the last row. The slot
# scope carries the same pager state and functions as the footer.
_TOP_PAGER = r"""
    <q-btn flat dense round icon="first_page"
        :disable="props.isFirstPage" @click="props.firstPage" />
    <q-btn flat dense round icon="chevron_left"
        :disable="props.isFirstPage" @click="props.prevPage" />
    <span class="q-mx-sm">{{ props.pagination.page }} / {{ props.pagesNumber }}</span>
    <q-btn flat dense round icon="chevron_right"
        :disable="props.isLastPage" @click="props.nextPage" />
    <q-btn flat dense round icon="last_page"
        :disable="props.isLastPage" @click="props.lastPage" />
"""


class LibraryPanel:
    """The library page: query and filter controls over a paged table."""

    def __init__(self, services: Services, is_visible: Callable[[], bool]) -> None:
        self.services = services
        self.is_visible = is_visible
        self.browser = LibraryBrowser(services.lib, _ROWS_PER_PAGE)
        # While a dialog is open the global keys stand down, so they do not
        # move the cursor under it.
        self.dialog_open = False
        self._genre_options: list[str] = []
        self._build()
        self.refresh()

    def _build(self) -> None:
        ui.label("Library").classes("text-h4")
        ui.add_css(_TABLE_CSS)
        ui.keyboard(on_key=self._handle_key)

        # Controls sit above the table so they stay reachable without scrolling
        # past a long result set. The query box and its button share a row.
        with ui.row().classes("w-full items-center no-wrap"):
            self.query_input = ui.input(label="Query").classes("grow")
            ui.button("Query", on_click=lambda: self.refresh())
        # Enter in the query box runs the query. The global keyboard ignores
        # inputs, so this per-element handler is what fires while focus is in
        # the box.
        self.query_input.on("keydown.enter", lambda: self.refresh())

        with ui.row().classes("q-gutter-sm items-center"):
            self.genre_select = ui.select(
                options=[],
                label="Filter by genre",
                multiple=True,
                clearable=True,
                with_input=True,
                on_change=lambda: self.refresh(),
            ).classes("w-64")
            self.genre_select.tooltip("Show songs that have any of these genres.")
            self.no_genre_toggle = ui.checkbox(
                "Only songs without a genre", on_change=self._on_no_genre_change
            )
            self.no_genre_toggle.tooltip(
                "Show only songs that have no genre yet. The genre filter is off "
                "while this is ticked."
            )
            ui.button("Set genres...", on_click=self._open_set_genres)

        self.summary = ui.label("").classes("text-caption")
        ui.label(_KEY_HELP).classes("text-caption")

        self.table = ui.table(
            columns=_COLUMNS,
            rows=[],
            row_key="id",
            selection="single",
            column_defaults={"align": "left"},
            pagination=self.browser.pagination,
        ).classes("upbeet-table w-full")
        self.table.on("rowClick", lambda event: self._open_row(event.args[1]))
        self.table.on("request", self._on_request)
        self.table.add_slot("top-right", _TOP_PAGER)

    def refresh(self, *, keep_cursor: bool = False) -> None:
        """Run the query and filters again and show the result."""
        self._update_genre_options()
        try:
            self.browser.reload(
                query=self.query_input.value or "",
                genres=list(self.genre_select.value or []),
                no_genre=bool(self.no_genre_toggle.value),
                keep_cursor=keep_cursor,
            )
        except InvalidQueryError as exc:
            ui.notify(f"Invalid query: {exc}", type="negative")
            return
        self._show()

    def _update_genre_options(self) -> None:
        """Offer the genres the library has now, dropping chosen ones it lost."""
        options = self.services.suggestions.get("genres")
        if options == self._genre_options:
            return
        self._genre_options = options
        chosen = [genre for genre in self.genre_select.value or [] if genre in options]
        self.genre_select.set_options(options, value=chosen)

    def _show(self) -> None:
        """Push the current page, cursor, and sort to the table."""
        browser = self.browser
        count = len(browser.rows)
        self.summary.set_text(f"{count} item(s)")
        self.table.rows = browser.page_rows
        self.table.selected = [browser.current] if browser.current else []
        self.table.pagination = browser.pagination
        self.table.update()

    def _on_no_genre_change(self) -> None:
        self.genre_select.set_enabled(not self.no_genre_toggle.value)
        self.refresh()

    def _on_request(self, event: GenericEventArguments) -> None:
        # Quasar asks for a page or a sort instead of doing it, because the
        # table was given the full row count.
        self.browser.apply_pagination(event.args["pagination"])
        self._show()

    def _handle_key(self, event: KeyEventArguments) -> None:
        # Up/Down move the cursor one row; Left/Right page the table; Enter edits
        # the current row. The keyboard ignores form fields, so these never fight
        # typing in an input.
        browser = self.browser
        if (
            self.dialog_open
            or not self.is_visible()
            or not browser.rows
            or not event.action.keydown
        ):
            return
        if event.key.arrow_down:
            browser.move(1)
        elif event.key.arrow_up:
            browser.move(-1)
        elif event.key.arrow_right:
            browser.move_pages(1)
        elif event.key.arrow_left:
            browser.move_pages(-1)
        elif event.key.enter:
            self._open_row(browser.current)
            return
        else:
            return
        self._show()

    def _navigate_editor(self, delta: int) -> int | None:
        """Move the cursor one row while the editor is open.

        Returns the new row's item id, or ``None`` at either end (or on an empty
        table) so the editor keeps showing the same row.
        """
        if not self.browser.move(delta):
            return None
        self._show()
        return int(self.browser.current["id"])

    def _open_row(self, row: dict[str, object] | None) -> None:
        if row is None:
            return
        if self.browser.select_id(row["id"]):
            self._show()

        def opened() -> None:
            self.dialog_open = True

        def closed() -> None:
            # Runs for every close (Save, Cancel, Esc, backdrop), so the
            # dialog flag and the table end up back in sync.
            self.dialog_open = False
            self.refresh(keep_cursor=True)

        open_editor(
            self.services,
            int(row["id"]),
            on_open=opened,
            on_close=closed,
            on_navigate=self._navigate_editor,
        )

    def _open_set_genres(self) -> None:
        ids = [int(row["id"]) for row in self.browser.rows]
        if not ids:
            ui.notify("No songs are shown.", type="warning")
            return

        self.dialog_open = True
        done = False

        def closed() -> None:
            # Runs for every close (Apply, Cancel, Esc, backdrop), once.
            nonlocal done
            if done:
                return
            done = True
            self.dialog_open = False
            dialog.delete()
            self.refresh(keep_cursor=True)

        def dismiss() -> None:
            dialog.close()
            closed()

        with ui.dialog() as dialog, ui.card().classes("w-96"):
            ui.label("Set genres").classes("text-h6")
            ui.label(
                f"This will replace the genres of the {len(ids)} item(s) "
                "currently shown."
            )
            genres_input = ui.input(
                label="Genres",
                placeholder="Rock; Jazz",
                autocomplete=self.services.suggestions.get("genres"),
            ).classes("w-full")
            genres_input.tooltip("One or more genres, separated by '; '.")

            def apply() -> None:
                genres = genres_input.value.strip()
                if not genres:
                    ui.notify("Enter at least one genre.", type="warning")
                    return
                try:
                    count, write_failures = set_genres(self.services.lib, ids, genres)
                except Exception as exc:  # noqa: BLE001 - surfaced to the browser
                    ui.notify(f"Update failed: {exc}", type="negative")
                    dismiss()
                    return
                if write_failures:
                    ui.notify(
                        f"Updated {count} item(s); tags could not be written "
                        f"for {write_failures}",
                        type="warning",
                    )
                else:
                    ui.notify(f"Updated {count} item(s)", type="positive")
                dismiss()

            with ui.row().classes("justify-end"):
                ui.button("Cancel", on_click=dismiss)
                ui.button("Apply", on_click=apply)

        dialog.on("hide", closed)
        dialog.open()


def library_view(services: Services, is_visible: Callable[[], bool]) -> None:
    """Render the library query/edit interface.

    Args:
        services: The library and what is derived from it.
        is_visible: Whether the library tab is the one showing, so the cursor
            keys leave the other tab alone.
    """
    LibraryPanel(services, is_visible)

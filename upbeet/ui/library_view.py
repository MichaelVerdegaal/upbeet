"""Library browse/edit view."""

from __future__ import annotations

from collections.abc import Callable

from beets.dbcore.query import InvalidQueryError
from nicegui import ui
from nicegui.events import GenericEventArguments, KeyEventArguments

from ..browser import LibraryBrowser
from ..items import NO_GENRE, ROW_FIELDS, field_label, set_genres
from ..services import Services
from .item_editor import on_dialog_closed, open_editor

_COLUMNS = [
    {"name": field, "label": field_label(field), "field": field, "sortable": True}
    for field in ROW_FIELDS
]

_ROWS_PER_PAGE = 50

_KEY_HELP = (
    "Click a row or press Enter to edit it. Up and Down move the highlight, "
    "Left and Right change page. Click a column header to sort."
)


def _count(number: int) -> str:
    return "1 track" if number == 1 else f"{number} tracks"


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
    """The library page: search and genre filter over a paged table."""

    def __init__(self, services: Services, is_visible: Callable[[], bool]) -> None:
        self.services = services
        self.is_visible = is_visible
        self.browser = LibraryBrowser(services.lib, _ROWS_PER_PAGE)
        self._genre_options: list[str] = []
        self._build()
        self.refresh()

    def _build(self) -> None:
        ui.add_css(_TABLE_CSS)
        # Switched off while a dialog is open, so the keys do not move the
        # cursor under it. It ignores form fields by itself.
        self.keyboard = ui.keyboard(on_key=self._handle_key)

        with ui.row().classes("w-full items-center no-wrap"):
            self.query_input = ui.input(
                label="Search", placeholder="artist:burial year:2005..2010"
            ).classes("grow")
            self.query_input.props("clearable")
            self.query_input.tooltip(
                "A beets query. Plain words match any field; field:value "
                "narrows to one. Empty shows everything."
            )
            self.query_input.on("keydown.enter", lambda: self.refresh())
            self.query_input.on("clear", lambda: self.refresh())
            self.genre_select = ui.select(
                options=[],
                label="Genre",
                multiple=True,
                clearable=True,
                with_input=True,
                on_change=lambda: self.refresh(),
            ).classes("w-64")
            self.genre_select.tooltip(
                f"Show tracks that have any of these genres. {NO_GENRE} shows "
                "the tracks that have none."
            )
            ui.button("Search", icon="search", on_click=lambda: self.refresh())

        with ui.row().classes("w-full items-center justify-between"):
            self.summary = ui.label("")
            self.set_genres_button = ui.button(
                on_click=self._open_set_genres, icon="sell"
            ).props("outline")
            self.set_genres_button.tooltip(
                "Replace the genres of every track the search and genre filter "
                "show, on all pages."
            )

        self.table = ui.table(
            columns=_COLUMNS,
            rows=[],
            row_key="id",
            selection="single",
            column_defaults={"align": "left"},
            pagination=self.browser.pagination,
        ).classes("upbeet-table w-full")
        self.table.props(
            ''':selected-rows-label="() => ''" no-data-label="No tracks match."'''
        )
        self.table.on("rowClick", lambda event: self._open_row(event.args[1]))
        self.table.on("request", self._on_request)
        self.table.add_slot("top-right", _TOP_PAGER)
        ui.label(_KEY_HELP).classes("text-caption text-grey")

    def refresh(self, *, keep_cursor: bool = False) -> None:
        """Run the search and genre filter again and show the result."""
        self._update_genre_options()
        try:
            self.browser.reload(
                query=self.query_input.value or "",
                genres=list(self.genre_select.value or []),
                keep_cursor=keep_cursor,
            )
        except InvalidQueryError as exc:
            ui.notify(f"Invalid query: {exc}", type="negative")
            return
        self._show()

    def _update_genre_options(self) -> None:
        """Offer the genres the library has now, dropping chosen ones it lost."""
        options = [NO_GENRE, *self.services.suggestions.get("genres")]
        if options == self._genre_options:
            return
        self._genre_options = options
        chosen = [genre for genre in self.genre_select.value or [] if genre in options]
        self.genre_select.set_options(options, value=chosen)

    def _show(self) -> None:
        """Push the current page, cursor, and sort to the table."""
        browser = self.browser
        shown = _count(len(browser.rows))
        self.summary.set_text(shown)
        self.set_genres_button.set_text(f"Set genres on {shown}")
        self.set_genres_button.set_enabled(bool(browser.rows))
        self.table.rows = browser.page_rows
        self.table.selected = [browser.current] if browser.current else []
        self.table.pagination = browser.pagination
        self.table.update()

    def _on_request(self, event: GenericEventArguments) -> None:
        # Quasar asks for a page or a sort instead of doing it, because the
        # table was given the full row count.
        self.browser.apply_pagination(event.args["pagination"])
        self._show()

    def _handle_key(self, event: KeyEventArguments) -> None:
        browser = self.browser
        if not self.is_visible() or not browser.rows or not event.action.keydown:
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

    def _dialog_closed(self) -> None:
        self.keyboard.active = True
        self.refresh(keep_cursor=True)

    def _navigate_editor(self, delta: int) -> int | None:
        """Move the cursor one row while the editor is open.

        Returns the new row's item id, or ``None`` at either end so the editor
        keeps showing the same row.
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
        self.keyboard.active = False
        open_editor(
            self.services,
            int(row["id"]),
            on_close=self._dialog_closed,
            on_navigate=self._navigate_editor,
        )

    def _open_set_genres(self) -> None:
        ids = [int(row["id"]) for row in self.browser.rows]
        self.keyboard.active = False

        with ui.dialog() as dialog, ui.card().classes("w-96"):
            ui.label("Set genres").classes("text-h6")
            ui.label(
                f"This replaces the genres of the {_count(len(ids))} currently "
                "shown, in the library and in the files."
            )
            genres_input = ui.input(
                label="Genres",
                placeholder="Rock; Jazz",
                autocomplete=self.services.suggestions.get("genres"),
            ).classes("w-full")
            genres_input.props("autofocus")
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
                else:
                    if write_failures:
                        ui.notify(
                            f"Updated {_count(count)}; tags could not be written "
                            f"for {write_failures}",
                            type="warning",
                        )
                    else:
                        ui.notify(f"Updated {_count(count)}", type="positive")
                dialog.close()

            genres_input.on("keydown.enter", apply)
            with ui.row().classes("w-full justify-end"):
                ui.button("Cancel", on_click=dialog.close).props("flat")
                ui.button("Apply", on_click=apply)

        on_dialog_closed(dialog, self._dialog_closed)
        dialog.open()


def library_view(services: Services, is_visible: Callable[[], bool]) -> None:
    """Render the library search/edit interface.

    Args:
        services: The library and what is derived from it.
        is_visible: Whether the library tab is the one showing, so the cursor
            keys leave the other tab alone.
    """
    LibraryPanel(services, is_visible)

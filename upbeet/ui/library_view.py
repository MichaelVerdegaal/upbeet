"""Library browse/edit view."""

from __future__ import annotations

from collections.abc import Callable

from nicegui import ui
from nicegui.events import KeyEventArguments

from ..items import (
    ROW_FIELDS,
    field_label,
    filter_rows,
    format_multi,
    query_rows,
    set_genres,
)
from ..suggestions import invalidate_suggestions, suggestions
from .item_editor import open_editor

_COLUMNS = [
    {"name": field, "label": field_label(field), "field": field, "sortable": True}
    for field in ROW_FIELDS
]

_ROWS_PER_PAGE = 50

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


def _confirm_set_genres(
    rows: list[dict[str, object]],
    genre_select: ui.select,
    on_done: Callable[[], None],
) -> None:
    # The one multi-select both filters the view and names the genres to write,
    # so its selected values are what "Set genres" applies. Join them the way
    # beets formats the field so ``set_genres`` parses them back out.
    genres = format_multi("genres", genre_select.value or [])
    ids = [int(row["id"]) for row in rows]

    with ui.dialog() as dialog, ui.card().classes("w-96"):
        ui.label("Set genres").classes("text-h6")
        ui.label(
            f'This will set genres to "{genres}" on the {len(ids)} item(s) '
            "currently shown."
        )

        def apply() -> None:
            try:
                count, write_failures = set_genres(ids, genres)
                invalidate_suggestions()
                genre_select.set_options(suggestions("genres"))
                if write_failures:
                    ui.notify(
                        f"Updated {count} item(s); tags could not be written "
                        f"for {write_failures}",
                        type="warning",
                    )
                else:
                    ui.notify(f"Updated {count} item(s)", type="positive")
                on_done()
            except Exception as exc:  # noqa: BLE001 - surfaced to the browser
                ui.notify(f"Update failed: {exc}", type="negative")
            dialog.close()

        with ui.row().classes("justify-end"):
            ui.button("Cancel", on_click=dialog.close)
            ui.button("Apply", on_click=apply)

    dialog.open()


def library_view() -> None:
    """Render the library query/edit interface."""
    ui.label("Library").classes("text-h4")
    ui.add_css(_TABLE_CSS)

    # A keyboard cursor over the displayed rows: which row is "current", and
    # whether the editor is open (so global keys stand down while editing).
    index = 0
    editor_open = False

    def highlight() -> None:
        """Select the current row and page to keep it on screen."""
        nonlocal index
        rows = table.rows
        if not rows:
            table.selected = []
            table.update()
            return
        index = max(0, min(index, len(rows) - 1))
        table.selected = [rows[index]]
        per_page = table.pagination.get("rowsPerPage") or len(rows)
        if per_page:
            page = index // per_page + 1
            if table.pagination.get("page") != page:
                table.pagination = {**table.pagination, "page": page}
        table.update()

    def refresh(reset: bool = True) -> None:
        nonlocal index
        table.rows = filter_rows(
            query_rows(query_input.value),
            genre_select.value,
            no_genre_toggle.value,
        )
        if reset:
            index = 0
        highlight()

    def navigate_editor(delta: int) -> dict[str, object] | None:
        """Move the cursor one row while the editor is open, returning that row.

        Used by the edit dialog's Left/Right keys. Returns ``None`` at either
        end (or on an empty table) so the editor keeps showing the same row.
        """
        nonlocal index
        rows = table.rows
        if not rows:
            return None
        new_index = max(0, min(index + delta, len(rows) - 1))
        if new_index == index:
            return None
        index = new_index
        highlight()
        return rows[new_index]

    def set_editor_open(value: bool) -> None:
        nonlocal editor_open
        editor_open = value

    def open_row(row: dict[str, object]) -> None:
        nonlocal index
        position = next(
            (i for i, other in enumerate(table.rows) if other["id"] == row["id"]), None
        )
        if position is not None:
            index = position
            highlight()

        def closed() -> None:
            # Runs for every close (Save, Cancel, Esc, backdrop), so the
            # editor-open flag and the table end up back in sync.
            set_editor_open(False)
            refresh(reset=False)

        open_editor(
            row,
            on_open=lambda: set_editor_open(True),
            on_close=closed,
            on_navigate=navigate_editor,
        )

    def page_size() -> int:
        return table.pagination.get("rowsPerPage") or len(table.rows)

    def handle_key(event: KeyEventArguments) -> None:
        # Up/Down move the cursor one row; Left/Right page the table; Enter edits
        # the current row. The keyboard ignores form fields, so these never fight
        # typing in an input.
        nonlocal index
        if editor_open or not table.rows or not event.action.keydown:
            return
        if event.key.arrow_down:
            index += 1
        elif event.key.arrow_up:
            index -= 1
        elif event.key.arrow_right:
            # Step the cursor a full page forward; highlight() clamps it and
            # follows the page so the move lands on the next page's first row.
            index += page_size()
        elif event.key.arrow_left:
            index -= page_size()
        elif event.key.enter:
            open_row(table.rows[index])
            return
        else:
            return
        highlight()

    ui.keyboard(on_key=handle_key)

    # Controls sit above the table so they stay reachable without scrolling
    # past a long result set. The query box and its button share a row.
    with ui.row().classes("w-full items-center no-wrap"):
        query_input = ui.input(label="Query").classes("grow")
        ui.button("Query", on_click=lambda: refresh())
    # Enter in the query box runs the query. The global keyboard ignores inputs,
    # so this per-element handler is what fires while focus is in the box.
    query_input.on("keydown.enter", lambda: refresh())

    with ui.row().classes("q-gutter-sm items-center"):
        # One multi-select does both jobs: the chosen genres filter the view
        # (a row matches if it has any of them) and are what "Set genres" writes.
        genre_select = ui.select(
            options=suggestions("genres"),
            label="Genres",
            multiple=True,
            clearable=True,
            with_input=True,
            on_change=lambda: refresh(),
        ).classes("w-64")
        ui.button(
            "Set genres",
            on_click=lambda: _confirm_set_genres(
                table.rows, genre_select, lambda: refresh(reset=False)
            ),
        )
        # Isolate the untagged songs. This overrides the genre filter's
        # positive match; the Genres select still names what "Set genres"
        # writes, so the workflow is: toggle on, pick genres, Set genres.
        no_genre_toggle = ui.checkbox(
            "Only songs without a genre", on_change=lambda: refresh()
        )
        no_genre_toggle.tooltip(
            "Show only songs that have no genre yet. The Genres select above "
            "still names the genres that Set genres writes."
        )

    table = ui.table(
        columns=_COLUMNS,
        rows=[],
        row_key="id",
        selection="single",
        column_defaults={"align": "left"},
        pagination={"rowsPerPage": _ROWS_PER_PAGE},
    ).classes("upbeet-table w-full")
    table.on("rowClick", lambda event: open_row(event.args[1]))
    table.add_slot("top-right", _TOP_PAGER)

    refresh()

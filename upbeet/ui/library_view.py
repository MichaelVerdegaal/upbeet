"""Library browse/edit view."""

from __future__ import annotations

from collections.abc import Callable

from beets.library import Item
from nicegui import ui

from ..bootstrap import library
from ..suggestions import (
    album_suggestions,
    albumartist_suggestions,
    albumartists_suggestions,
    artists_suggestions,
    genres_suggestions,
    invalidate_suggestions,
)

_COLUMNS = [
    {"name": "id", "label": "ID", "field": "id", "sortable": True},
    {"name": "title", "label": "Title", "field": "title", "sortable": True},
    {"name": "artist", "label": "Artist", "field": "artist", "sortable": True},
    {"name": "artists", "label": "Artists", "field": "artists", "sortable": True},
    {
        "name": "albumartist",
        "label": "Album artist",
        "field": "albumartist",
        "sortable": True,
    },
    {
        "name": "albumartists",
        "label": "Album artists",
        "field": "albumartists",
        "sortable": True,
    },
    {"name": "album", "label": "Album", "field": "album", "sortable": True},
    {"name": "year", "label": "Year", "field": "year", "sortable": True},
    {"name": "genres", "label": "Genres", "field": "genres", "sortable": True},
]

_EDITABLE_FIELDS = (
    "title",
    "artist",
    "artists",
    "albumartist",
    "albumartists",
    "album",
    "year",
    "genres",
)

# Built-in multi-valued (DelimitedString) fields. beets owns their delimiter,
# so Upbeet formats and splits through the field itself rather than hardcoding a
# separator. Singular ``artist``/``albumartist`` are the display names beets
# writes verbatim; these plural fields are what a player reads to list each
# artist separately.
_MULTI_FIELDS = ("artists", "albumartists", "genres")

# Editable fields backed by a live autocomplete drawn from the library. The
# value is the function that returns that field's current distinct values.
_AUTOCOMPLETE = {
    "artists": artists_suggestions,
    "albumartists": albumartists_suggestions,
    "albumartist": albumartist_suggestions,
    "album": album_suggestions,
    "genres": genres_suggestions,
}

# Labels for fields whose capitalized name reads badly.
_FIELD_LABELS = {
    "albumartist": "Album artist",
    "albumartists": "Album artists",
}

# Example text shown greyed-out in each empty input.
_PLACEHOLDERS = {
    "artist": "Alice feat. Bob",
    "artists": "Alice; Bob",
    "albumartist": "Alice",
    "albumartists": "Alice; Bob",
    "album": "Brighter Days",
    "year": "2024",
    "genres": "Rock; Jazz",
}

# Hover tooltips explaining the fields whose formatting is easy to forget.
_HINTS = {
    "artist": "Display name, shown verbatim. A single value.",
    "artists": (
        "Individual artists, separated by '; '. This is what players read to "
        "list each artist separately."
    ),
    "albumartist": "The album's main artist, shown verbatim. A single value.",
    "albumartists": "Individual album artists, separated by '; '.",
    "genres": "One or more genres, separated by '; '.",
}


def _format_multi(field: str, value: list[str]) -> str:
    """Join a multi-valued field the way beets formats it for display.

    The model always hands back a list for these fields (empty when unset), and
    the delimiter belongs to the field, not to Upbeet.
    """
    return Item._fields[field].format(value)


def _split_multi(field: str, text: str) -> list[str]:
    """Split a displayed multi-valued string back into its individual values.

    The inverse of ``_format_multi``, so a value picked from a suggestion list
    can be matched against a row's formatted value.
    """
    return Item._fields[field].parse(text)


def _field_text(item: Item, field: str) -> str:
    """Render a field the way the editor input shows it.

    Multi-valued fields hand back a list, so formatting them here keeps the
    input, the table, and the change comparison in agreement.
    """
    value = item.get(field)
    if field in _MULTI_FIELDS:
        return _format_multi(field, value)
    return str(value) if value else ""


def _item_to_row(item: Item) -> dict[str, object]:
    return {
        "id": item.get("id"),
        "title": item.get("title") or "",
        "artist": item.get("artist") or "",
        "artists": _format_multi("artists", item.get("artists")),
        "albumartist": item.get("albumartist") or "",
        "albumartists": _format_multi("albumartists", item.get("albumartists")),
        "album": item.get("album") or "",
        "year": item.get("year") or "",
        "genres": _format_multi("genres", item.get("genres")),
    }


def _run_query(query: str) -> list[dict[str, object]]:
    return [_item_to_row(item) for item in library().items(query)]


def _filter_rows(
    rows: list[dict[str, object]],
    genres: list[str] | None,
    no_genre: bool,
) -> list[dict[str, object]]:
    """Narrow the displayed rows by genre.

    When ``no_genre`` is set, keep only rows with no genre at all (so the
    untagged songs can be picked out and given one). That mode wins over
    ``genres``: a row can't both lack a genre and match one that's been chosen.
    Otherwise, with ``genres`` chosen, keep rows sharing any of them; an empty
    ``genres`` keeps everything.
    """
    if no_genre:
        return [row for row in rows if not _split_multi("genres", row["genres"])]
    selected = set(genres or [])
    if selected:
        return [
            row for row in rows if selected & set(_split_multi("genres", row["genres"]))
        ]
    return rows


def _save_item(item_id: int, changes: dict[str, str]) -> None:
    """Apply changes to one item, then write, move, and store it.

    Matches ``beet modify``, which calls ``try_sync`` the same way: tags are
    written first, then beets relocates the file if a path-affecting field
    changed and writes the row. ``write`` is called directly rather than
    through ``try_sync(write=True, ...)``, which discards the failure.

    Raises:
        ValueError: If no item has that id.
        FileOperationError: If the tags could not be written. The file is left
            where it is and the database is not touched.
    """
    lib = library()
    item = lib.get_item(item_id)
    if item is None:
        raise ValueError(f"Item {item_id} not found")
    with lib.transaction():
        for field, value in changes.items():
            item[field] = value
        item.write()
        item.try_sync(write=False, move=True)


def _open_editor(
    row: dict[str, object],
    on_close: Callable[[], None] | None = None,
    set_editor_open: Callable[[bool], None] | None = None,
    on_navigate: Callable[[int], dict[str, object] | None] | None = None,
) -> None:
    item = library().get_item(int(row["id"]))
    if item is None:
        ui.notify(f"Item {row['id']} not found", type="negative")
        return

    if set_editor_open is not None:
        set_editor_open(True)

    with ui.dialog() as dialog, ui.card().classes("w-[40rem] max-w-full"):
        title_label = ui.label(f"Edit item {item['id']}").classes("text-h6")
        inputs: dict[str, ui.input] = {}
        for field in _EDITABLE_FIELDS:
            inputs[field] = ui.input(
                label=_FIELD_LABELS.get(field, field.capitalize()),
                value=_field_text(item, field),
                placeholder=_PLACEHOLDERS.get(field),
                autocomplete=(
                    _AUTOCOMPLETE[field]() if field in _AUTOCOMPLETE else None
                ),
            ).classes("w-full")
            if field in _HINTS:
                inputs[field].tooltip(_HINTS[field])

        # The dialog stays open while the cursor moves between rows, so the item
        # being edited (and thus the baseline that ``save`` diffs against) lives
        # in a mutable cell that ``_load`` swaps.
        current = {"item": item}

        def _load(new_item: Item) -> None:
            current["item"] = new_item
            title_label.set_text(f"Edit item {new_item['id']}")
            for field, input_ in inputs.items():
                input_.set_value(_field_text(new_item, field))

        def save() -> None:
            item = current["item"]
            item_id = int(item["id"])
            changes = {
                field: input_.value
                for field, input_ in inputs.items()
                if input_.value != _field_text(item, field)
            }
            if changes:
                try:
                    _save_item(item_id, changes)
                    if changes.keys() & _AUTOCOMPLETE.keys():
                        invalidate_suggestions()
                    ui.notify("Saved", type="positive")
                except Exception as exc:  # noqa: BLE001
                    ui.notify(f"Save failed: {exc}", type="negative")
            dialog.close()

        def navigate(delta: int) -> None:
            # Left/Right step to the adjacent row and reload the editor in place.
            # Unsaved edits in the current fields are dropped, same as Cancel.
            if on_navigate is None:
                return
            new_row = on_navigate(delta)
            if new_row is None:
                return
            new_item = library().get_item(int(new_row["id"]))
            if new_item is not None:
                _load(new_item)

        # Ctrl+Enter (Cmd+Enter on macOS) saves from any field, so a power user
        # can edit and commit without reaching for the Save button. Left/Right
        # move between rows; ``.prevent`` keeps them from also nudging the text
        # caret so a keypress is unambiguously "next/previous row".
        for input_ in inputs.values():
            input_.on("keydown.ctrl.enter", save)
            input_.on("keydown.meta.enter", save)
            input_.on("keydown.left.prevent", lambda: navigate(-1))
            input_.on("keydown.right.prevent", lambda: navigate(1))

        with ui.row().classes("justify-end"):
            ui.button("Cancel", on_click=dialog.close)
            ui.button("Save", on_click=save)

    def _closed() -> None:
        # Runs for every close (Save, Cancel, Esc, backdrop), so the editor-open
        # flag and the table always end up back in sync.
        if set_editor_open is not None:
            set_editor_open(False)
        if on_close is not None:
            on_close()

    dialog.on("hide", _closed)
    dialog.open()


def _set_genres_on_ids(ids: list[int], genres: str) -> tuple[int, int]:
    """Set ``genres`` on exactly the given items, in one transaction.

    Takes explicit ids rather than a query so it acts on the rows currently in
    view (query plus genre filter), not on the whole library.

    Returns:
        The number of items updated, and how many of those had their tags
        written to the file unsuccessfully.
    """
    lib = library()
    count = 0
    write_failures = 0
    with lib.transaction():
        for item_id in ids:
            item = lib.get_item(item_id)
            if item is None:
                continue
            count += 1
            item["genres"] = genres
            if not item.try_write():
                write_failures += 1
            item.store()
    return count, write_failures


def _confirm_set_genres(
    rows: list[dict[str, object]],
    genre_select: ui.select,
    on_done: Callable[[], None],
) -> None:
    # The one multi-select both filters the view and names the genres to write,
    # so its selected values are what "Set genres" applies. Join them the way
    # beets formats the field so ``_set_genres_on_ids`` parses them back out.
    genres = _format_multi("genres", genre_select.value or [])
    ids = [int(row["id"]) for row in rows]
    matched = len(ids)

    with ui.dialog() as dialog, ui.card().classes("w-96"):
        ui.label("Set genres").classes("text-h6")
        ui.label(
            f'This will set genres to "{genres}" on the {matched} item(s) '
            "currently shown."
        )

        def apply() -> None:
            try:
                count, write_failures = _set_genres_on_ids(ids, genres)
                invalidate_suggestions()
                genre_select.set_options(genres_suggestions())
                if write_failures:
                    ui.notify(
                        f"Updated {count} item(s); tags could not be written "
                        f"for {write_failures}",
                        type="warning",
                    )
                else:
                    ui.notify(f"Updated {count} item(s)", type="positive")
                on_done()
            except Exception as exc:  # noqa: BLE001
                ui.notify(f"Update failed: {exc}", type="negative")
            dialog.close()

        with ui.row().classes("justify-end"):
            ui.button("Cancel", on_click=dialog.close)
            ui.button("Apply", on_click=apply)

    dialog.open()


def library_view() -> None:
    """Render the library query/edit interface."""
    ui.label("Library").classes("text-h4")

    # Single selection drives the keyboard cursor's row highlight, but its
    # checkbox column is noise here, so collapse it and keep only the highlight.
    ui.add_css(
        """
        .upbeet-table .q-checkbox { display: none; }
        .upbeet-table th.q-table--col-auto-width,
        .upbeet-table td.q-table--col-auto-width { padding: 0; width: 0; }
        .upbeet-table tbody tr.selected td {
            background-color: rgba(125, 125, 125, 0.25) !important;
        }
        """
    )

    # A keyboard cursor over the displayed rows: which row is "current", and
    # whether the editor is open (so global keys stand down while editing).
    nav = {"index": 0, "editor_open": False}

    def _highlight() -> None:
        """Select the current row and page to keep it on screen."""
        rows = table.rows
        if not rows:
            table.selected = []
            table.update()
            return
        nav["index"] = max(0, min(nav["index"], len(rows) - 1))
        table.selected = [rows[nav["index"]]]
        per_page = table.pagination.get("rowsPerPage") or len(rows)
        if per_page:
            page = nav["index"] // per_page + 1
            if table.pagination.get("page") != page:
                table.pagination = {**table.pagination, "page": page}
        table.update()

    def refresh(reset: bool = True) -> None:
        rows = _filter_rows(
            _run_query(query_input.value),
            genre_select.value,
            no_genre_toggle.value,
        )
        table.rows = rows
        if reset:
            nav["index"] = 0
        _highlight()

    def navigate_editor(delta: int) -> dict[str, object] | None:
        """Move the cursor one row while the editor is open, returning that row.

        Used by the edit dialog's Left/Right keys. Returns ``None`` at either
        end (or on an empty table) so the editor keeps showing the same row.
        """
        rows = table.rows
        if not rows:
            return None
        new_index = max(0, min(nav["index"] + delta, len(rows) - 1))
        if new_index == nav["index"]:
            return None
        nav["index"] = new_index
        _highlight()
        return rows[new_index]

    def open_row(row: dict[str, object]) -> None:
        rows = table.rows
        index = next((i for i, r in enumerate(rows) if r["id"] == row["id"]), None)
        if index is not None:
            nav["index"] = index
            _highlight()
        _open_editor(
            row,
            on_close=lambda: refresh(reset=False),
            set_editor_open=lambda value: nav.__setitem__("editor_open", value),
            on_navigate=navigate_editor,
        )

    def handle_key(event) -> None:
        # Up/Down move the cursor one row; Left/Right page the table; Enter edits
        # the current row. The keyboard ignores form fields, so these never fight
        # typing in an input.
        if nav["editor_open"] or not table.rows or not event.action.keydown:
            return
        if event.key.arrow_down:
            nav["index"] += 1
            _highlight()
        elif event.key.arrow_up:
            nav["index"] -= 1
            _highlight()
        elif event.key.arrow_right:
            # Step the cursor a full page forward; _highlight() clamps it and
            # follows the page so the move lands on the next page's first row.
            per_page = table.pagination.get("rowsPerPage") or len(table.rows)
            nav["index"] += per_page
            _highlight()
        elif event.key.arrow_left:
            per_page = table.pagination.get("rowsPerPage") or len(table.rows)
            nav["index"] -= per_page
            _highlight()
        elif event.key.enter:
            open_row(table.rows[nav["index"]])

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
            options=genres_suggestions(),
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
        pagination={"rowsPerPage": 50},
    ).classes("upbeet-table w-full")
    table.on("rowClick", lambda event: open_row(event.args[1]))
    # Quasar keeps its pager at the bottom; mirror the page controls into the
    # top slot so navigation is reachable without scrolling to the last row.
    # The slot scope carries the same pager state and functions as the footer.
    table.add_slot(
        "top-right",
        r"""
        <q-btn flat dense round icon="first_page"
            :disable="props.isFirstPage" @click="props.firstPage" />
        <q-btn flat dense round icon="chevron_left"
            :disable="props.isFirstPage" @click="props.prevPage" />
        <span class="q-mx-sm">{{ props.pagination.page }} / {{ props.pagesNumber }}</span>
        <q-btn flat dense round icon="chevron_right"
            :disable="props.isLastPage" @click="props.nextPage" />
        <q-btn flat dense round icon="last_page"
            :disable="props.isLastPage" @click="props.lastPage" />
        """,
    )

    refresh()

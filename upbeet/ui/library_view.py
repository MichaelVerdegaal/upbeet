"""Library browse/edit view."""

from __future__ import annotations

from beets.library import Item
from nicegui import ui

from ..bootstrap import library
from ..suggestions import (
    album_suggestions,
    albumartist_suggestions,
    genres_suggestions,
    invalidate_suggestions,
)

_COLUMNS = [
    {"name": "id", "label": "ID", "field": "id", "sortable": True},
    {"name": "title", "label": "Title", "field": "title", "sortable": True},
    {"name": "artist", "label": "Artist", "field": "artist", "sortable": True},
    {
        "name": "albumartist",
        "label": "Album artist",
        "field": "albumartist",
        "sortable": True,
    },
    {"name": "album", "label": "Album", "field": "album", "sortable": True},
    {"name": "year", "label": "Year", "field": "year", "sortable": True},
    {"name": "genres", "label": "Genres", "field": "genres", "sortable": True},
]

_EDITABLE_FIELDS = ("title", "artist", "albumartist", "album", "year", "genres")

# Editable fields backed by a live autocomplete drawn from the library. The
# value is the function that returns that field's current distinct values.
_AUTOCOMPLETE = {
    "albumartist": albumartist_suggestions,
    "album": album_suggestions,
    "genres": genres_suggestions,
}

# Labels for fields whose capitalized name reads badly.
_FIELD_LABELS = {"albumartist": "Album artist"}


def _format_genres(value: list[str]) -> str:
    """Join multi-valued genres the way beets formats them for display.

    The model always hands back a list for ``genres`` (empty when unset), and
    the delimiter belongs to the field, not to Upbeet.
    """
    return Item._fields["genres"].format(value)


def _split_genres(text: str) -> list[str]:
    """Split a displayed genres string back into its individual values.

    The inverse of ``_format_genres``, so a genre picked from
    ``genres_suggestions`` can be matched against a row's formatted value.
    """
    return Item._fields["genres"].parse(text)


def _field_text(item: Item, field: str) -> str:
    """Render a field the way the editor input shows it.

    ``genres`` is multi-valued, so the model hands back a list. Formatting it
    here keeps the input, the table, and the change comparison in agreement.
    """
    value = item.get(field)
    if field == "genres":
        return _format_genres(value)
    return str(value) if value else ""


def _item_to_row(item: Item) -> dict[str, object]:
    return {
        "id": item.get("id"),
        "title": item.get("title") or "",
        "artist": item.get("artist") or "",
        "albumartist": item.get("albumartist") or "",
        "album": item.get("album") or "",
        "year": item.get("year") or "",
        "genres": _format_genres(item.get("genres")),
    }


def _run_query(query: str) -> list[dict[str, object]]:
    return [_item_to_row(item) for item in library().items(query)]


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


def _open_editor(row: dict[str, object]) -> None:
    item_id = int(row["id"])
    item = library().get_item(item_id)
    if item is None:
        ui.notify(f"Item {item_id} not found", type="negative")
        return

    with ui.dialog() as dialog, ui.card().classes("w-[40rem] max-w-full"):
        ui.label(f"Edit item {item_id}").classes("text-h6")
        inputs = {
            field: ui.input(
                label=_FIELD_LABELS.get(field, field.capitalize()),
                value=_field_text(item, field),
                autocomplete=_AUTOCOMPLETE[field]() if field in _AUTOCOMPLETE else None,
            ).classes("w-full")
            for field in _EDITABLE_FIELDS
        }

        def save() -> None:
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

        with ui.row().classes("justify-end"):
            ui.button("Cancel", on_click=dialog.close)
            ui.button("Save", on_click=save)

    dialog.open()


def _set_genres_on_query(query: str, genres: str) -> tuple[int, int]:
    """Set ``genres`` on every item matching the query, in one transaction.

    Returns:
        The number of items updated, and how many of those had their tags
        written to the file unsuccessfully.
    """
    lib = library()
    items = list(lib.items(query))
    write_failures = 0
    with lib.transaction():
        for item in items:
            item["genres"] = genres
            if not item.try_write():
                write_failures += 1
            item.store()
    return len(items), write_failures


def _confirm_set_genres(
    query_input: ui.input, genres_input: ui.input, genre_filter: ui.select
) -> None:
    query = query_input.value
    genres = genres_input.value
    matched = len(library().items(query))

    with ui.dialog() as dialog, ui.card().classes("w-96"):
        ui.label("Set genres").classes("text-h6")
        ui.label(f'This will set genres to "{genres}" on {matched} item(s).')

        def apply() -> None:
            try:
                count, write_failures = _set_genres_on_query(query, genres)
                invalidate_suggestions()
                genres_input.set_autocomplete(genres_suggestions())
                genre_filter.set_options(genres_suggestions())
                if write_failures:
                    ui.notify(
                        f"Updated {count} item(s); tags could not be written "
                        f"for {write_failures}",
                        type="warning",
                    )
                else:
                    ui.notify(f"Updated {count} item(s)", type="positive")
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

    def refresh() -> None:
        rows = _run_query(query_input.value)
        genre = genre_filter.value
        if genre:
            rows = [row for row in rows if genre in _split_genres(row["genres"])]
        table.rows = rows
        table.update()

    # Controls sit above the table so they stay reachable without scrolling
    # past a long result set.
    query_input = ui.input(label="Query").classes("w-full")

    with ui.row().classes("q-gutter-sm items-center"):
        ui.button("Query", on_click=refresh)
        genre_filter = ui.select(
            options=genres_suggestions(),
            label="Genre",
            clearable=True,
            with_input=True,
            on_change=refresh,
        ).classes("w-64")
        genres_input = ui.input(
            label="genres", autocomplete=genres_suggestions()
        ).classes("w-64")
        ui.button(
            "Set genres",
            on_click=lambda: _confirm_set_genres(
                query_input, genres_input, genre_filter
            ),
        )

    table = ui.table(
        columns=_COLUMNS,
        rows=[],
        row_key="id",
        pagination={"rowsPerPage": 50},
    )
    table.on("rowClick", lambda event: _open_editor(event.args[1]))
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

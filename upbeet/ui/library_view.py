"""Library browse/edit view."""

from __future__ import annotations

from nicegui import ui

from upbeet.bootstrap import library

_COLUMNS = [
    {"name": "id", "label": "ID", "field": "id", "sortable": True},
    {"name": "title", "label": "Title", "field": "title", "sortable": True},
    {"name": "artist", "label": "Artist", "field": "artist", "sortable": True},
    {"name": "album", "label": "Album", "field": "album", "sortable": True},
    {"name": "year", "label": "Year", "field": "year", "sortable": True},
    {"name": "genres", "label": "Genres", "field": "genres", "sortable": True},
]

_EDITABLE_FIELDS = ("title", "artist", "album", "year", "genres")


def _format_genres(value: object) -> str:
    if isinstance(value, list):
        return "; ".join(str(v) for v in value)
    return str(value) if value else ""


def _item_to_row(item: object) -> dict[str, object]:
    return {
        "id": item.get("id"),
        "title": item.get("title") or "",
        "artist": item.get("artist") or "",
        "album": item.get("album") or "",
        "year": item.get("year") or "",
        "genres": _format_genres(item.get("genres")),
    }


def _run_query(query: str) -> list[dict[str, object]]:
    lib = library()
    return [_item_to_row(item) for item in lib.items(query)]


def _save_item(item_id: int, changes: dict[str, str]) -> None:
    lib = library()
    item = lib.get_item(item_id)
    if item is None:
        raise ValueError(f"Item {item_id} not found")
    for field, value in changes.items():
        item[field] = value
    item.try_write()
    item.store()


def _open_editor(row: dict[str, object]) -> None:
    item_id = int(row["id"])
    lib = library()
    item = lib.get_item(item_id)
    if item is None:
        ui.notify(f"Item {item_id} not found", type="negative")
        return

    changes: dict[str, str] = {}

    with ui.dialog() as dialog, ui.card().classes("w-96"):
        ui.label(f"Edit item {item_id}").classes("text-h6")
        inputs: dict[str, ui.input] = {}
        for field in _EDITABLE_FIELDS:
            value = item.get(field) or ""
            inputs[field] = ui.input(
                label=field.capitalize(),
                value=str(value),
            )

        def save() -> None:
            for field, input_ in inputs.items():
                new_value = input_.value
                if new_value != str(item.get(field) or ""):
                    changes[field] = new_value
            if changes:
                try:
                    _save_item(item_id, changes)
                    ui.notify("Saved", type="positive")
                except Exception as exc:  # noqa: BLE001
                    ui.notify(f"Save failed: {exc}", type="negative")
            dialog.close()

        with ui.row().classes("justify-end"):
            ui.button("Cancel", on_click=dialog.close)
            ui.button("Save", on_click=save)

    dialog.open()


def _set_genres_on_query(query: str, genres: str) -> int:
    lib = library()
    items = list(lib.items(query))
    if not items:
        return 0
    for item in items:
        item["genres"] = genres
        item.try_write()
        item.store()
    return len(items)


def _confirm_set_genres(query_input: ui.input, genres_input: ui.input) -> None:
    query = query_input.value
    genres = genres_input.value
    lib = library()
    matched = list(lib.items(query))

    with ui.dialog() as dialog, ui.card().classes("w-96"):
        ui.label("Set genres").classes("text-h6")
        ui.label(f'This will set genres to "{genres}" on {len(matched)} item(s).')

        def apply() -> None:
            try:
                count = _set_genres_on_query(query, genres)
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

    rows: list[dict[str, object]] = []
    table = ui.table(
        columns=_COLUMNS,
        rows=rows,
        row_key="id",
        pagination={"rowsPerPage": 50},
    )
    table.on("rowClick", lambda event: _open_editor(event.args[1]))

    query_input = ui.input(label="Query", value="").classes("w-full")

    def refresh() -> None:
        table.rows = _run_query(query_input.value)
        table.update()

    with ui.row().classes("q-gutter-sm items-center"):
        ui.button("Query", on_click=refresh)
        genres_input = ui.input(label="genres").classes("w-64")
        ui.button(
            "Set genres",
            on_click=lambda: _confirm_set_genres(query_input, genres_input),
        )

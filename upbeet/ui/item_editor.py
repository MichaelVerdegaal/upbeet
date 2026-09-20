"""Single-item edit dialog, opened from the library table."""

from __future__ import annotations

from collections.abc import Callable

from beets.library import Item
from nicegui import ui

from ..bootstrap import library
from ..items import EDITABLE_FIELDS, field_label, field_text, save_item
from ..suggestions import SUGGESTED_FIELDS, invalidate_suggestions, suggestions

__all__ = ["build_field_inputs", "open_editor"]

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


def build_field_inputs(
    item: Item, fields: tuple[str, ...] = EDITABLE_FIELDS
) -> dict[str, ui.input]:
    """Build one input per field in ``fields``, prefilled from ``item``.

    Shared by the library editor and the import view so both show the same
    labels, placeholders, hints, and autocomplete. Must be called inside a
    NiceGUI layout context; the inputs are added to it in the given order.

    Args:
        item: The item whose values prefill the inputs.
        fields: Which fields to render, defaulting to every editable field.
    """
    inputs: dict[str, ui.input] = {}
    for field in fields:
        inputs[field] = ui.input(
            label=field_label(field),
            value=field_text(item, field),
            placeholder=_PLACEHOLDERS.get(field),
            autocomplete=(suggestions(field) if field in SUGGESTED_FIELDS else None),
        ).classes("w-full")
        if field in _HINTS:
            inputs[field].tooltip(_HINTS[field])
    return inputs


def open_editor(
    row: dict[str, object],
    *,
    on_open: Callable[[], None],
    on_close: Callable[[], None],
    on_navigate: Callable[[int], dict[str, object] | None],
) -> None:
    """Open the editor on one row.

    Args:
        row: The table row to edit; only its ``id`` is read.
        on_open: Called once the dialog is up, so the view can stand its global
            keyboard shortcuts down.
        on_close: Called for every close (Save, Cancel, Esc, backdrop).
        on_navigate: Called with -1 or 1 to step to the adjacent row, returning
            that row, or ``None`` at either end.
    """
    item = library().get_item(int(row["id"]))
    if item is None:
        ui.notify(f"Item {row['id']} not found", type="negative")
        return

    on_open()

    with ui.dialog() as dialog, ui.card().classes("w-[40rem] max-w-full"):
        title_label = ui.label(f"Edit item {item['id']}").classes("text-h6")
        inputs = build_field_inputs(item)

        # The dialog stays open while the cursor moves between rows, so the item
        # being edited (and thus the baseline that ``save`` diffs against) is
        # rebound by ``load``.
        current = item

        def load(new_item: Item) -> None:
            nonlocal current
            current = new_item
            title_label.set_text(f"Edit item {new_item['id']}")
            for field, input_ in inputs.items():
                input_.set_value(field_text(new_item, field))

        def save() -> None:
            changes = {
                field: input_.value
                for field, input_ in inputs.items()
                if input_.value != field_text(current, field)
            }
            if changes:
                try:
                    save_item(int(current["id"]), changes)
                    if changes.keys() & set(SUGGESTED_FIELDS):
                        invalidate_suggestions()
                    ui.notify("Saved", type="positive")
                except Exception as exc:  # noqa: BLE001 - surfaced to the browser
                    ui.notify(f"Save failed: {exc}", type="negative")
            dialog.close()

        def navigate(delta: int) -> None:
            # Left/Right step to the adjacent row and reload the editor in place.
            # Unsaved edits in the current fields are dropped, same as Cancel.
            new_row = on_navigate(delta)
            if new_row is None:
                return
            new_item = library().get_item(int(new_row["id"]))
            if new_item is not None:
                load(new_item)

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

    dialog.on("hide", on_close)
    dialog.open()

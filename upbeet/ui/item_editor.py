"""Single-item edit dialog, opened from the library table."""

from __future__ import annotations

from collections.abc import Callable

from beets.library import Item
from nicegui import ui

from ..items import (
    DISPLAY_NAME_FIELDS,
    EDITABLE_FIELDS,
    field_label,
    field_text,
    save_item,
)
from ..services import Services
from ..suggestions import SUGGESTED_FIELDS, Suggestions

__all__ = ["build_editor_form", "changed_values", "open_editor"]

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
    "artist": (
        "Shown verbatim. Filled in from Artists, joined with ' & ', unless "
        "you set it here."
    ),
    "artists": (
        "Individual artists, separated by '; '. This is what players read to "
        "list each artist separately."
    ),
    "albumartist": (
        "Shown verbatim. Filled in from Album artists, joined with ' & ', "
        "unless you set it here."
    ),
    "albumartists": "Individual album artists, separated by '; '.",
    "genres": "One or more genres, separated by '; '.",
}

_KEY_HELP = "Ctrl+Enter saves. Page Up and Page Down open the previous and next row."


def _build_input(suggestions: Suggestions, item: Item, field: str) -> ui.input:
    field_input = ui.input(
        label=field_label(field),
        value=field_text(item, field),
        placeholder=_PLACEHOLDERS.get(field),
        autocomplete=(suggestions.get(field) if field in SUGGESTED_FIELDS else None),
    ).classes("w-full")
    if field in _HINTS:
        field_input.tooltip(_HINTS[field])
    return field_input


def build_editor_form(
    suggestions: Suggestions,
    item: Item,
    fields: tuple[str, ...] = EDITABLE_FIELDS,
    display_names: tuple[str, ...] = DISPLAY_NAME_FIELDS,
) -> dict[str, ui.input]:
    """Build the inputs for ``fields``, prefilled from ``item``.

    The library editor and the import prompts all build their form here, so a
    track shows the same labels, placeholders, hints, and autocomplete wherever
    it is edited. The display names sit in a closed section below the fields:
    they follow from the artists unless set on purpose. Must be called inside a
    NiceGUI layout context.

    Args:
        suggestions: Where the autocomplete values come from.
        item: The item whose values prefill the inputs.
        fields: Which main fields to render, defaulting to every editable one.
        display_names: Which display-name inputs to put in the closed section.

    Returns:
        Every input built, by field name, display names included.
    """
    inputs = {field: _build_input(suggestions, item, field) for field in fields}
    if display_names:
        with ui.expansion("Display names", icon="badge").classes("w-full"):
            for field in display_names:
                inputs[field] = _build_input(suggestions, item, field)
    return inputs


def changed_values(inputs: dict[str, ui.input], item: Item) -> dict[str, str]:
    """The inputs whose text no longer matches what ``item`` showed."""
    return {
        field: input_.value
        for field, input_ in inputs.items()
        if input_.value != field_text(item, field)
    }


def open_editor(
    services: Services,
    item_id: int,
    *,
    on_open: Callable[[], None],
    on_close: Callable[[], None],
    on_navigate: Callable[[int], int | None],
) -> None:
    """Open the editor on one item.

    Args:
        services: The library and suggestions the editor works on.
        item_id: The id of the item to edit.
        on_open: Called once the dialog is up, so the view can stand its global
            keyboard shortcuts down.
        on_close: Called for every close (Save, Cancel, Esc, backdrop).
        on_navigate: Called with -1 or 1 to step to the adjacent row, returning
            that row's item id, or ``None`` at either end.
    """
    lib = services.lib
    item = lib.get_item(item_id)
    if item is None:
        ui.notify(f"Item {item_id} not found", type="negative")
        return

    on_open()

    with ui.dialog() as dialog, ui.card().classes("w-[40rem] max-w-full"):
        title_label = ui.label(f"Edit item {item['id']}").classes("text-h6")
        ui.label(_KEY_HELP).classes("text-caption")
        inputs = build_editor_form(services.suggestions, item)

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
            changes = changed_values(inputs, current)
            if changes:
                try:
                    save_item(lib, int(current["id"]), changes)
                    ui.notify("Saved", type="positive")
                except Exception as exc:  # noqa: BLE001 - surfaced to the browser
                    ui.notify(f"Save failed: {exc}", type="negative")
            dialog.close()

        def navigate(delta: int) -> None:
            # Page Up/Down step to the adjacent row and reload the editor in
            # place. Unsaved edits in the current fields are dropped, same as
            # Cancel.
            new_id = on_navigate(delta)
            if new_id is None:
                return
            new_item = lib.get_item(new_id)
            if new_item is not None:
                load(new_item)

        # Ctrl+Enter (Cmd+Enter on macOS) saves from any field, so a power user
        # can edit and commit without reaching for the Save button. Page
        # Up/Down move between rows; the arrow keys stay with the text caret.
        for input_ in inputs.values():
            input_.on("keydown.ctrl.enter", save)
            input_.on("keydown.meta.enter", save)
            input_.on("keydown.page-up.prevent", lambda: navigate(-1))
            input_.on("keydown.page-down.prevent", lambda: navigate(1))

        with ui.row().classes("justify-end"):
            ui.button("Cancel", on_click=dialog.close)
            ui.button("Save", on_click=save)

    def closed() -> None:
        dialog.delete()
        on_close()

    dialog.on("hide", closed)
    dialog.open()

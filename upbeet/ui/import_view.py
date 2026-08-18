"""Interactive import view."""

from __future__ import annotations

from nicegui import ui


def import_view() -> None:
    """Render the import interface."""
    ui.label("Import").classes("text-h4")
    ui.input(label="Source folder")

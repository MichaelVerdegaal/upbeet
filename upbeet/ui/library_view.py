"""Library browse/edit view."""

from __future__ import annotations

from nicegui import ui


def library_view() -> None:
    """Render the library query/edit interface."""
    ui.label("Library").classes("text-h4")
    ui.input(label="Query")

"""NiceGUI entry point."""

from __future__ import annotations

from nicegui import ui

from upbeet.ui.import_view import import_view
from upbeet.ui.library_view import library_view


def main() -> None:
    """Build the top-level UI."""
    with ui.tabs().classes("w-full") as tabs:
        library_tab = ui.tab("Library")
        import_tab = ui.tab("Import")

    with ui.tab_panels(tabs, value=library_tab).classes("w-full"):
        with ui.tab_panel(library_tab):
            library_view()
        with ui.tab_panel(import_tab):
            import_view()


if __name__ in {"__main__", "__mp_main__"}:
    main()
    ui.run(host="0.0.0.0", port=8080, title="Upbeet")

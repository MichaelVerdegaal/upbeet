"""NiceGUI entry point."""

from __future__ import annotations

from loguru import logger
from nicegui import app, ui

# Absolute imports, unlike the rest of the package: with reload enabled
# NiceGUI re-imports this entry module as __mp_main__ with no package context,
# where relative imports raise ImportError and leave every request 404ing.
# Keeping them absolute means turning reload back on cannot break the app.
from upbeet.bootstrap import bootstrap
from upbeet.importing.runner import abort_current_session
from upbeet.logging_setup import setup_logging
from upbeet.ui.import_view import import_view
from upbeet.ui.library_view import library_view


def main() -> None:
    """Open the beets library and build the top-level UI."""
    setup_logging()
    logger.info("Starting Upbeet")
    bootstrap()

    # on_delete fires once the browser has failed to reconnect within
    # ui.run's reconnect_timeout, so a brief network drop does not abort an
    # import the way on_disconnect would.
    app.on_delete(abort_current_session)

    # Cap the width and center it: full-bleed controls are a long mouse
    # journey on a wide monitor.
    with ui.column().classes("mx-auto w-full max-w-screen-xl"):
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
    # reload spawns a second process that re-runs bootstrap() and watches the
    # source tree, neither of which a container wants.
    ui.run(host="0.0.0.0", port=8080, title="Upbeet", dark=True, reload=False)

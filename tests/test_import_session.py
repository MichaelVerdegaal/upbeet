"""Tests for UpbeetImportSession against a real beets library.

These create a self-contained beets library, import a generated audio file with
``choose_item`` answered from a second thread, and query the same ``Library``
while the session runs.
"""

from __future__ import annotations

import queue
import sys
import threading
import time
from pathlib import Path
from typing import Any

from beets import importer, plugins
from beets.library import Library

from upbeet.importing.overrides import import_config
from upbeet.importing.session import UpbeetImportSession

from .helpers import bootstrap_temp_library, make_silent_mp3, needs_ffmpeg


def _bootstrap_temp(tmp: Path) -> tuple[Library, Path]:
    """Bootstrap a library under ``tmp``, returning it and the inbox directory."""
    config = f"""\
directory: {(tmp / "library").as_posix()}
library: {(tmp / "library.db").as_posix()}

import:
  copy: yes
  move: no
  singletons: yes
  autotag: no

plugins:
  - musicbrainz
  - chroma
  - fromfilename
  - scrub

chroma:
  auto: no
"""
    return bootstrap_temp_library(tmp / "config", config), tmp / "_inbox"


def _run_session_with_choices(session: UpbeetImportSession, choice: Any) -> None:
    """Run the session, answering every prompt until it reports completion."""

    def choice_thread() -> None:
        while True:
            task = session.to_ui.get()
            if task is None:
                return
            if isinstance(task, tuple):
                session.from_ui.put(importer.DuplicateAction.SKIP)
            else:
                session.from_ui.put(choice)

    thread = threading.Thread(target=choice_thread, daemon=True)
    thread.start()
    with import_config(singletons=True, autotag=False):
        session.run()
    thread.join(timeout=2)


def test_bootstrap_loads_plugins(tmp_path: Path) -> None:
    _bootstrap_temp(tmp_path)
    plugin_names = {type(p).__name__ for p in plugins.find_plugins()}
    assert "MusicBrainzPlugin" in plugin_names
    assert "AcoustidPlugin" in plugin_names
    assert "FromFilenamePlugin" in plugin_names
    assert "ScrubPlugin" in plugin_names


@needs_ffmpeg
def test_stubbed_import_as_is(tmp_path: Path) -> None:
    lib, inbox_dir = _bootstrap_temp(tmp_path)
    make_silent_mp3(inbox_dir / "Artist - Track.mp3")

    assert len(list(lib.items(""))) == 0

    query_results: list[int] = []

    def query_thread() -> None:
        for _ in range(10):
            try:
                query_results.append(len(list(lib.items(""))))
            except Exception as exc:  # noqa: BLE001
                query_results.append(-1)
                sys.stderr.write(f"query failed: {exc}\n")
            time.sleep(0.05)

    session = UpbeetImportSession(lib, [inbox_dir], queue.Queue(), queue.Queue())

    query = threading.Thread(target=query_thread, daemon=True)
    query.start()
    _run_session_with_choices(session, importer.Action.ASIS)
    query.join(timeout=2)

    assert len(list(lib.items(""))) == 1
    assert any(count >= 0 for count in query_results)
    assert not (inbox_dir / "Artist - Track.mp3").exists()
    assert len(list((tmp_path / "library").rglob("*.mp3"))) == 1


if __name__ == "__main__":
    import pytest

    pytest.main([__file__, "-v"])

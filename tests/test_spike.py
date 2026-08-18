"""Milestone 1 spike: bootstrap beets and run a stubbed import session.

This test creates a self-contained beets library, imports a generated audio
file with ``choose_item`` stubbed to ``Action.ASIS``, and queries the same
``Library`` from a second thread while the session runs.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

import beets
from beets import importer, plugins

from upbeet import bootstrap as bootstrap_module
from upbeet.bootstrap import bootstrap
from upbeet.importing.overrides import import_config
from upbeet.importing.session import UpbeetImportSession


class _CaptureQueue:
    def __init__(self) -> None:
        self.items: list[Any] = []
        self.lock = threading.Lock()

    def put(self, item: Any) -> None:
        with self.lock:
            self.items.append(item)

    def get(self) -> Any:
        while True:
            with self.lock:
                if self.items:
                    return self.items.pop(0)
            time.sleep(0.05)


def _make_silent_mp3(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=44100:cl=mono",
            "-t",
            "1",
            "-acodec",
            "libmp3lame",
            "-q:a",
            "9",
            str(path),
        ],
        check=True,
        capture_output=True,
    )


def _write_config(config_dir: Path, library_dir: Path, db_path: Path) -> None:
    config_dir.mkdir(parents=True, exist_ok=True)
    config = f"""\
directory: {library_dir.as_posix()}
library: {db_path.as_posix()}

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
    (config_dir / "config.yaml").write_text(config, encoding="utf-8")


def _bootstrap_temp(tmp: Path) -> object:
    config_dir = tmp / "config"
    library_dir = tmp / "library"
    inbox_dir = tmp / "_inbox"
    db_path = tmp / "library.db"
    _write_config(config_dir, library_dir, db_path)

    os.environ["BEETSDIR"] = str(config_dir)
    beets.config.clear()
    beets.config.read()
    plugins._instances.clear()
    bootstrap_module._library = None

    return bootstrap(), inbox_dir


def _run_session_with_choices(
    session: UpbeetImportSession,
    choice: object,
) -> None:
    to_ui = session.to_ui
    from_ui = session.from_ui

    def choice_thread() -> None:
        while True:
            item = to_ui.get()
            if item is None:
                return
            if isinstance(item, tuple):
                from_ui.put(importer.DuplicateAction.SKIP)
            else:
                from_ui.put(choice)

    thread = threading.Thread(target=choice_thread, daemon=True)
    thread.start()
    with import_config(singletons=True, autotag=False):
        session.run()
    thread.join(timeout=2)


def test_bootstrap_loads_plugins() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="upbeet-spike-"))
    try:
        lib, _ = _bootstrap_temp(tmp)
        plugin_names = {type(p).__name__ for p in plugins.find_plugins()}
        assert "MusicBrainzPlugin" in plugin_names
        assert "AcoustidPlugin" in plugin_names
        assert "FromFilenamePlugin" in plugin_names
        assert "ScrubPlugin" in plugin_names
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_stubbed_import_as_is() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="upbeet-spike-"))
    try:
        lib, inbox_dir = _bootstrap_temp(tmp)
        audio_file = inbox_dir / "Artist - Track.mp3"
        _make_silent_mp3(audio_file)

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

        to_ui = _CaptureQueue()
        from_ui = _CaptureQueue()
        session = UpbeetImportSession(lib, [inbox_dir], to_ui, from_ui)

        query = threading.Thread(target=query_thread, daemon=True)
        query.start()
        _run_session_with_choices(session, importer.Action.ASIS)
        query.join(timeout=2)

        items = list(lib.items(""))
        assert len(items) == 1
        assert any(count >= 0 for count in query_results)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    import pytest

    pytest.main([__file__, "-v"])

"""Tests for the import session lifecycle."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest

from upbeet.importing import runner

from .helpers import bootstrap_temp_library


def test_failed_thread_start_releases_the_session(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """_run_session is what clears _current, so a thread that never starts
    would otherwise leave every later import reporting one already running."""
    config = f"""\
directory: {(tmp_path / "library").as_posix()}
library: {(tmp_path / "library.db").as_posix()}
"""
    lib = bootstrap_temp_library(tmp_path / "config", config)

    def refuse_to_start(self: threading.Thread) -> None:
        raise RuntimeError("can't start new thread")

    monkeypatch.setattr(threading.Thread, "start", refuse_to_start)
    with pytest.raises(RuntimeError, match="can't start new thread"):
        runner.start_import(lib, [tmp_path / "inbox"])

    assert runner.current_session() is None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

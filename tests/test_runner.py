"""Tests for the import session lifecycle."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest

from upbeet.importing.runner import ImportRunner
from upbeet.importing.session import UpbeetImportSession

from .helpers import bootstrap_temp_library


def test_failed_thread_start_leaves_no_session(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A session whose thread never started would never finish, and every
    later import would report one already running."""
    config = f"""\
directory: {(tmp_path / "library").as_posix()}
library: {(tmp_path / "library.db").as_posix()}
"""
    runner = ImportRunner(bootstrap_temp_library(tmp_path / "config", config))

    def refuse_to_start(self: threading.Thread) -> None:
        raise RuntimeError("can't start new thread")

    monkeypatch.setattr(threading.Thread, "start", refuse_to_start)
    with pytest.raises(RuntimeError, match="can't start new thread"):
        runner.start([tmp_path / "inbox"])

    assert runner.session is None


def test_second_start_is_refused_while_one_runs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = f"""\
directory: {(tmp_path / "library").as_posix()}
library: {(tmp_path / "library.db").as_posix()}
"""
    runner = ImportRunner(bootstrap_temp_library(tmp_path / "config", config))
    release = threading.Event()
    monkeypatch.setattr(UpbeetImportSession, "run", lambda self: release.wait(5))

    session = runner.start([tmp_path])
    try:
        assert runner.session is session
        with pytest.raises(RuntimeError, match="already running"):
            runner.start([tmp_path])
    finally:
        release.set()

    # The thread marks the session finished once run() returns, and the next
    # start is accepted.
    for _ in range(100):
        if session.finished:
            break
        time.sleep(0.02)
    assert session.finished
    assert runner.start([tmp_path]) is not session

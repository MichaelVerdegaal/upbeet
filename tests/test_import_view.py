"""In-process tests for the interactive import view's poll loop.

These drive the real page with nicegui's test client and stub the running
session, so the queue -> poll -> render -> choice hand-off is exercised without
running a real beets import (tests/test_import_session.py covers the pipeline).
The stub is what a browser hitting the "Import running..." hang could not get
past: a task sitting on ``to_ui`` that the poll timer has to pick up and render.
"""

from __future__ import annotations

import queue
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from beets import importer
from nicegui.testing import User

from upbeet.ui import import_view


class _StubSession:
    """Only the two queues the poll loop and the choice buttons touch."""

    def __init__(self) -> None:
        self.to_ui: queue.Queue[Any] = queue.Queue()
        self.from_ui: queue.Queue[Any] = queue.Queue()


def _stub_task(artist: str, title: str) -> SimpleNamespace:
    """A stand-in for the SingletonImportTask fields ``_render_task`` reads."""
    return SimpleNamespace(
        item=SimpleNamespace(artist=artist, title=title, album=""),
        candidates=[],
    )


async def test_prompt_renders_and_choice_routes_back(
    temp_library: Path,
    user: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = _StubSession()
    monkeypatch.setattr(import_view, "current_session", lambda: session)
    session.to_ui.put(_stub_task("FACE 2 FACE", "BAD BOOMBOX"))

    await user.open("/")
    await user.should_see("Current file", retries=50)
    await user.should_see("No candidates")
    await user.should_see("As-is")

    user.find("As-is").click()
    assert session.from_ui.get(timeout=1) is importer.Action.ASIS


async def test_completion_reports_finished(
    temp_library: Path,
    user: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = _StubSession()
    monkeypatch.setattr(import_view, "current_session", lambda: session)
    session.to_ui.put(None)  # the completion sentinel run() puts last

    await user.open("/")
    await user.should_see("Import finished.", retries=50)

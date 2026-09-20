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
from beets.library import Item
from nicegui import ui
from nicegui.testing import User

from upbeet.ui import import_view


class _StubSession:
    """Only the queues and counters the poll loop and choice buttons touch."""

    def __init__(self) -> None:
        self.to_ui: queue.Queue[Any] = queue.Queue()
        self.from_ui: queue.Queue[Any] = queue.Queue()
        self.total = 0
        self.tagged = 0


def _stub_task(artist: str, title: str) -> SimpleNamespace:
    """A stand-in for the SingletonImportTask fields ``_render_task`` reads.

    The item is a real beets ``Item`` so the field editor can read and mutate
    it the way an ASIS-with-edits import does.
    """
    return SimpleNamespace(
        item=Item(artist=artist, title=title, album=""),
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
    await user.should_see("Import as-is")

    user.find("Import as-is").click()
    assert session.from_ui.get(timeout=1) is importer.Action.ASIS


async def test_edit_fields_mutates_item_and_imports_asis(
    temp_library: Path,
    user: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = _StubSession()
    monkeypatch.setattr(import_view, "current_session", lambda: session)
    task = _stub_task("Unknown", "untitled")
    session.to_ui.put(task)

    await user.open("/")
    # The edit panel is open by default when there are no candidates.
    await user.should_see("Import with edits", retries=50)

    user.find("Title").type(" - live")
    user.find("Import with edits").click()

    assert session.from_ui.get(timeout=1) is importer.Action.ASIS
    assert task.item.title == "untitled - live"


async def test_edit_only_needs_artists_and_derives_display_name(
    temp_library: Path,
    user: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = _StubSession()
    monkeypatch.setattr(import_view, "current_session", lambda: session)
    task = _stub_task("P Money", "Gunfingers")
    session.to_ui.put(task)

    await user.open("/")
    await user.should_see("Import with edits", retries=50)

    user.find(kind=ui.input, content="Artists").type("P Money; JME; Wiley")
    user.find("Import with edits").click()

    assert session.from_ui.get(timeout=1) is importer.Action.ASIS
    assert task.item["artists"] == ["P Money", "JME", "Wiley"]
    assert task.item["artist"] == "P Money & JME & Wiley"


async def test_counts_show_tagged_and_remaining(
    temp_library: Path,
    user: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = _StubSession()
    session.total = 5
    session.tagged = 2
    monkeypatch.setattr(import_view, "current_session", lambda: session)

    await user.open("/")
    await user.should_see("Tagged this session: 2", retries=50)
    await user.should_see("Remaining: 3")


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

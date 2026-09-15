"""Fixtures for the in-process UI tests.

The ``user`` fixture drives the real :func:`upbeet.ui.main.build_ui` page with
nicegui's test client: no browser and no server, but the real element tree and
the real ``ui.timer`` poll loop, so the import view can be exercised the way a
browser would drive it.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from nicegui.testing import User
from nicegui.testing.user_simulation import user_simulation

from upbeet.suggestions import invalidate_suggestions
from upbeet.ui.main import build_ui

from .helpers import bootstrap_temp_library


@pytest.fixture
def temp_library(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Bootstrap an empty temp library and return its ``_inbox`` directory.

    ``build_ui`` reads the library as its views build, so one has to exist
    before a page opens. ``UPBEET_MUSIC_DIR`` anchors the import view's source
    input at the inbox.
    """
    music_dir = tmp_path / "music"
    inbox = music_dir / "_inbox"
    inbox.mkdir(parents=True)
    (tmp_path / "library").mkdir()
    monkeypatch.setenv("UPBEET_MUSIC_DIR", str(music_dir))

    config = f"""\
directory: {(tmp_path / "library").as_posix()}
library: {(tmp_path / "library.db").as_posix()}

import:
  copy: yes
  move: no
  singletons: yes
  autotag: no

plugins: []
"""
    bootstrap_temp_library(tmp_path / "config", config)
    invalidate_suggestions()
    return inbox


@pytest.fixture
async def user() -> AsyncGenerator[User]:
    """A nicegui test client bound to the real ``build_ui`` page."""
    async with user_simulation(root=build_ui) as simulated_user:
        yield simulated_user

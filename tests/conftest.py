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

from upbeet.services import Services
from upbeet.ui.main import build_ui

from .helpers import bootstrap_temp_library


@pytest.fixture
def temp_library(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Services:
    """Bootstrap an empty temp library and return the services around it.

    ``UPBEET_MUSIC_DIR`` anchors the import view's source input at the
    ``_inbox`` directory, which exists under ``tmp_path / "music"``.
    """
    music_dir = tmp_path / "music"
    (music_dir / "_inbox").mkdir(parents=True)
    (tmp_path / "library").mkdir()
    monkeypatch.setenv("UPBEET_MUSIC_DIR", str(music_dir))

    config = f"""\
directory: {(tmp_path / "library").as_posix()}
library: {(tmp_path / "library.db").as_posix()}

paths:
  default: $artist/$title
  singleton: $artist/$title

import:
  copy: yes
  move: no
  singletons: yes
  autotag: no

plugins: []
"""
    lib = bootstrap_temp_library(tmp_path / "config", config)
    return Services.for_library(lib)


@pytest.fixture
async def user(temp_library: Services) -> AsyncGenerator[User]:
    """A nicegui test client bound to the real ``build_ui`` page."""
    async with user_simulation(root=lambda: build_ui(temp_library)) as simulated_user:
        yield simulated_user

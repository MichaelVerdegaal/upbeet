"""Shared setup for the tests that need a real beets library on disk."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import beets
import mediafile
import pytest
from beets import plugins
from beets.library import Library
from nicegui import ui
from nicegui.element import Element
from nicegui.testing import User

from upbeet import bootstrap as bootstrap_module
from upbeet.bootstrap import bootstrap

needs_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None,
    reason="ffmpeg generates the audio fixtures; see .claude/hooks/session-start.sh",
)


def make_silent_mp3(path: Path) -> None:
    """Write one second of silence, so beets has a real file to read."""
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


def make_tagged_mp3(path: Path, *, artist: str, title: str, album: str = "") -> None:
    """Write a silent mp3 carrying the given tags."""
    make_silent_mp3(path)
    tagged = mediafile.MediaFile(path)
    tagged.artist = artist
    tagged.title = title
    tagged.album = album
    tagged.save()


def bootstrap_temp_library(config_dir: Path, config: str) -> Library:
    """Point beets at ``config`` and bootstrap a library from it.

    beets caches the config and its plugin instances process-wide, and
    ``bootstrap`` caches the Library on top of that, so all three are reset
    first: otherwise the second test in a run gets the first one's library.
    """
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "config.yaml").write_text(config, encoding="utf-8")

    os.environ["BEETSDIR"] = str(config_dir)
    beets.config.clear()
    beets.config.read()
    plugins._instances.clear()
    bootstrap_module._library = None
    return bootstrap()


def fire(element: Element, event_type: str, args: object) -> None:
    """Deliver a browser event to the handler an element registered for it.

    The test client has no Vue to emit events such as a table's ``rowClick`` or
    ``request``, so this hands the server side the message the browser would.
    """
    listener = next(
        listener
        for listener in element._event_listeners.values()
        if listener.type == event_type
    )
    element._handle_event({"listener_id": listener.id, "args": args})


def press(user: User, key: str) -> None:
    """Send a keydown for ``key`` to the page's keyboard element."""
    user.find(kind=ui.keyboard).trigger(
        "key",
        {
            "action": "keydown",
            "repeat": False,
            "altKey": False,
            "ctrlKey": False,
            "metaKey": False,
            "shiftKey": False,
            "key": key,
            "code": key,
            "location": 0,
        },
    )

"""Shared setup for the tests that need a real beets library on disk."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import beets
import pytest
from beets import plugins
from beets.library import Library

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

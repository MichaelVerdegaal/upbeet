"""Tests for the library browse/edit view."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import beets
from beets import plugins
from beets.library import Item

from upbeet import bootstrap as bootstrap_module
from upbeet.bootstrap import bootstrap
from upbeet.ui.library_view import _run_query, _save_item, _set_genres_on_query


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

paths:
  default: $artist/$title
  singleton: $artist/$title

plugins:
  - musicbrainz
"""
    (config_dir / "config.yaml").write_text(config, encoding="utf-8")


def test_query_and_edit_existing_item() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="upbeet-library-"))
    try:
        config_dir = tmp / "config"
        library_dir = tmp / "library"
        db_path = tmp / "library.db"
        _write_config(config_dir, library_dir, db_path)

        os.environ["BEETSDIR"] = str(config_dir)
        beets.config.clear()
        beets.config.read()
        plugins._instances.clear()
        bootstrap_module._library = None

        lib = bootstrap()
        # _save_item writes tags and moves the file, so the item needs a real
        # file inside the library directory.
        source = library_dir / "Artist" / "Old Title.mp3"
        _make_silent_mp3(source)
        item = Item.from_path(str(source))
        item.artist = "Artist"
        item.title = "Old Title"
        item.album = "Album"
        item.year = 2024
        item.genres = "Rock"
        lib.add(item)

        rows = _run_query("")
        assert len(rows) == 1
        assert rows[0]["title"] == "Old Title"

        _save_item(int(item.id), {"title": "New Title"})
        rows = _run_query("")
        assert rows[0]["title"] == "New Title"

        # The path template uses $title, so beets relocates the file.
        moved = library_dir / "Artist" / "New Title.mp3"
        assert moved.exists()
        assert not source.exists()
        assert Path(os.fsdecode(lib.get_item(item.id).path)) == moved
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_set_genres_on_query() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="upbeet-library-"))
    try:
        config_dir = tmp / "config"
        library_dir = tmp / "library"
        db_path = tmp / "library.db"
        _write_config(config_dir, library_dir, db_path)

        os.environ["BEETSDIR"] = str(config_dir)
        beets.config.clear()
        beets.config.read()
        plugins._instances.clear()
        bootstrap_module._library = None

        lib = bootstrap()
        for title in ("Track One", "Track Two"):
            item = Item(
                db=lib,
                title=title,
                artist="Artist",
                album="Album",
                year=2024,
                genres="Rock",
            )
            item.add()

        count, write_failures = _set_genres_on_query("", "Hip-Hop; Spanish Hip-Hop")
        assert count == 2
        # These fixtures have no backing files, so every tag write fails.
        assert write_failures == 2

        rows = _run_query("")
        assert {row["genres"] for row in rows} == {"Hip-Hop; Spanish Hip-Hop"}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    import pytest

    pytest.main([__file__, "-v"])

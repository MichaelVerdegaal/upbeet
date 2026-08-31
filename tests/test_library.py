"""Tests for the library browse/edit view."""

from __future__ import annotations

import os
from pathlib import Path

from beets.library import Item, Library

from upbeet.suggestions import (
    album_suggestions,
    albumartist_suggestions,
    invalidate_suggestions,
)
from upbeet.ui.library_view import _run_query, _save_item, _set_genres_on_query

from .helpers import bootstrap_temp_library, make_silent_mp3, needs_ffmpeg


def _bootstrap_temp(tmp: Path) -> tuple[Library, Path]:
    """Bootstrap a library under ``tmp``, returning it and its music directory."""
    library_dir = tmp / "library"
    config = f"""\
directory: {library_dir.as_posix()}
library: {(tmp / "library.db").as_posix()}

paths:
  default: $artist/$title
  singleton: $artist/$title

plugins:
  - musicbrainz
"""
    return bootstrap_temp_library(tmp / "config", config), library_dir


@needs_ffmpeg
def test_query_and_edit_existing_item(tmp_path: Path) -> None:
    lib, library_dir = _bootstrap_temp(tmp_path)

    # _save_item writes tags and moves the file, so the item needs a real
    # file inside the library directory.
    source = library_dir / "Artist" / "Old Title.mp3"
    make_silent_mp3(source)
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


def test_set_genres_on_query(tmp_path: Path) -> None:
    lib, _ = _bootstrap_temp(tmp_path)
    for title in ("Track One", "Track Two"):
        Item(
            db=lib,
            title=title,
            artist="Artist",
            album="Album",
            year=2024,
            genres="Rock",
        ).add()

    count, write_failures = _set_genres_on_query("", "Hip-Hop; Spanish Hip-Hop")
    assert count == 2
    # These fixtures have no backing files, so every tag write fails.
    assert write_failures == 2

    rows = _run_query("")
    assert {row["genres"] for row in rows} == {"Hip-Hop; Spanish Hip-Hop"}


def test_albumartist_edit_and_suggestions(tmp_path: Path) -> None:
    lib, _ = _bootstrap_temp(tmp_path)
    # A DJ set filed under a festival presenter: artist is the performer,
    # albumartist is the festival, album is the festival edition.
    Item(
        db=lib,
        title="Ceeya & Nemesis at Let It Roll 2024",
        artist="Ceeya & Nemesis",
        albumartist="Let It Roll",
        album="Let It Roll 2024",
        year=2024,
    ).add()

    rows = _run_query("")
    assert rows[0]["albumartist"] == "Let It Roll"

    # Suggestions read straight from the library, so the values just added
    # show up once the cache is rebuilt.
    invalidate_suggestions()
    assert album_suggestions() == ["Let It Roll 2024"]
    assert albumartist_suggestions() == ["Let It Roll"]


if __name__ == "__main__":
    import pytest

    pytest.main([__file__, "-v"])

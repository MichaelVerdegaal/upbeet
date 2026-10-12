"""Tests for reading and writing library items."""

from __future__ import annotations

import os
from pathlib import Path

import mediafile
from beets.library import Item, Library

from upbeet.items import (
    apply_edits,
    field_text,
    filter_rows,
    query_rows,
    save_item,
    set_genres,
)
from upbeet.suggestions import Suggestions

from .helpers import bootstrap_temp_library, make_silent_mp3, needs_ffmpeg


def test_apply_edits_derives_display_artist() -> None:
    item = Item(artist="P Money", title="Gunfingers")
    apply_edits(item, {"artists": "P Money; JME; Wiley", "title": "Gunfingers"})

    assert item["artists"] == ["P Money", "JME", "Wiley"]
    assert item["artist"] == "P Money & JME & Wiley"


def test_apply_edits_keeps_display_artist_when_multi_cleared() -> None:
    # A blank Artists field must not wipe an artist the file already carries.
    item = Item(artist="P Money", title="Gunfingers")
    apply_edits(item, {"artists": "", "title": "Gunfingers (live)"})

    assert item["artist"] == "P Money"
    assert item["title"] == "Gunfingers (live)"


def test_apply_edits_explicit_display_name_wins() -> None:
    item = Item(artist="Alice", title="Sunshine")
    apply_edits(
        item,
        {"artists": "Alice; Bob", "artist": "Alice feat. Bob", "title": "Sunshine"},
    )

    assert item["artists"] == ["Alice", "Bob"]
    assert item["artist"] == "Alice feat. Bob"


def test_apply_edits_keeps_a_hand_set_display_name() -> None:
    # "Alice feat. Bob" was typed by someone; changing the artists later must
    # not replace it with "Alice & Bob".
    item = Item(artist="Alice feat. Bob", title="Sunshine")
    item["artists"] = ["Alice", "Bob"]
    apply_edits(item, {"artists": "Alice; Bob; Carol", "title": "Sunshine"})

    assert item["artists"] == ["Alice", "Bob", "Carol"]
    assert item["artist"] == "Alice feat. Bob"


def test_apply_edits_ignores_unchanged_display_name() -> None:
    # The form hands back the display name it was filled with. That is not an
    # edit, so it must not undo the one derived from the artists just changed.
    item = Item(artist="Alice", title="Sunshine")
    apply_edits(item, {"artists": "Alice; Bob", "artist": "Alice", "title": "Sunshine"})

    assert item["artist"] == "Alice & Bob"


def test_field_text_falls_back_to_display_name() -> None:
    # A file with no ARTISTS tag still shows its artist rather than a blank cell.
    item = Item(artist="Alice", albumartist="Bob")
    assert field_text(item, "artists") == "Alice"
    assert field_text(item, "albumartists") == "Bob"

    item["artists"] = ["Alice", "Carol"]
    assert field_text(item, "artists") == "Alice; Carol"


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


def test_filter_rows_no_genre_keeps_only_untagged() -> None:
    rows = [
        {"id": 1, "genres": "Rock"},
        {"id": 2, "genres": ""},
        {"id": 3, "genres": "Jazz; Rock"},
    ]

    kept = filter_rows(rows, genres=None, no_genre=True)
    assert [row["id"] for row in kept] == [2]

    # The no-genre mode wins over a chosen genre: an untagged row can't match.
    kept = filter_rows(rows, genres=["Rock"], no_genre=True)
    assert [row["id"] for row in kept] == [2]


def test_filter_rows_positive_genre_match() -> None:
    rows = [
        {"id": 1, "genres": "Rock"},
        {"id": 2, "genres": ""},
        {"id": 3, "genres": "Jazz; Rock"},
    ]

    # No filter at all keeps everything.
    assert filter_rows(rows, genres=None, no_genre=False) == rows
    assert filter_rows(rows, genres=[], no_genre=False) == rows

    kept = filter_rows(rows, genres=["Rock"], no_genre=False)
    assert [row["id"] for row in kept] == [1, 3]


def test_row_keeps_id_and_year_numeric(tmp_path: Path) -> None:
    # The table sorts these two columns numerically and keys its rows on id, so
    # they must stay integers while every other column is display text.
    lib, _ = _bootstrap_temp(tmp_path)
    Item(db=lib, title="Sunshine", artist="Alice", year=2024, genres="Techno").add()

    row = query_rows(lib, "")[0]
    assert isinstance(row["id"], int)
    assert row["year"] == 2024
    assert row["genres"] == "Techno"


@needs_ffmpeg
def test_query_and_edit_existing_item(tmp_path: Path) -> None:
    lib, library_dir = _bootstrap_temp(tmp_path)

    # save_item writes tags and moves the file, so the item needs a real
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

    rows = query_rows(lib, "")
    assert len(rows) == 1
    assert rows[0]["title"] == "Old Title"

    save_item(lib, int(item.id), {"title": "New Title"})
    rows = query_rows(lib, "")
    assert rows[0]["title"] == "New Title"

    # The path template uses $title, so beets relocates the file.
    moved = library_dir / "Artist" / "New Title.mp3"
    assert moved.exists()
    assert not source.exists()
    assert Path(os.fsdecode(lib.get_item(item.id).path)) == moved


def testset_genres(tmp_path: Path) -> None:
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

    ids = [int(item.id) for item in lib.items("")]
    count, write_failures = set_genres(lib, ids, "Hip-Hop; Spanish Hip-Hop")
    assert count == 2
    # These fixtures have no backing files, so every tag write fails.
    assert write_failures == 2

    rows = query_rows(lib, "")
    assert {row["genres"] for row in rows} == {"Hip-Hop; Spanish Hip-Hop"}


def test_set_genres_targets_only_given_ids(tmp_path: Path) -> None:
    # The bug being fixed: "Set genres" hit the whole library instead of the
    # rows in view. Passing explicit ids must leave every other item untouched.
    lib, _ = _bootstrap_temp(tmp_path)
    kept = Item(db=lib, title="Keep", artist="A", album="X", genres="Rock")
    kept.add()
    changed = Item(db=lib, title="Change", artist="B", album="Y", genres="Rock")
    changed.add()

    count, _ = set_genres(lib, [int(changed.id)], "Jazz")
    assert count == 1

    by_title = {row["title"]: row["genres"] for row in query_rows(lib, "")}
    assert by_title == {"Keep": "Rock", "Change": "Jazz"}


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

    rows = query_rows(lib, "")
    assert rows[0]["albumartists"] == "Let It Roll"

    suggestions = Suggestions(lib)
    assert suggestions.get("album") == ["Let It Roll 2024"]
    assert suggestions.get("albumartist") == ["Let It Roll"]


def test_suggestions_follow_library_changes(tmp_path: Path) -> None:
    lib, _ = _bootstrap_temp(tmp_path)
    suggestions = Suggestions(lib)
    assert suggestions.get("genres") == []

    # Nothing tells the cache about this write: it notices the library moved on.
    Item(db=lib, title="Sunshine", artist="Alice", genres="Techno; House").add()
    assert suggestions.get("genres") == ["House", "Techno"]

    item = lib.items("").get()
    item["genres"] = "Ambient"
    item.store()
    assert suggestions.get("genres") == ["Ambient"]


@needs_ffmpeg
def test_multi_valued_artists_written_to_file(tmp_path: Path) -> None:
    lib, library_dir = _bootstrap_temp(tmp_path)

    # A real file is required: the point of the multi-valued fields is the tag
    # actually written to disk, which a fixture without a backing file can't
    # exercise.
    source = library_dir / "Alice" / "Sunshine.mp3"
    make_silent_mp3(source)
    item = Item.from_path(str(source))
    item.artist = "Alice"
    item.title = "Sunshine"
    item.album = "Brighter Days"
    lib.add(item)

    # Editing the plural fields with beets' "; " delimiter, exactly as the
    # editor hands them over: a single joined string per field.
    save_item(
        lib,
        int(item.id),
        {
            "artist": "Alice feat. Bob",
            "artists": "Alice; Bob",
            "albumartists": "Alice; Bob",
        },
    )

    rows = query_rows(lib, "")
    assert rows[0]["artists"] == "Alice; Bob"
    assert rows[0]["albumartists"] == "Alice; Bob"

    # The singular tag stays a single string; the plural tags are written as
    # true multi-valued tags, which is what a player reads to split artists.
    written = mediafile.MediaFile(os.fsdecode(lib.get_item(item.id).path))
    assert written.artist == "Alice feat. Bob"
    assert written.artists == ["Alice", "Bob"]
    assert written.albumartists == ["Alice", "Bob"]

    suggestions = Suggestions(lib)
    assert suggestions.get("artists") == ["Alice", "Bob"]
    assert suggestions.get("albumartists") == ["Alice", "Bob"]

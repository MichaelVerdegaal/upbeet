"""In-process tests for the library page: browsing, filtering, and bulk genres."""

from __future__ import annotations

from pathlib import Path

from beets.library import Item
from nicegui import ui
from nicegui.testing import User

from upbeet.items import NO_GENRE
from upbeet.services import Services

from .helpers import fire, make_tagged_mp3, needs_ffmpeg, press


def _add_songs(services: Services) -> None:
    for title, genres in (("Sunshine", "Rock"), ("Rain", ""), ("Fog", "")):
        Item(
            db=services.lib, title=title, artist="Alice", genres=genres, album="Days"
        ).add()


def _genre_filter(user: User) -> ui.select:
    return user.find(kind=ui.select, content="Genre").elements.pop()


def _table(user: User) -> ui.table:
    return user.find(ui.table).elements.pop()


async def test_table_shows_artists_and_a_summary(
    temp_library: Services, user: User
) -> None:
    _add_songs(temp_library)

    await user.open("/")
    await user.should_see("3 tracks")

    table = _table(user)
    assert [column["name"] for column in table.columns] == [
        "id",
        "title",
        "artists",
        "albumartists",
        "album",
        "year",
        "genres",
    ]
    assert {row["title"] for row in table.rows} == {"Sunshine", "Rain", "Fog"}
    # A file with only a display name still shows its artist.
    assert {row["artists"] for row in table.rows} == {"Alice"}


async def test_query_narrows_the_table(temp_library: Services, user: User) -> None:
    _add_songs(temp_library)

    await user.open("/")
    user.find(kind=ui.input, content="Search").type("title:Rain")
    user.find(kind=ui.button, content="Search").click()

    await user.should_see("1 track")
    assert [row["title"] for row in _table(user).rows] == ["Rain"]


async def test_table_is_given_one_page_and_the_full_count(
    temp_library: Services, user: User
) -> None:
    for number in range(75):
        Item(db=temp_library.lib, title=f"Song {number:02}", artist="Alice").add()

    await user.open("/")
    await user.should_see("75 tracks")

    table = _table(user)
    assert len(table.rows) == 50
    assert table.pagination["rowsNumber"] == 75

    # Quasar asks for the next page rather than slicing the rows itself.
    fire(
        table,
        "request",
        {"pagination": {"page": 2, "rowsPerPage": 50, "sortBy": None}},
    )
    assert len(table.rows) == 25
    assert table.pagination["page"] == 2

    fire(
        table,
        "request",
        {
            "pagination": {
                "page": 1,
                "rowsPerPage": 50,
                "sortBy": "title",
                "descending": True,
            }
        },
    )
    assert table.rows[0]["title"] == "Song 74"


async def test_set_genres_applies_to_the_shown_songs_only(
    temp_library: Services, user: User
) -> None:
    _add_songs(temp_library)

    await user.open("/")
    _genre_filter(user).set_value([NO_GENRE])

    user.find("Set genres on 2 tracks").click()
    await user.should_see("replaces the genres of the 2 tracks")
    user.find(kind=ui.input, content="Genres").type("Ambient; Drone")
    user.find(kind=ui.button, content="Apply").click()

    await user.should_see("Updated 2 tracks")
    by_title = {item.title: item.genres for item in temp_library.lib.items("")}
    assert by_title == {
        "Sunshine": ["Rock"],
        "Rain": ["Ambient", "Drone"],
        "Fog": ["Ambient", "Drone"],
    }
    # The tagged songs drop out of the "no genre" view.
    await user.should_see("0 tracks")


async def test_set_genres_needs_a_value(temp_library: Services, user: User) -> None:
    _add_songs(temp_library)

    await user.open("/")
    user.find("Set genres on 3 tracks").click()
    user.find(kind=ui.button, content="Apply").click()

    await user.should_see("Enter at least one genre.")
    assert {item.title: item.genres for item in temp_library.lib.items("")} == {
        "Sunshine": ["Rock"],
        "Rain": [],
        "Fog": [],
    }


@needs_ffmpeg
async def test_editor_saves_through_the_artists_field(
    temp_library: Services, user: User, tmp_path: Path
) -> None:
    # Saving writes tags into a real file, so the item needs one.
    source = tmp_path / "library" / "Alice" / "Fog.mp3"
    make_tagged_mp3(source, artist="Alice", title="Fog", album="Days")
    item = Item.from_path(str(source))
    temp_library.lib.add(item)

    await user.open("/")
    row = _table(user).rows[0]
    fire(_table(user), "rowClick", [None, row])
    await user.should_see("Edit track")
    await user.should_see("Display names")

    user.find(kind=ui.input, content="Artists").type("; Bob")
    user.find(kind=ui.button, content="Save").click()

    await user.should_see("Saved")
    saved = temp_library.lib.items("title:Fog").get()
    assert saved.artists == ["Alice", "Bob"]
    assert saved.artist == "Alice & Bob"


async def test_invalid_query_is_reported_and_the_table_keeps_working(
    temp_library: Services, user: User
) -> None:
    _add_songs(temp_library)

    await user.open("/")
    user.find(kind=ui.input, content="Search").type("year:abc")
    user.find(kind=ui.button, content="Search").click()
    await user.should_see("Invalid query")

    table = _table(user)
    assert len(table.rows) == 3
    # Sorting still works: the bad query was not kept.
    fire(
        table,
        "request",
        {"pagination": {"page": 1, "rowsPerPage": 50, "sortBy": "title"}},
    )
    assert [row["title"] for row in table.rows] == ["Fog", "Rain", "Sunshine"]


async def test_filter_drops_a_genre_the_library_no_longer_has(
    temp_library: Services, user: User
) -> None:
    _add_songs(temp_library)

    await user.open("/")
    genre_filter = _genre_filter(user)
    genre_filter.set_value(["Rock"])
    await user.should_see("1 track")

    # Rock disappears from the library: the filter must not keep selecting it.
    sunshine = temp_library.lib.items("title:Sunshine").get()
    sunshine["genres"] = "Jazz"
    sunshine.store()
    user.find(kind=ui.button, content="Search").click()

    assert genre_filter.value == []
    await user.should_see("3 tracks")


async def test_cursor_keys_leave_the_library_alone_on_the_import_tab(
    temp_library: Services, user: User
) -> None:
    _add_songs(temp_library)

    await user.open("/")
    table = _table(user)
    first = table.selected[0]["id"]

    # On the library tab the keys work...
    press(user, "ArrowDown")
    moved = table.selected[0]["id"]
    assert moved != first

    # ...on the import tab they do nothing, and no editor opens.
    user.find(kind=ui.tab, content="Import").click()
    press(user, "ArrowDown")
    press(user, "Enter")
    await user.should_not_see("Edit track")
    assert table.selected[0]["id"] == moved


@needs_ffmpeg
async def test_editor_next_row_saves_first(
    temp_library: Services, user: User, tmp_path: Path
) -> None:
    for title in ("Fog", "Rain"):
        source = tmp_path / "library" / "Alice" / f"{title}.mp3"
        make_tagged_mp3(source, artist="Alice", title=title)
        temp_library.lib.add(Item.from_path(str(source)))

    await user.open("/")
    fire(_table(user), "rowClick", [None, _table(user).rows[0]])
    await user.should_see("Alice - Fog")

    user.find(kind=ui.input, content="Genres").type("Ambient")
    next_row = next(
        button
        for button in user.find(kind=ui.button).elements
        if button.props.get("icon") == "chevron_right"
    )
    fire(next_row, "click", None)

    await user.should_see("Alice - Rain")
    assert temp_library.lib.items("title:Fog").get().genres == ["Ambient"]


async def test_cursor_keys_work_again_after_a_dialog_closes(
    temp_library: Services, user: User
) -> None:
    _add_songs(temp_library)

    await user.open("/")
    table = _table(user)
    first = table.selected[0]["id"]

    user.find("Set genres on 3 tracks").click()
    await user.should_see("This replaces the genres")
    press(user, "ArrowDown")
    assert table.selected[0]["id"] == first

    user.find("Cancel").click()
    await user.should_not_see("This replaces the genres")
    press(user, "ArrowDown")
    assert table.selected[0]["id"] != first

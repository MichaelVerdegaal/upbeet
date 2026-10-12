"""Tests for the library table's query, sort, paging, and cursor state."""

from __future__ import annotations

from pathlib import Path

import pytest
from beets.dbcore.query import InvalidQueryError
from beets.library import Item, Library

from upbeet.browser import LibraryBrowser

from .helpers import bootstrap_temp_library


@pytest.fixture
def lib(tmp_path: Path) -> Library:
    config = f"""\
directory: {(tmp_path / "library").as_posix()}
library: {(tmp_path / "library.db").as_posix()}
"""
    lib = bootstrap_temp_library(tmp_path / "config", config)
    songs = [
        ("Bravo", "Rock", 2001),
        ("alpha", "", 0),
        ("Charlie", "Jazz; Rock", 1999),
        ("Delta", "Jazz", 800),
        ("Echo", "", 2005),
    ]
    for title, genres, year in songs:
        Item(db=lib, title=title, artist="A", genres=genres, year=year).add()
    return lib


def _titles(browser: LibraryBrowser) -> list[object]:
    return [row["title"] for row in browser.rows]


def test_reload_applies_query_and_filters(lib: Library) -> None:
    browser = LibraryBrowser(lib)
    browser.reload()
    assert len(browser.rows) == 5

    browser.genres = ["Rock"]
    browser.reload()
    assert _titles(browser) == ["Bravo", "Charlie"]

    browser.genres = ["Rock"]
    browser.no_genre = True
    browser.reload()
    assert _titles(browser) == ["alpha", "Echo"]

    browser.no_genre = False
    browser.genres = []
    browser.query = "title:Delta"
    browser.reload()
    assert _titles(browser) == ["Delta"]


def test_sort_is_case_insensitive_numeric_and_keeps_blanks_last(lib: Library) -> None:
    browser = LibraryBrowser(lib)
    browser.sort_by = "title"
    browser.reload()
    assert _titles(browser) == ["alpha", "Bravo", "Charlie", "Delta", "Echo"]

    browser.sort_by, browser.descending = "year", False
    browser.reload()
    assert [row["year"] for row in browser.rows] == [800, 1999, 2001, 2005, ""]

    browser.descending = True
    browser.reload()
    assert [row["year"] for row in browser.rows] == [2005, 2001, 1999, 800, ""]


def test_cursor_clamps_and_pages_follow_it(lib: Library) -> None:
    browser = LibraryBrowser(lib, rows_per_page=2)
    browser.reload()

    assert (browser.page, len(browser.page_rows)) == (1, 2)
    assert browser.move(-1) is False  # already on the first row
    assert browser.move(1) is True
    assert browser.move(1) is True
    assert browser.page == 2
    assert browser.current == browser.rows[2]
    assert browser.page_rows == browser.rows[2:4]

    assert browser.move(100) is True
    assert browser.index == 4
    assert browser.page_rows == browser.rows[4:5]
    assert browser.move(1) is False


def test_move_pages_keeps_the_place_on_the_page(lib: Library) -> None:
    browser = LibraryBrowser(lib, rows_per_page=2)
    browser.reload()
    browser.move(1)

    browser.move_pages(1)
    assert browser.index == 3
    browser.move_pages(-1)
    assert browser.index == 1


def test_pagination_object_puts_the_table_in_server_mode(lib: Library) -> None:
    browser = LibraryBrowser(lib, rows_per_page=2)
    browser.reload()
    browser.move(3)

    assert browser.pagination == {
        "page": 2,
        "rowsPerPage": 2,
        "rowsNumber": 5,
        "sortBy": None,
        "descending": False,
    }


def test_requested_page_puts_the_cursor_on_its_first_row(lib: Library) -> None:
    browser = LibraryBrowser(lib, rows_per_page=2)
    browser.reload()

    browser.apply_pagination(
        {"page": 3, "rowsPerPage": 2, "sortBy": None, "descending": False}
    )
    assert browser.index == 4
    assert browser.page == 3


def test_requested_sort_reorders_everything_and_keeps_the_cursor_item(
    lib: Library,
) -> None:
    browser = LibraryBrowser(lib, rows_per_page=2)
    browser.reload()
    browser.select_id(browser.rows[3]["id"])
    cursor_title = browser.current["title"]

    browser.apply_pagination(
        {"page": 1, "rowsPerPage": 2, "sortBy": "title", "descending": True}
    )
    assert _titles(browser) == ["Echo", "Delta", "Charlie", "Bravo", "alpha"]
    assert browser.current["title"] == cursor_title


def test_requested_rows_per_page_of_zero_shows_everything(lib: Library) -> None:
    browser = LibraryBrowser(lib, rows_per_page=2)
    browser.reload()

    browser.apply_pagination(
        {"page": 1, "rowsPerPage": 0, "sortBy": None, "descending": False}
    )
    assert len(browser.page_rows) == 5


def test_reload_can_stay_on_the_edited_item(lib: Library) -> None:
    browser = LibraryBrowser(lib)
    browser.reload()
    browser.select_id(browser.rows[2]["id"])
    kept = browser.current["id"]

    browser.reload(keep_cursor=True)
    assert browser.current["id"] == kept
    browser.reload()
    assert browser.index == 0


def test_empty_result_has_no_cursor_row(lib: Library) -> None:
    browser = LibraryBrowser(lib)
    browser.query = "title:nothing-matches-this"
    browser.reload()

    assert browser.current is None
    assert browser.page_rows == []
    assert browser.move(1) is False


def test_reload_after_an_item_leaves_the_result_stays_on_the_same_position(
    lib: Library,
) -> None:
    browser = LibraryBrowser(lib)
    browser.no_genre = True
    browser.reload()
    assert _titles(browser) == ["alpha", "Echo"]
    browser.move(1)

    item = lib.items("title:Echo").get()
    item["genres"] = "Ambient"
    item.store()
    browser.reload(keep_cursor=True)

    # Echo is gone; the cursor stays put, clamped to the one row left.
    assert _titles(browser) == ["alpha"]
    assert browser.index == 0


def test_rejected_query_leaves_the_browser_as_it_was(lib: Library) -> None:
    browser = LibraryBrowser(lib)
    browser.reload(query="title:Delta", genres=["Jazz"])
    assert _titles(browser) == ["Delta"]

    with pytest.raises(InvalidQueryError):
        browser.reload(query="year:abc", genres=[])

    assert (browser.query, browser.genres) == ("title:Delta", ["Jazz"])
    assert _titles(browser) == ["Delta"]


def test_sorting_does_not_query_again(
    lib: Library, monkeypatch: pytest.MonkeyPatch
) -> None:
    browser = LibraryBrowser(lib)
    browser.reload()

    def no_query(*_: object) -> None:
        raise AssertionError("sorting must reuse the rows already loaded")

    monkeypatch.setattr("upbeet.browser.query_rows", no_query)
    browser.apply_pagination(
        {"page": 1, "rowsPerPage": 50, "sortBy": "title", "descending": False}
    )
    assert _titles(browser) == ["alpha", "Bravo", "Charlie", "Delta", "Echo"]

    browser.apply_pagination(
        {"page": 1, "rowsPerPage": 50, "sortBy": None, "descending": False}
    )
    assert _titles(browser) == ["Bravo", "alpha", "Charlie", "Delta", "Echo"]

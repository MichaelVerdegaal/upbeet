"""The library table's state, kept apart from the widgets that show it.

The browser holds the full result of the current query, the keyboard cursor, and
the page and sort the table asks for. The table only ever receives one page of
it, so a large library costs a query on the server, not a full table in the
browser.
"""

from __future__ import annotations

from beets.library import Library

from .items import filter_rows, query_rows

_NUMERIC_COLUMNS = frozenset({"id", "year"})


def _sorted_rows(
    rows: list[dict[str, object]], sort_by: str | None, descending: bool
) -> list[dict[str, object]]:
    """Order rows by one column, numbers numerically and rows without a value last."""
    if sort_by is None:
        return rows
    present = [row for row in rows if row[sort_by] != ""]
    blank = [row for row in rows if row[sort_by] == ""]
    if sort_by in _NUMERIC_COLUMNS:
        present.sort(key=lambda row: int(row[sort_by]), reverse=descending)
    else:
        present.sort(key=lambda row: str(row[sort_by]).casefold(), reverse=descending)
    return present + blank


class LibraryBrowser:
    """Query, filter, sort, and cursor state for the library table."""

    def __init__(self, lib: Library, rows_per_page: int = 50) -> None:
        self._lib = lib
        self.query = ""
        self.genres: list[str] = []
        self.no_genre = False
        self.sort_by: str | None = None
        self.descending = False
        self.rows_per_page = rows_per_page
        self.rows: list[dict[str, object]] = []
        # The filtered result in query order, so a new sort needs no new query.
        self._loaded: list[dict[str, object]] = []
        self.index = 0

    @property
    def current(self) -> dict[str, object] | None:
        """The row under the cursor, or None for an empty table."""
        return self.rows[self.index] if self.rows else None

    @property
    def page_size(self) -> int:
        # Quasar's "all rows" option is a page size of 0.
        return self.rows_per_page or max(len(self.rows), 1)

    @property
    def page(self) -> int:
        return self.index // self.page_size + 1

    @property
    def page_rows(self) -> list[dict[str, object]]:
        start = (self.page - 1) * self.page_size
        return self.rows[start : start + self.page_size]

    @property
    def pagination(self) -> dict[str, object]:
        """The pagination object the table is given.

        ``rowsNumber`` is what puts Quasar in server-side mode: it stops slicing
        and sorting rows itself and asks for each page with a ``request`` event.
        """
        return {
            "page": self.page,
            "rowsPerPage": self.rows_per_page,
            "rowsNumber": len(self.rows),
            "sortBy": self.sort_by,
            "descending": self.descending,
        }

    def reload(
        self,
        *,
        query: str | None = None,
        genres: list[str] | None = None,
        no_genre: bool | None = None,
        keep_cursor: bool = False,
    ) -> None:
        """Run the query again and rebuild the filtered, sorted rows.

        A query beets rejects raises and leaves the browser as it was, query,
        filters and rows included.

        Args:
            query: A new beets query; the current one when omitted.
            genres: New genre filter; the current one when omitted.
            no_genre: New "no genre" switch; the current one when omitted.
            keep_cursor: Stay on the same item when it is still in the result,
                for a reload after an edit. Otherwise the cursor goes back to
                the first row, as for a new query. An item that has left the
                result leaves the cursor on the same position.
        """
        query = self.query if query is None else query
        genres = self.genres if genres is None else genres
        no_genre = self.no_genre if no_genre is None else no_genre
        loaded = filter_rows(query_rows(self._lib, query), genres, no_genre)

        kept_id = self.current["id"] if keep_cursor and self.current else None
        kept_index = self.index
        self.query, self.genres, self.no_genre = query, genres, no_genre
        self._loaded = loaded
        self._sort()
        self.index = min(kept_index, max(len(self.rows) - 1, 0)) if keep_cursor else 0
        if kept_id is not None:
            self.select_id(kept_id)

    def _sort(self) -> None:
        self.rows = _sorted_rows(self._loaded, self.sort_by, self.descending)

    def select_id(self, item_id: object) -> bool:
        """Move the cursor to an item; False if it is not in the result."""
        for position, row in enumerate(self.rows):
            if row["id"] == item_id:
                self.index = position
                return True
        return False

    def move(self, delta: int) -> bool:
        """Move the cursor by ``delta`` rows, clamped; False if it did not move."""
        if not self.rows:
            return False
        new_index = max(0, min(self.index + delta, len(self.rows) - 1))
        moved = new_index != self.index
        self.index = new_index
        return moved

    def move_pages(self, pages: int) -> bool:
        """Move the cursor a whole number of pages, keeping its place on the page."""
        return self.move(pages * self.page_size)

    def apply_pagination(self, requested: dict[str, object]) -> None:
        """Take over a pagination object the table asked for.

        A new sort re-orders the whole result and keeps the cursor on its item;
        a new page puts the cursor on that page's first row.
        """
        self.rows_per_page = int(requested.get("rowsPerPage") or 0)
        sort_by = requested.get("sortBy")
        descending = bool(requested.get("descending"))
        if (sort_by, descending) != (self.sort_by, self.descending):
            current = self.current
            self.sort_by, self.descending = sort_by, descending
            self._sort()
            self.index = 0
            if current is not None:
                self.select_id(current["id"])
            return

        page = max(int(requested.get("page") or 1), 1)
        self.index = min((page - 1) * self.page_size, max(len(self.rows) - 1, 0))

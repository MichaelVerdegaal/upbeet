"""Read and write library items for the views.

Values reach the UI as strings. Several of these fields are lists in beets, so
the formatting and splitting happens here, through the field's own descriptor,
rather than hardcoding beets' delimiter in a view.
"""

from __future__ import annotations

from beets.library import Item, Library

# The fields the table shows and the editor edits, in display order.
ROW_FIELDS = (
    "id",
    "title",
    "artists",
    "albumartists",
    "album",
    "year",
    "genres",
)

EDITABLE_FIELDS = tuple(field for field in ROW_FIELDS if field != "id")

# The verbatim display names beets writes next to the multi-valued fields. The
# editors keep them out of the way: they follow from ``artists`` and
# ``albumartists`` unless the user sets them on purpose.
DISPLAY_NAME_FIELDS = ("artist", "albumartist")

# Built-in multi-valued (DelimitedString) fields. beets owns their delimiter,
# so Upbeet formats and splits through the field itself rather than hardcoding a
# separator. Singular ``artist``/``albumartist`` are the display names beets
# writes verbatim; these plural fields are what a player reads to list each
# artist separately.
MULTI_FIELDS = ("artists", "albumartists", "genres")

# Each plural name field and the display name derived from it. " & " reads as the
# natural display join ("P Money & JME & Wiley").
DERIVED_SINGULARS = {"artists": "artist", "albumartists": "albumartist"}

# Labels for the fields whose capitalized name reads badly.
_LABELS = {
    "id": "ID",
    "artist": "Display artist",
    "albumartist": "Display album artist",
    "albumartists": "Album artists",
}


def field_label(field: str) -> str:
    """Return the column and input label for a field."""
    return _LABELS.get(field, field.capitalize())


def format_multi(field: str, value: list[str]) -> str:
    """Join a multi-valued field the way beets formats it for display.

    The model always hands back a list for these fields (empty when unset), and
    the delimiter belongs to the field, not to Upbeet.
    """
    return Item._fields[field].format(value)


def split_multi(field: str, text: str) -> list[str]:
    """Split a displayed multi-valued string back into its individual values.

    The inverse of ``format_multi``, so a value picked from a suggestion list
    can be matched against a row's formatted value.
    """
    return Item._fields[field].parse(text)


def field_text(item: Item, field: str) -> str:
    """Render a field the way the editor input shows it.

    Multi-valued fields hand back a list, so formatting them here keeps the
    input, the table, and the change comparison in agreement. A name field that
    only has its display name (a file with no ``ARTISTS`` tag) shows that name
    instead of an empty cell.
    """
    value = item.get(field)
    if field in MULTI_FIELDS:
        text = format_multi(field, value)
        singular = DERIVED_SINGULARS.get(field)
        if not text and singular is not None:
            return str(item.get(singular) or "")
        return text
    return str(value) if value else ""


def apply_edits(item: Item, values: dict[str, str]) -> None:
    """Write editor values onto ``item``, deriving the display names.

    Both editors go through here, so a track is edited the same way wherever it
    is opened. Only fields whose value differs from the item's current text are
    written, so an untouched field keeps whatever the file already carries.
    Writing a non-empty ``artists``/``albumartists`` also sets its display name
    (``artist``/``albumartist``) by joining the parsed values with ' & ', but
    only when the display name still just follows the old values. One set by
    hand ("Alice feat. Bob") is kept. A cleared multi-field leaves the display
    name alone rather than wiping it, and a display name set in ``values`` wins
    over the derived one.

    Args:
        item: The item to change, mutated in place.
        values: Field name to raw input text, as shown in the editor.
    """
    # Compare everything against the item as it was handed over: deriving a
    # display name must not make the form's old, unchanged copy of it look
    # edited.
    changed = {
        field: value
        for field, value in values.items()
        if value != field_text(item, field)
    }
    for field, value in changed.items():
        if field in DISPLAY_NAME_FIELDS:
            continue
        singular = DERIVED_SINGULARS.get(field)
        follows_values = singular is not None and (
            not item.get(singular) or item.get(singular) == _join_names(item, field)
        )
        item[field] = value
        if follows_values and value.strip():
            item[singular] = " & ".join(split_multi(field, value))
    for field in DISPLAY_NAME_FIELDS:
        if field in changed:
            item[field] = changed[field]


def _join_names(item: Item, field: str) -> str:
    """The display name that ``field``'s current values would derive."""
    return " & ".join(split_multi(field, field_text(item, field)))


def item_to_row(item: Item) -> dict[str, object]:
    """Map one item onto the table row the library view renders.

    ``id`` and ``year`` stay the integers beets holds, so the table sorts them
    numerically; every other value is the string the editor would show.
    """
    row: dict[str, object] = {}
    for field in ROW_FIELDS:
        if field in ("id", "year"):
            row[field] = item.get(field) or ""
        else:
            row[field] = field_text(item, field)
    return row


def query_rows(lib: Library, query: str) -> list[dict[str, object]]:
    """Run a beets query and return its items as table rows."""
    return [item_to_row(item) for item in lib.items(query)]


def filter_rows(
    rows: list[dict[str, object]],
    genres: list[str] | None,
    no_genre: bool,
) -> list[dict[str, object]]:
    """Narrow the displayed rows by genre.

    When ``no_genre`` is set, keep only rows with no genre at all (so the
    untagged songs can be picked out and given one). That mode wins over
    ``genres``: a row can't both lack a genre and match one that's been chosen.
    Otherwise, with ``genres`` chosen, keep rows sharing any of them; an empty
    ``genres`` keeps everything.
    """
    if no_genre:
        return [row for row in rows if not split_multi("genres", row["genres"])]
    selected = set(genres or [])
    if selected:
        return [
            row for row in rows if selected & set(split_multi("genres", row["genres"]))
        ]
    return rows


def save_item(lib: Library, item_id: int, changes: dict[str, str]) -> None:
    """Apply changes to one item, then write, move, and store it.

    Matches ``beet modify``, which calls ``try_sync`` the same way: tags are
    written first, then beets relocates the file if a path-affecting field
    changed and writes the row. ``write`` is called directly rather than
    through ``try_sync(write=True, ...)``, which discards the failure.

    Raises:
        ValueError: If no item has that id.
        FileOperationError: If the tags could not be written. The file is left
            where it is and the database is not touched.
    """
    item = lib.get_item(item_id)
    if item is None:
        raise ValueError(f"Item {item_id} not found")
    with lib.transaction():
        apply_edits(item, changes)
        item.write()
        item.try_sync(write=False, move=True)


def set_genres(lib: Library, ids: list[int], genres: str) -> tuple[int, int]:
    """Set ``genres`` on exactly the given items, in one transaction.

    Takes explicit ids rather than a query so it acts on the rows currently in
    view (query plus genre filter), not on the whole library.

    Returns:
        The number of items updated, and how many of those had their tags
        written to the file unsuccessfully.
    """
    count = 0
    write_failures = 0
    with lib.transaction():
        for item_id in ids:
            item = lib.get_item(item_id)
            if item is None:
                continue
            count += 1
            item["genres"] = genres
            if not item.try_write():
                write_failures += 1
            item.store()
    return count, write_failures

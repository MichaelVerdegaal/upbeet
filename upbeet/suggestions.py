"""Field values already in the library, offered as input suggestions.

A derived cache of strings, not a mirror of library state: it holds no ids and
no item data, nothing reads it as a source of truth, and it is never persisted.
Every field is collected in one pass and rebuilt together, because a single
sweep of the library is far cheaper than one query per field on each editor open.

``genre`` and ``genres`` are kept apart because they are different fields.
``genres``, ``artists`` and ``albumartists`` are built-in multi-valued fields,
so beets has already split each into individual values; ``genre`` is a flexible
attribute holding whole strings as typed. Splitting and joining is beets' job in
every case, so the raw column value goes through the field's own ``parse``.

``album`` and ``albumartist`` are built-in single-valued columns. Their distinct
values are the browse containers and presenters that a DJ set or full-set upload
gets filed under (a festival, a label, a podcast series), so offering the ones
already in the library keeps that vocabulary consistent without a structured
widget to maintain.
"""

from __future__ import annotations

from beets.library import Item

from .bootstrap import library

_genre_values: set[str] | None = None
_multi_values: dict[str, set[str]] | None = None
_album_values: set[str] | None = None
_albumartist_values: set[str] | None = None

# Built-in single-valued columns whose distinct values are offered as-is.
_PLAIN_FIELDS = ("album", "albumartist")

# Built-in multi-valued (DelimitedString) columns. beets stores the joined
# string but splits it on read, so each distinct individual value is offered on
# its own, through the field's own ``parse``.
_MULTI_FIELDS = ("genres", "artists", "albumartists")


def _rebuild() -> None:
    """Collect every set in one read-only pass.

    Reading every Item to get one field costs about 300x more: ~3.7s against a
    20k-item library versus ~11ms here, and this runs on the event loop.
    """
    global _genre_values, _multi_values, _album_values, _albumartist_values
    genre: set[str] = set()
    multi: dict[str, set[str]] = {field: set() for field in _MULTI_FIELDS}
    plain: dict[str, set[str]] = {field: set() for field in _PLAIN_FIELDS}

    with library().transaction() as tx:
        for (value,) in tx.query(
            f"SELECT DISTINCT value FROM {Item._flex_table} WHERE key = ?",
            ("genre",),
        ):
            if value:
                genre.add(value)
        for field in _MULTI_FIELDS:
            parse = Item._fields[field].parse
            for (value,) in tx.query(
                f"SELECT DISTINCT {field} FROM {Item._table} "
                f"WHERE {field} IS NOT NULL AND {field} != ''"
            ):
                multi[field].update(parse(value))
        for field in _PLAIN_FIELDS:
            for (value,) in tx.query(
                f"SELECT DISTINCT {field} FROM {Item._table} "
                f"WHERE {field} IS NOT NULL AND {field} != ''"
            ):
                plain[field].add(value)

    _genre_values = genre
    _multi_values = multi
    _album_values, _albumartist_values = plain["album"], plain["albumartist"]


def genre_suggestions() -> list[str]:
    """Distinct values of the flexible ``genre`` attribute, sorted."""
    if _genre_values is None:
        _rebuild()
    return sorted(_genre_values or ())


def _multi_suggestions(field: str) -> list[str]:
    """Distinct individual values of a built-in multi-valued field, sorted."""
    if _multi_values is None:
        _rebuild()
    return sorted((_multi_values or {}).get(field, ()))


def genres_suggestions() -> list[str]:
    """Distinct values of the built-in ``genres`` field, sorted."""
    return _multi_suggestions("genres")


def artists_suggestions() -> list[str]:
    """Distinct values of the built-in ``artists`` field, sorted."""
    return _multi_suggestions("artists")


def albumartists_suggestions() -> list[str]:
    """Distinct values of the built-in ``albumartists`` field, sorted."""
    return _multi_suggestions("albumartists")


def album_suggestions() -> list[str]:
    """Distinct values of the built-in ``album`` field, sorted."""
    if _album_values is None:
        _rebuild()
    return sorted(_album_values or ())


def albumartist_suggestions() -> list[str]:
    """Distinct values of the built-in ``albumartist`` field, sorted."""
    if _albumartist_values is None:
        _rebuild()
    return sorted(_albumartist_values or ())


def invalidate_suggestions() -> None:
    """Drop every cache so the next read rebuilds them."""
    global _genre_values, _multi_values, _album_values, _albumartist_values
    _genre_values = None
    _multi_values = None
    _album_values = None
    _albumartist_values = None

"""Genre values already in the library, offered as input suggestions.

A derived cache of strings, not a mirror of library state: it holds no ids and
no item data, nothing reads it as a source of truth, and it is never persisted.

``genre`` and ``genres`` are kept apart because they are different fields.
``genres`` is the built-in multi-valued field, so beets has already split it
into individual values; ``genre`` is a flexible attribute holding whole strings
as typed. Splitting and joining is beets' job in both cases, so the raw column
value goes through the field's own ``parse``.
"""

from __future__ import annotations

from beets.library import Item

from .bootstrap import library

_genre_values: set[str] | None = None
_genres_values: set[str] | None = None


def _rebuild() -> None:
    """Collect both sets in two read-only statements.

    Reading every Item to get one field costs about 300x more: ~3.7s against a
    20k-item library versus ~11ms here, and this runs on the event loop.
    """
    global _genre_values, _genres_values
    genre: set[str] = set()
    genres: set[str] = set()
    parse = Item._fields["genres"].parse

    with library().transaction() as tx:
        for (value,) in tx.query(
            f"SELECT DISTINCT value FROM {Item._flex_table} WHERE key = ?",
            ("genre",),
        ):
            if value:
                genre.add(value)
        for (value,) in tx.query(
            f"SELECT DISTINCT genres FROM {Item._table} "
            "WHERE genres IS NOT NULL AND genres != ''"
        ):
            genres.update(parse(value))

    _genre_values, _genres_values = genre, genres


def genre_suggestions() -> list[str]:
    """Distinct values of the flexible ``genre`` attribute, sorted."""
    if _genre_values is None:
        _rebuild()
    return sorted(_genre_values or ())


def genres_suggestions() -> list[str]:
    """Distinct values of the built-in ``genres`` field, sorted."""
    if _genres_values is None:
        _rebuild()
    return sorted(_genres_values or ())


def invalidate_suggestions() -> None:
    """Drop both caches so the next read rebuilds them."""
    global _genre_values, _genres_values
    _genre_values = None
    _genres_values = None

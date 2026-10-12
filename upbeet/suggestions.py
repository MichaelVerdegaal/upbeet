"""Field values already in the library, offered as input suggestions.

A derived cache of strings, not a mirror of library state: it holds no ids and
no item data, nothing reads it as a source of truth, and it is never persisted.
Every field is collected in one pass and rebuilt together, because a single
sweep of the library is far cheaper than one query per field on each editor open.
The cache follows the library's own revision counter, which beets bumps on every
committed write, so nothing has to remember to invalidate it.

``genre`` and ``genres`` are kept apart because they are different fields.
``genres``, ``artists`` and ``albumartists`` are built-in multi-valued fields,
so beets has already split each into individual values; ``genre`` is a flexible
attribute holding whole strings as typed. Splitting is beets' job in either
case, so a multi-valued column goes through the field's own ``parse``.

``album`` and ``albumartist`` are built-in single-valued columns. Their distinct
values are the browse containers and presenters that a DJ set or full-set upload
gets filed under (a festival, a label, a podcast series), so offering the ones
already in the library keeps that vocabulary consistent without a structured
widget to maintain.
"""

from __future__ import annotations

import sqlite3

from beets.dbcore.db import Transaction
from beets.library import Item, Library

from .items import split_multi

# Flexible attributes, held as whole strings as typed.
_FLEX_FIELDS = ("genre",)

# Built-in multi-valued (DelimitedString) columns. beets stores the joined
# string but splits it on read, so each distinct individual value is offered on
# its own.
_MULTI_FIELDS = ("genres", "artists", "albumartists")

# Built-in single-valued columns whose distinct values are offered as-is.
_PLAIN_FIELDS = ("album", "albumartist")

SUGGESTED_FIELDS = _FLEX_FIELDS + _MULTI_FIELDS + _PLAIN_FIELDS


def _distinct(tx: Transaction, field: str) -> list[sqlite3.Row]:
    """Every non-empty distinct value of a built-in column."""
    return tx.query(
        f"SELECT DISTINCT {field} FROM {Item._table} "
        f"WHERE {field} IS NOT NULL AND {field} != ''"
    )


class Suggestions:
    """Distinct field values already in one library, rebuilt when it changes."""

    def __init__(self, lib: Library) -> None:
        self._lib = lib
        self._values: dict[str, set[str]] = {}
        self._revision: int | None = None

    def _rebuild(self) -> dict[str, set[str]]:
        """Collect every field's values in one read-only pass.

        Reading every Item to get one field costs about 300x more: ~3.7s
        against a 20k-item library versus ~11ms here, and this runs on the
        event loop.
        """
        values: dict[str, set[str]] = {field: set() for field in SUGGESTED_FIELDS}
        with self._lib.transaction() as tx:
            for field in _FLEX_FIELDS:
                for (value,) in tx.query(
                    f"SELECT DISTINCT value FROM {Item._flex_table} WHERE key = ?",
                    (field,),
                ):
                    if value:
                        values[field].add(value)
            for field in _MULTI_FIELDS:
                for (value,) in _distinct(tx, field):
                    values[field].update(split_multi(field, value))
            for field in _PLAIN_FIELDS:
                for (value,) in _distinct(tx, field):
                    values[field].add(value)
        return values

    def get(self, field: str) -> list[str]:
        """Distinct values of ``field`` already in the library, sorted.

        Args:
            field: One of ``SUGGESTED_FIELDS``.

        Raises:
            KeyError: If no suggestions are collected for that field.
        """
        # Read the revision before the sweep: a write that lands mid-sweep then
        # leaves the stored revision behind, and the next call rebuilds.
        revision = self._lib.revision
        if self._revision != revision:
            self._values = self._rebuild()
            self._revision = revision
        return sorted(self._values[field])

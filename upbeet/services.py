"""The objects the views share, built once around one beets library."""

from __future__ import annotations

from dataclasses import dataclass

from beets.library import Library

from .importing.runner import ImportRunner
from .suggestions import Suggestions


@dataclass(frozen=True)
class Services:
    """The library and what is derived from it, passed to every view.

    Views take this instead of reaching for a module-level library, so a test
    can build the page around a throwaway library.
    """

    lib: Library
    imports: ImportRunner
    suggestions: Suggestions

    @classmethod
    def for_library(cls, lib: Library) -> Services:
        return cls(lib=lib, imports=ImportRunner(lib), suggestions=Suggestions(lib))

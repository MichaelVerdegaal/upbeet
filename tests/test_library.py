"""Tests for the library browse/edit view."""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

import beets
from beets import plugins
from beets.library import Item

from upbeet import bootstrap as bootstrap_module
from upbeet.bootstrap import bootstrap
from upbeet.ui.library_view import _run_query, _save_item, _set_genres_on_query


def _write_config(config_dir: Path, library_dir: Path, db_path: Path) -> None:
    config_dir.mkdir(parents=True, exist_ok=True)
    config = f"""\
directory: {library_dir.as_posix()}
library: {db_path.as_posix()}

plugins:
  - musicbrainz
"""
    (config_dir / "config.yaml").write_text(config, encoding="utf-8")


def test_query_and_edit_existing_item() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="upbeet-library-"))
    try:
        config_dir = tmp / "config"
        library_dir = tmp / "library"
        db_path = tmp / "library.db"
        _write_config(config_dir, library_dir, db_path)

        os.environ["BEETSDIR"] = str(config_dir)
        beets.config.clear()
        beets.config.read()
        plugins._instances.clear()
        bootstrap_module._library = None

        lib = bootstrap()
        item = Item(
            db=lib,
            title="Old Title",
            artist="Artist",
            album="Album",
            year=2024,
            genres="Rock",
        )
        item.add()

        rows = _run_query("")
        assert len(rows) == 1
        assert rows[0]["title"] == "Old Title"

        _save_item(int(item.id), {"title": "New Title"})
        rows = _run_query("")
        assert rows[0]["title"] == "New Title"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_set_genres_on_query() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="upbeet-library-"))
    try:
        config_dir = tmp / "config"
        library_dir = tmp / "library"
        db_path = tmp / "library.db"
        _write_config(config_dir, library_dir, db_path)

        os.environ["BEETSDIR"] = str(config_dir)
        beets.config.clear()
        beets.config.read()
        plugins._instances.clear()
        bootstrap_module._library = None

        lib = bootstrap()
        for title in ("Track One", "Track Two"):
            item = Item(
                db=lib,
                title=title,
                artist="Artist",
                album="Album",
                year=2024,
                genres="Rock",
            )
            item.add()

        count, write_failures = _set_genres_on_query("", "Hip-Hop; Spanish Hip-Hop")
        assert count == 2
        # These fixtures have no backing files, so every tag write fails.
        assert write_failures == 2

        rows = _run_query("")
        assert {row["genres"] for row in rows} == {"Hip-Hop; Spanish Hip-Hop"}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    import pytest

    pytest.main([__file__, "-v"])

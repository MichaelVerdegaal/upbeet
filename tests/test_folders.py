"""Tests for the source-folder suggestions used by the import view."""

from __future__ import annotations

from pathlib import Path

import pytest

from upbeet.folders import folder_suggestions, source_root


def test_source_root_prefers_inbox(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "_inbox").mkdir()
    monkeypatch.setenv("UPBEET_MUSIC_DIR", str(tmp_path))
    assert source_root() == tmp_path / "_inbox"


def test_source_root_falls_back_to_music_dir(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("UPBEET_MUSIC_DIR", str(tmp_path))
    assert source_root() == tmp_path


def test_source_root_none_when_unset(monkeypatch) -> None:
    monkeypatch.delenv("UPBEET_MUSIC_DIR", raising=False)
    assert source_root() is None


def test_source_root_none_when_missing(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("UPBEET_MUSIC_DIR", str(tmp_path / "gone"))
    assert source_root() is None


def test_folder_suggestions_lists_directories(tmp_path: Path) -> None:
    (tmp_path / "hiphop-es").mkdir()
    (tmp_path / "techno").mkdir()
    (tmp_path / "notes.txt").write_text("", encoding="utf-8")

    assert folder_suggestions(tmp_path) == [
        str(tmp_path / "hiphop-es"),
        str(tmp_path / "techno"),
    ]


def test_folder_suggestions_walks_two_levels(tmp_path: Path) -> None:
    album = tmp_path / "artist" / "album"
    album.mkdir(parents=True)
    (album / "deeper").mkdir()

    suggestions = folder_suggestions(tmp_path)
    assert str(tmp_path / "artist") in suggestions
    assert str(album) in suggestions
    # A third level is beyond the depth bound.
    assert str(album / "deeper") not in suggestions


def test_folder_suggestions_skips_hidden(tmp_path: Path) -> None:
    (tmp_path / ".hidden").mkdir()
    (tmp_path / "shown").mkdir()
    assert folder_suggestions(tmp_path) == [str(tmp_path / "shown")]


@pytest.mark.parametrize("root", [None, Path("/does/not/exist")])
def test_folder_suggestions_empty_for_missing_root(root: Path | None) -> None:
    assert folder_suggestions(root) == []

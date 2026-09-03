"""Tests for the environment resolution that deployments depend on."""

from __future__ import annotations

from pathlib import Path

import beets
import pytest

from upbeet.bootstrap import _check_library_directory, _resolve_beetsdir


def test_explicit_beetsdir_wins(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("BEETSDIR", "/somewhere/else")
    monkeypatch.setenv("UPBEET_MUSIC_DIR", str(tmp_path))

    assert _resolve_beetsdir() == "/somewhere/else"


def test_music_dir_yields_its_config_subdirectory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("BEETSDIR", raising=False)
    monkeypatch.setenv("UPBEET_MUSIC_DIR", str(tmp_path))

    assert _resolve_beetsdir() == str(tmp_path / "beets-config")


def test_neither_set_leaves_beets_to_its_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("BEETSDIR", raising=False)
    monkeypatch.delenv("UPBEET_MUSIC_DIR", raising=False)

    assert _resolve_beetsdir() is None


def test_unmounted_music_dir_reports_the_missing_mount(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("BEETSDIR", raising=False)
    monkeypatch.setenv("UPBEET_MUSIC_DIR", str(tmp_path / "absent"))

    with pytest.raises(RuntimeError, match="does not exist"):
        _resolve_beetsdir()


def test_missing_library_directory_is_reported_not_prompted(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    beets.config["library"] = str(tmp_path / "absent" / "library.db")
    monkeypatch.setattr("sys.stdin", None)

    with pytest.raises(RuntimeError, match="does not exist"):
        _check_library_directory()

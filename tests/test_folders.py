"""Tests for what the import view reads from the inbox on disk."""

from __future__ import annotations

from pathlib import Path

from upbeet.folders import WHOLE_ROOT, count_audio_files, source_root, waiting_folders

from .helpers import make_silent_mp3, needs_ffmpeg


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


@needs_ffmpeg
def test_waiting_folders_counts_audio_and_leaves_out_empty_folders(
    tmp_path: Path,
) -> None:
    make_silent_mp3(tmp_path / "hiphop-es" / "one.mp3")
    make_silent_mp3(tmp_path / "hiphop-es" / "two.mp3")
    make_silent_mp3(tmp_path / "artist" / "album" / "deeper" / "three.mp3")
    (tmp_path / "empty").mkdir()
    (tmp_path / ".hidden").mkdir()
    (tmp_path / "hiphop-es" / "notes.txt").write_text("", encoding="utf-8")

    # A folder's count includes its subfolders; a third level is not listed
    # on its own.
    assert waiting_folders(tmp_path) == {
        WHOLE_ROOT: 3,
        "artist": 1,
        str(Path("artist") / "album"): 1,
        "hiphop-es": 2,
    }


def test_waiting_folders_empty_for_an_empty_or_missing_root(tmp_path: Path) -> None:
    (tmp_path / "empty").mkdir()
    assert waiting_folders(tmp_path) == {}
    assert waiting_folders(tmp_path / "gone") == {}


@needs_ffmpeg
def test_count_uses_beets_ignore_rules(tmp_path: Path) -> None:
    make_silent_mp3(tmp_path / "kept.mp3")
    make_silent_mp3(tmp_path / "deeper" / "also kept.mp3")
    # beets' default ``ignore`` skips dotfiles; the counter has to as well.
    make_silent_mp3(tmp_path / ".hidden.mp3")
    (tmp_path / "notes.txt").write_text("not music", encoding="utf-8")

    assert count_audio_files([tmp_path]) == 2
    assert count_audio_files([tmp_path / "kept.mp3"]) == 1
    assert count_audio_files([tmp_path / "absent"]) == 0


def test_count_includes_container_suffixes(tmp_path: Path) -> None:
    # The count goes by suffix only, so empty files are enough. ``.m4a`` is what
    # downloaders such as Pinchflat write, and is not a ``mediafile.TYPES`` key.
    for name in ("song.m4a", "book.M4B", "video.mp4", "old.wma", "notes.txt"):
        (tmp_path / name).write_bytes(b"")

    assert count_audio_files([tmp_path]) == 4
    assert waiting_folders(tmp_path) == {WHOLE_ROOT: 4}

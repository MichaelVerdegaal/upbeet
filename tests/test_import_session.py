"""Tests for UpbeetImportSession against a real beets library.

These create a self-contained beets library, import generated audio files with
every prompt answered from a second thread, and query the same ``Library`` while
the session runs.
"""

from __future__ import annotations

import os
import queue
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

import mediafile
from beets import importer, plugins
from beets.library import Library

from upbeet.importing.messages import (
    ABORT,
    ChoicePrompt,
    Decision,
    DuplicatePrompt,
    Failed,
    Finished,
)
from upbeet.importing.overrides import import_config
from upbeet.importing.session import UpbeetImportSession, _count_audio_files

from .helpers import (
    bootstrap_temp_library,
    make_silent_mp3,
    make_tagged_mp3,
    needs_ffmpeg,
)

_PLUGINS = """\
plugins:
  - musicbrainz
  - chroma
  - fromfilename
  - scrub

chroma:
  auto: no
"""


def _bootstrap_temp(tmp: Path, plugin_config: str = _PLUGINS) -> tuple[Library, Path]:
    """Bootstrap a library under ``tmp``, returning it and the inbox directory."""
    config = f"""\
directory: {(tmp / "library").as_posix()}
library: {(tmp / "library.db").as_posix()}

import:
  copy: yes
  move: no
  singletons: yes
  autotag: no

{plugin_config}"""
    return bootstrap_temp_library(tmp / "config", config), tmp / "_inbox"


def _run_session(
    session: UpbeetImportSession,
    answer: Callable[[ChoicePrompt], Decision],
    *,
    singletons: bool = True,
    autotag: bool = False,
    on_duplicate: importer.DuplicateAction = importer.DuplicateAction.SKIP,
) -> list[object]:
    """Run the session, answering every prompt until it reports completion.

    Returns every message the session put on ``to_ui``, in order.
    """
    seen: list[object] = []

    def answering_thread() -> None:
        while True:
            message = session.to_ui.get()
            seen.append(message)
            if isinstance(message, Finished):
                return
            if isinstance(message, DuplicatePrompt):
                session.from_ui.put(Decision(on_duplicate))
            elif isinstance(message, ChoicePrompt):
                session.from_ui.put(answer(message))

    thread = threading.Thread(target=answering_thread, daemon=True)
    thread.start()
    with import_config(singletons=singletons, autotag=autotag):
        session.run()
    thread.join(timeout=2)
    return seen


def _asis(_: ChoicePrompt) -> Decision:
    return Decision(importer.Action.ASIS)


def test_bootstrap_loads_plugins(tmp_path: Path) -> None:
    _bootstrap_temp(tmp_path)
    plugin_names = {type(p).__name__ for p in plugins.find_plugins()}
    assert "MusicBrainzPlugin" in plugin_names
    assert "AcoustidPlugin" in plugin_names
    assert "FromFilenamePlugin" in plugin_names
    assert "ScrubPlugin" in plugin_names


@needs_ffmpeg
def test_stubbed_import_as_is(tmp_path: Path) -> None:
    lib, inbox_dir = _bootstrap_temp(tmp_path)
    make_silent_mp3(inbox_dir / "Artist - Track.mp3")

    assert len(list(lib.items(""))) == 0

    query_results: list[int] = []

    def query_thread() -> None:
        for _ in range(10):
            try:
                query_results.append(len(list(lib.items(""))))
            except Exception as exc:  # noqa: BLE001
                query_results.append(-1)
                sys.stderr.write(f"query failed: {exc}\n")
            time.sleep(0.05)

    session = UpbeetImportSession(lib, [inbox_dir], queue.Queue(), queue.Queue())

    query = threading.Thread(target=query_thread, daemon=True)
    query.start()
    _run_session(session, _asis)
    query.join(timeout=2)

    assert len(list(lib.items(""))) == 1
    assert any(count >= 0 for count in query_results)
    assert not (inbox_dir / "Artist - Track.mp3").exists()
    assert len(list((tmp_path / "library").rglob("*.mp3"))) == 1


@needs_ffmpeg
def test_genres_follow_the_field_at_each_answer(tmp_path: Path) -> None:
    lib, inbox_dir = _bootstrap_temp(tmp_path, "plugins: []\n")
    for title in ("One", "Two", "Three"):
        make_tagged_mp3(inbox_dir / f"{title}.mp3", artist="Artist", title=title)

    genres_by_title = {"One": "Rock", "Two": "Jazz", "Three": "Techno"}

    def answer(prompt: ChoicePrompt) -> Decision:
        title = prompt.task.item.title
        return Decision(importer.Action.ASIS, genres_by_title[title])

    session = UpbeetImportSession(
        lib, [inbox_dir], queue.Queue(), queue.Queue(), genres="Initial"
    )
    _run_session(session, answer, autotag=True)

    imported = {item.title: item.genres for item in lib.items("")}
    assert imported == {"One": ["Rock"], "Two": ["Jazz"], "Three": ["Techno"]}
    assert session.tagged == 3


@needs_ffmpeg
def test_album_import_asks_once_per_folder(tmp_path: Path) -> None:
    lib, inbox_dir = _bootstrap_temp(tmp_path, "plugins: []\n")
    album_dir = inbox_dir / "Brighter Days"
    for number, title in enumerate(("Sunshine", "Rain"), start=1):
        make_tagged_mp3(
            album_dir / f"{number} {title}.mp3",
            artist="Alice",
            title=title,
            album="Brighter Days",
        )

    session = UpbeetImportSession(lib, [inbox_dir], queue.Queue(), queue.Queue())
    assert session.total == 2
    seen = _run_session(session, _asis, singletons=False, autotag=True)

    prompts = [m for m in seen if isinstance(m, ChoicePrompt)]
    assert len(prompts) == 1
    assert not isinstance(prompts[0].task, importer.SingletonImportTask)
    assert len(prompts[0].task.items) == 2

    assert sorted(item.title for item in lib.items("")) == ["Rain", "Sunshine"]
    assert [album.album for album in lib.albums()] == ["Brighter Days"]
    assert session.tagged == 2


@needs_ffmpeg
def test_album_as_tracks_asks_about_each_file(tmp_path: Path) -> None:
    lib, inbox_dir = _bootstrap_temp(tmp_path, "plugins: []\n")
    for title in ("Sunshine", "Rain"):
        make_tagged_mp3(
            inbox_dir / "Mixed bag" / f"{title}.mp3", artist="Alice", title=title
        )

    def answer(prompt: ChoicePrompt) -> Decision:
        if isinstance(prompt.task, importer.SingletonImportTask):
            return Decision(importer.Action.ASIS)
        return Decision(importer.Action.TRACKS)

    session = UpbeetImportSession(lib, [inbox_dir], queue.Queue(), queue.Queue())
    seen = _run_session(session, answer, singletons=False, autotag=True)

    prompts = [m for m in seen if isinstance(m, ChoicePrompt)]
    assert len(prompts) == 3  # the folder once, then each file
    assert len(list(lib.items(""))) == 2
    # The folder's answer hands its files over without counting them, and each
    # file then counts itself, so none is counted twice.
    assert session.tagged == 2


@needs_ffmpeg
def test_abort_unwinds_the_session_and_reports_finished(tmp_path: Path) -> None:
    lib, inbox_dir = _bootstrap_temp(tmp_path, "plugins: []\n")
    make_tagged_mp3(inbox_dir / "One.mp3", artist="Artist", title="One")

    session = UpbeetImportSession(lib, [inbox_dir], queue.Queue(), queue.Queue())
    messages: list[object] = []

    def abort_on_first_prompt() -> None:
        while True:
            message = session.to_ui.get()
            messages.append(message)
            if isinstance(message, ChoicePrompt):
                session.from_ui.put(ABORT)
            if isinstance(message, Finished):
                return

    thread = threading.Thread(target=abort_on_first_prompt, daemon=True)
    thread.start()
    with import_config(singletons=True, autotag=True):
        session.run()
    thread.join(timeout=2)

    assert isinstance(messages[-1], Finished)
    # An abort is a normal end, not a failure.
    assert not any(isinstance(message, Failed) for message in messages)
    assert list(lib.items("")) == []
    assert (inbox_dir / "One.mp3").exists()


@needs_ffmpeg
def test_count_uses_beets_ignore_rules(tmp_path: Path) -> None:
    _bootstrap_temp(tmp_path, "plugins: []\n")
    folder = tmp_path / "inbox"
    make_silent_mp3(folder / "kept.mp3")
    make_silent_mp3(folder / "deeper" / "also kept.mp3")
    # beets' default ``ignore`` skips dotfiles; the counter has to as well.
    make_silent_mp3(folder / ".hidden.mp3")
    (folder / "notes.txt").write_text("not music", encoding="utf-8")

    assert _count_audio_files([folder]) == 2
    assert _count_audio_files([folder / "kept.mp3"]) == 1
    assert _count_audio_files([tmp_path / "absent"]) == 0


@needs_ffmpeg
def test_genres_reach_the_file_only_when_asked_for(tmp_path: Path) -> None:
    lib, inbox_dir = _bootstrap_temp(tmp_path, "plugins: []\n")
    make_tagged_mp3(inbox_dir / "Plain.mp3", artist="Artist", title="Plain")
    make_tagged_mp3(inbox_dir / "Genred.mp3", artist="Artist", title="Genred")

    def answer(prompt: ChoicePrompt) -> Decision:
        genres = "" if prompt.task.item.title == "Plain" else "Rock"
        return Decision(importer.Action.ASIS, genres)

    session = UpbeetImportSession(lib, [inbox_dir], queue.Queue(), queue.Queue())
    _run_session(session, answer, autotag=True)

    on_disk = {
        item.title: mediafile.MediaFile(os.fsdecode(item.path)).genres
        for item in lib.items("")
    }
    # As-is leaves the file alone; with genres filled in, they are written to
    # it as well as to the database.
    assert on_disk == {"Plain": None, "Genred": ["Rock"]}
    assert {item.title: item.genres for item in lib.items("")} == {
        "Plain": [],
        "Genred": ["Rock"],
    }


@needs_ffmpeg
def test_genres_reach_file_tags_without_autotag(tmp_path: Path) -> None:
    lib, inbox_dir = _bootstrap_temp(tmp_path, "plugins: []\n")
    make_tagged_mp3(inbox_dir / "One.mp3", artist="Alice", title="One")

    session = UpbeetImportSession(
        lib, [inbox_dir], queue.Queue(), queue.Queue(), genres="Rock; Jazz"
    )
    _run_session(session, _asis, autotag=False)

    (item,) = lib.items("")
    assert item.genres == ["Rock", "Jazz"]
    assert mediafile.MediaFile(item.path).genres == ["Rock", "Jazz"]


@needs_ffmpeg
def test_merging_a_duplicate_counts_each_file_once(tmp_path: Path) -> None:
    lib, inbox_dir = _bootstrap_temp(tmp_path, "plugins: []\n")
    for number, title in enumerate(("Sunshine", "Rain"), start=1):
        make_tagged_mp3(
            inbox_dir / "first" / f"{number} {title}.mp3",
            artist="Alice",
            title=title,
            album="Brighter Days",
        )
    first = UpbeetImportSession(
        lib, [inbox_dir / "first"], queue.Queue(), queue.Queue()
    )
    _run_session(first, _asis, singletons=False, autotag=True)

    make_tagged_mp3(
        inbox_dir / "second" / "3 Storm.mp3",
        artist="Alice",
        title="Storm",
        album="Brighter Days",
    )
    second = UpbeetImportSession(
        lib, [inbox_dir / "second"], queue.Queue(), queue.Queue()
    )
    _run_session(
        second,
        _asis,
        singletons=False,
        autotag=True,
        on_duplicate=importer.DuplicateAction.MERGE,
    )

    assert second.total == 3
    assert second.tagged == 3

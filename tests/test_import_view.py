"""In-process tests for the interactive import view's poll loop.

These drive the real page with nicegui's test client. Most stub the running
session, so the queue -> poll -> render -> choice hand-off is exercised without
running a real beets import (tests/test_import_session.py covers the pipeline).
The stub is what a browser hitting the "Import running..." hang could not get
past: a prompt sitting on ``to_ui`` that the poll timer has to pick up and
render. The last tests start real imports from the page.
"""

from __future__ import annotations

import asyncio
import queue
from pathlib import Path

import pytest
from beets import importer
from beets.library import Item
from nicegui import ui
from nicegui.testing import User

from upbeet.importing.messages import (
    ABORT,
    ChoicePrompt,
    Decision,
    DuplicatePrompt,
    Failed,
    Finished,
    FromUi,
    ToUi,
)
from upbeet.importing.runner import ImportRunner
from upbeet.services import Services
from upbeet.ui import import_view
from upbeet.ui.import_prompt import describe_task

from .helpers import make_tagged_mp3, needs_ffmpeg


class _StubSession:
    """Only the queues and counters the poll loop and choice buttons touch."""

    def __init__(self) -> None:
        self.to_ui: queue.Queue[ToUi] = queue.Queue()
        self.from_ui: queue.Queue[FromUi] = queue.Queue()
        self.total = 0
        self.tagged = 0
        self.genres = ""


@pytest.fixture
def session(monkeypatch: pytest.MonkeyPatch) -> _StubSession:
    """A stub that the runner reports as the running session."""
    stub = _StubSession()
    monkeypatch.setattr(ImportRunner, "current", property(lambda self: stub))
    return stub


def _track_task(artist: str, title: str) -> importer.SingletonImportTask:
    """A real singleton task with no candidates, as an unmatched file gives.

    The item is a real beets ``Item`` so the field editor can read and mutate
    it the way an ASIS-with-edits import does.
    """
    item = Item(artist=artist, title=title, album="", path=b"/inbox/file.mp3")
    task = importer.SingletonImportTask(None, item)
    task.candidates = []
    return task


def _album_task(artist: str, album: str, titles: list[str]) -> importer.ImportTask:
    """A real album task with no candidates, as an unmatched folder gives."""
    items = [
        Item(artist=artist, albumartist=artist, album=album, title=title, year=2020)
        for title in titles
    ]
    task = importer.ImportTask(None, [b"/inbox/Brighter Days"], items)
    task.cur_artist = artist
    task.cur_album = album
    task.candidates = []
    return task


async def test_prompt_renders_and_choice_routes_back(
    user: User, session: _StubSession
) -> None:
    session.to_ui.put(ChoicePrompt(_track_task("FACE 2 FACE", "BAD BOOMBOX")))

    await user.open("/")
    await user.should_see("Current file", retries=50)
    await user.should_see("No candidates")
    await user.should_see("Import as-is")

    user.find("Import as-is").click()
    assert session.from_ui.get(timeout=1) == Decision(importer.Action.ASIS, "")


async def test_stop_import_sends_abort(user: User, session: _StubSession) -> None:
    session.to_ui.put(ChoicePrompt(_track_task("FACE 2 FACE", "BAD BOOMBOX")))

    await user.open("/")
    await user.should_see("Stop import", retries=50)

    user.find("Stop import").click()
    assert session.from_ui.get(timeout=1) is ABORT


async def test_choice_carries_the_genres_field_as_it_reads_then(
    user: User, session: _StubSession
) -> None:
    session.to_ui.put(ChoicePrompt(_track_task("FACE 2 FACE", "BAD BOOMBOX")))

    await user.open("/")
    await user.should_see("Import as-is", retries=50)

    _input(user, "Genres").set_value("Hip-Hop; Spanish Hip-Hop")
    user.find("Import as-is").click()
    assert session.from_ui.get(timeout=1) == Decision(
        importer.Action.ASIS, "Hip-Hop; Spanish Hip-Hop"
    )


async def test_edit_fields_mutates_item_and_retags(
    user: User, session: _StubSession
) -> None:
    task = _track_task("Unknown", "untitled")
    session.to_ui.put(ChoicePrompt(task))

    await user.open("/")
    # The edit panel is open by default when there are no candidates.
    await user.should_see("Import with edits", retries=50)

    _input(user, "Title").set_value("untitled - live")
    user.find("Import with edits").click()

    # RETAG, not ASIS: only RETAG writes the edited tags into the file.
    assert session.from_ui.get(timeout=1).choice is importer.Action.RETAG
    assert task.item.title == "untitled - live"


async def test_edit_only_needs_artists_and_derives_display_name(
    user: User, session: _StubSession
) -> None:
    task = _track_task("P Money", "Gunfingers")
    session.to_ui.put(ChoicePrompt(task))

    await user.open("/")
    await user.should_see("Import with edits", retries=50)

    _input(user, "Artists").set_value("P Money; JME; Wiley")
    user.find("Import with edits").click()

    assert session.from_ui.get(timeout=1).choice is importer.Action.RETAG
    assert task.item["artists"] == ["P Money", "JME", "Wiley"]
    assert task.item["artist"] == "P Money & JME & Wiley"


async def test_album_prompt_offers_tracks_and_edits_every_track(
    user: User, session: _StubSession
) -> None:
    task = _album_task("Alice", "Brighter Days", ["Sunshine", "Rain"])
    session.to_ui.put(ChoicePrompt(task))

    await user.open("/")
    await user.should_see("Current album", retries=50)
    await user.should_see("2 tracks in Brighter Days")
    await user.should_see("Import as tracks")

    _input(user, "Album").set_value("Brighter Days (Deluxe)")
    user.find("Import with edits").click()

    assert session.from_ui.get(timeout=1).choice is importer.Action.RETAG
    assert [item.album for item in task.items] == ["Brighter Days (Deluxe)"] * 2
    # The edit left the album artists alone, and the tracks differ in title.
    assert [item.albumartist for item in task.items] == ["Alice", "Alice"]
    assert [item.title for item in task.items] == ["Sunshine", "Rain"]


async def test_album_prompt_import_as_tracks(user: User, session: _StubSession) -> None:
    session.to_ui.put(ChoicePrompt(_album_task("Alice", "Brighter Days", ["Sunshine"])))

    await user.open("/")
    await user.should_see("Import as tracks", retries=50)

    user.find("Import as tracks").click()
    assert session.from_ui.get(timeout=1).choice is importer.Action.TRACKS


async def test_duplicate_prompt_lists_every_resolution_but_ask(
    user: User, session: _StubSession
) -> None:
    session.to_ui.put(DuplicatePrompt(_track_task("FACE 2 FACE", "BAD BOOMBOX")))

    await user.open("/")
    await user.should_see("Duplicate detected", retries=50)
    for action in importer.DuplicateAction:
        if action is importer.DuplicateAction.ASK:
            await user.should_not_see(action.text)
        else:
            await user.should_see(action.text)

    user.find(importer.DuplicateAction.REMOVE.text).click()
    assert session.from_ui.get(timeout=1).choice is importer.DuplicateAction.REMOVE


async def test_counts_show_tagged_and_remaining(
    user: User, session: _StubSession
) -> None:
    session.total = 5
    session.tagged = 2

    await user.open("/")
    await user.should_see("Tagged this session: 2", retries=50)
    await user.should_see("Remaining: 3")


async def test_completion_reports_finished(user: User, session: _StubSession) -> None:
    session.to_ui.put(Finished())  # the message run() puts last

    await user.open("/")
    await user.should_see("Import finished.", retries=50)


async def test_failure_is_reported_before_completion(
    user: User, session: _StubSession
) -> None:
    session.to_ui.put(Failed(RuntimeError("boom")))
    session.to_ui.put(Finished())

    await user.open("/")
    await user.should_see("Import failed: boom", retries=50)
    # Let the poll loop take the Finished message queued behind the failure.
    await asyncio.sleep(0.5)
    assert session.to_ui.empty()
    # The completion that follows a failure must not paper over it.
    await user.should_not_see("Import finished.")


def test_describe_task_names_singletons_and_albums() -> None:
    assert describe_task(_track_task("Alice", "Sunshine")) == "Alice - Sunshine"
    album = _album_task("Alice", "Brighter Days", ["Sunshine", "Rain"])
    assert describe_task(album) == "Alice - Brighter Days (2 tracks)"


def _input(user: User, label: str) -> ui.input:
    """The input with exactly this label ("Album" also matches "Album artists")."""
    return next(
        element
        for element in user.find(kind=ui.input).elements
        if element.props.get("label") == label
    )


def _pick_source_folder(user: User, folder: str) -> None:
    user.find(kind=ui.select, content="Source folder").elements.pop().set_value(folder)


@needs_ffmpeg
async def test_start_import_without_autotag_runs_to_the_end(
    temp_library: Services, user: User, tmp_path: Path
) -> None:
    inbox = tmp_path / "music" / "_inbox"
    make_tagged_mp3(inbox / "set" / "One.mp3", artist="Alice", title="One")

    await user.open("/")
    _pick_source_folder(user, "set")
    user.find(kind=ui.checkbox, content="Autotag").click()
    _input(user, "Genres").set_value("Rock; Jazz")
    user.find("Start import").click()

    await user.should_see("Import finished.", retries=100)
    item = temp_library.lib.items("").get()
    assert (item.title, item.genres) == ("One", ["Rock", "Jazz"])
    # The folder moved out of the inbox, and the form is usable again.
    assert not (inbox / "set" / "One.mp3").exists()
    start = user.find("Start import").elements.pop()
    assert start.enabled


@needs_ffmpeg
async def test_albums_mode_asks_once_and_locks_the_run_settings(
    temp_library: Services, user: User, tmp_path: Path
) -> None:
    inbox = tmp_path / "music" / "_inbox"
    for title in ("Sunshine", "Rain"):
        make_tagged_mp3(
            inbox / "Days" / f"{title}.mp3",
            artist="Alice",
            title=title,
            album="Days",
        )

    await user.open("/")
    _pick_source_folder(user, "Days")
    user.find(kind=ui.toggle).elements.pop().set_value("albums")
    user.find("Start import").click()

    await user.should_see("Current album", retries=100)
    await user.should_see("2 tracks in Days")
    # Genres can still change mid-run; the settings that cannot, are locked.
    assert not user.find("Start import").elements.pop().enabled
    assert not user.find(kind=ui.checkbox, content="Autotag").elements.pop().enabled
    assert not user.find(kind=ui.toggle).elements.pop().enabled
    assert not user.find(kind=ui.select, content="Source folder").elements.pop().enabled
    assert _input(user, "Genres").enabled

    _input(user, "Genres").set_value("Ambient")
    user.find("Import as-is").click()

    await user.should_see("Import finished.", retries=100)
    assert sorted(item.title for item in temp_library.lib.items("")) == [
        "Rain",
        "Sunshine",
    ]
    assert [item.genres for item in temp_library.lib.items("")] == [["Ambient"]] * 2
    assert [album.album for album in temp_library.lib.albums()] == ["Days"]


@needs_ffmpeg
async def test_import_that_ends_before_the_first_poll_still_unlocks_the_form(
    temp_library: Services,
    user: User,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Nothing to ask means the session is over in milliseconds. With a slow poll
    # it is already released by the runner when the page first looks.
    monkeypatch.setattr(import_view, "_POLL_INTERVAL", 0.5)
    make_tagged_mp3(
        tmp_path / "music" / "_inbox" / "set" / "One.mp3", artist="Alice", title="One"
    )

    await user.open("/")
    _pick_source_folder(user, "set")
    user.find(kind=ui.checkbox, content="Autotag").click()
    user.find("Start import").click()

    await user.should_see("Import finished.", retries=100)
    assert user.find("Start import").elements.pop().enabled
    assert temp_library.imports.current is None


async def test_start_needs_a_source_folder(temp_library: Services, user: User) -> None:
    await user.open("/")
    user.find("Start import").click()

    await user.should_see("Pick a source folder first.")
    assert temp_library.imports.current is None

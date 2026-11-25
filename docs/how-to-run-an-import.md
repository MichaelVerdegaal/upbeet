# Run an import through Upbeet

This guide assumes Upbeet is already running and the source music folder is mounted at the same path as on the host.

## Before you start

- Only one import runs at a time. While one is active, the Import tab shows that import on every open page, in place of the setup form.
- beets reads its config from `$UPBEET_MUSIC_DIR/beets-config`, or from `BEETSDIR` if you set it. Changing the config needs a container restart.
- The source directory must be writable. Imports move successful files into the library and remove them from the source directory.

## Steps

1. Open Upbeet in a browser and select the **Import** tab. A badge on the tab shows how many files are waiting in your `_inbox`, on the Library screen too.
2. Pick the source folder from the **Source folder** dropdown. It lists the folders in your `_inbox` that have music waiting, each with its file count, and **Everything in _inbox** to import all of them in one run. Empty folders are not listed. The refresh button beside it looks at the inbox again, for files that arrived while the page was open.
3. Choose how to import it:
    - **Tracks** treats every file as its own song and asks about each one. Use it for single uploads and DJ sets.
    - **Albums** treats each folder as one album and asks once per folder.
4. **Autotag** is on by default, so beets looks up MusicBrainz/AcoustID matches and asks you to confirm each one. Uncheck it for quick as-is imports.
    - **Apply strong matches without asking** is on by default, as in `beet import`: a match beets rates strong is applied without a prompt, and you are only asked about the rest. beets decides what is strong from `match.strong_rec_thresh` in your beets config (0.04 by default, about a 96% match). Untick it to confirm every match yourself.
5. Fill in **Genres** for downstream players (for example, `Rock; Jazz`). Hover the field for a reminder of its format.
6. Click **Start import**. The form makes way for a progress bar, **Stop import**, the Genres field, and the prompt for the first track or album.
7. Answer each prompt:
    - **Apply** beside a match to import with that match. Each match shows how close it is as a percentage and which fields differ.
    - **Edit tags yourself** to set the tags, then **Import with edits** to add the file with your values. Fill in **Artists** (`; ` separated) once; the display artist is derived from it (`P Money & JME & Wiley`). Open **Display names** only to set the shown name by hand; a name set by hand is kept when the artists change later. This panel is open already when there are no matches, so a track autotag cannot match still goes in with the right tags in one pass. For an album, the edits apply to every track in the folder.
    - **Import as-is** to add the file or folder with its current tags. If **Genres** is filled in, the genres are written to the file too.
    - **Import as tracks** (albums only) to ask about each file in the folder on its own.
    - **Skip** to *not* import this file or folder: it stays where it is and the import moves to the next one.
8. If something is already in the library, the prompt offers beets' duplicate actions instead. Hover a button to see what it does.
9. When the import ends, the setup form comes back with a line that says how it ended, how many tracks were handled, and how many of those were applied without asking. Below it, a list shows where each file went in the library directory. During the run, the progress card shows the last file imported the same way.

## Changing settings during an import

**Genres** stays editable while an import runs. The value in the field when you answer a prompt is the one written to that track or album, so a typo found at track 5 is fixed for track 5 onward. Tracks already answered keep what they got; use the Library tab to correct them.

**Source folder**, **Tracks/Albums** and **Autotag** are fixed for a run. Stop the import to change them.

**Stop import** ends the run at the prompt that is showing. Between prompts it takes effect at the next one, because beets can only be stopped where it asks something. With Autotag off the only prompts are duplicates, so such a run usually cannot be stopped, and Genres is locked as well, because nothing reads it again.

With Autotag off, files are added with their tags untouched except **Genres**, which is saved to the library database and written into the files.

## Leaving and coming back

The import lives in the server, not in the page. You can reload the page, close the browser, or open Upbeet on another device: the Import tab shows the prompt the import is waiting on. Nothing is imported while no one answers. If two pages show the same prompt, the first answer counts.

## What happens next

beets moves files from `_inbox` into `library/` according to its path template and writes tags. Upbeet does not trigger Navidrome, Symfonium, or any downstream tool.

## Troubleshooting

The import writes its progress to the container's logs (`docker logs upbeet` or `docker compose logs -f upbeet`). Each session logs when it starts, when it is waiting for a choice, and when it finishes.

If the page stays on "Working: looking up matches or moving files..." and no prompt appears, the run is almost always stuck in the Autotag lookup: with **Autotag** on, beets queries MusicBrainz/AcoustID for every track before the first prompt can show, and that lookup hangs when the container cannot reach the network.

Set `UPBEET_LOG_LEVEL=DEBUG` (see [Configuration](../README.md#configuration)) and restart the container to also see beets' per-track `Looking up:` lines, which pin down the track it is stuck on. To rule out the network entirely, uncheck **Autotag** and import as-is.

# Run an import through Upbeet

This guide assumes Upbeet is already running and the source music folder is mounted at the same path as on the host.

## Before you start

- Only one import session runs at a time. While one is active, the Start import button and the settings that are fixed for a run are disabled.
- beets reads its config from `$UPBEET_MUSIC_DIR/beets-config`, or from `BEETSDIR` if you set it. Changing the config needs a container restart.
- The source directory must be writable. Imports move successful files into the library and remove them from the source directory.

## Steps

1. Open Upbeet in a browser and select the **Import** tab.
2. Pick the source folder from the **Source folder** dropdown. It is anchored at your `_inbox` (shown as a fixed prefix) and lists the folders inside it, so you just choose one (for example, `hiphop-es`).
3. Choose how to import it:
    - **Tracks** treats every file as its own song and asks about each one. Use it for single uploads and DJ sets.
    - **Albums** treats each folder as one album and asks once per folder.
4. Fill in **Genres** for downstream players (for example, `Rock; Jazz`). Hover the field for a reminder of its format.
5. **Autotag** is on by default, so beets looks up MusicBrainz/AcoustID candidates and shows the diff view. Uncheck it for quick as-is imports.
6. Click **Start import**. A progress line shows how many tracks you have tagged this session and how many are left.
7. If Autotag is on, Upbeet shows each track (or album) with its candidates. Choose:
    - **Apply** under a candidate to import with that match.
    - **Edit tags yourself** to set the tags, then **Import with edits** to add the file with your values. Fill in **Artists** (`; ` separated) once; the display artist is derived from it (`P Money & JME & Wiley`). Open **Display names** only to set the shown name by hand; a name set by hand is kept when the artists change later. This panel opens automatically when there are no candidates, so a track autotag cannot match still goes in with the right tags in one pass instead of being skipped and fixed later. For an album, the edits apply to every track in the folder.
    - **Import as-is** to add the file or folder with its current tags. If **Genres** is filled in, the genres are written to the file too.
    - **Import as tracks** (albums only) to ask about each file in the folder on its own.
    - **Skip** to *not* import this file or folder: it stays where it is and the import moves to the next one.
    - **Stop import**, beside the prompt's title, to stop the whole session.
8. If beets detects a duplicate, choose an action from the duplicate prompt.
9. When the session finishes, the status changes to "Import finished." and the settings unlock.

## Changing settings during an import

**Genres** stays editable while an import runs. The value in the field when you answer a prompt is the one written to that track or album, so a typo found at track 5 is fixed for track 5 onward. Tracks already answered keep what they got; use the Library tab to correct them.

**Source folder**, **Tracks/Albums** and **Autotag** are fixed for a run. Stop the import to change them.

**Stop import** is on the prompt, so it ends the session at the prompt that is showing. With Autotag off the only prompts are duplicates, and Genres is locked as well, because nothing reads it again.

With Autotag off, files are added with their tags untouched, and **Genres** is saved to the library database only. Turn Autotag on and use **Import as-is** to also write the genres into the files.

## What happens next

beets moves files from `_inbox` into `library/` according to its path template and writes tags. Upbeet does not trigger Navidrome, Symfonium, or any downstream tool.

## Troubleshooting

The import writes its progress to the container's logs (`docker logs upbeet` or `docker compose logs -f upbeet`). Each session logs when it starts, when it is waiting for a choice, and when it finishes.

If the status sits on "Import running..." and no track prompt appears, the run is almost always stuck in the Autotag lookup: with **Autotag** on, beets queries MusicBrainz/AcoustID for every track before the first prompt can show, and that lookup hangs when the container cannot reach the network. The logs stop after `Import session run() started`.

Set `UPBEET_LOG_LEVEL=DEBUG` (see [Configuration](../README.md#configuration)) and restart the container to also see beets' per-track `Looking up:` lines, which pin down the track it is stuck on. To rule out the network entirely, uncheck **Autotag** and import as-is.

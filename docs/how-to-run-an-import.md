# Run an import through Upbeet

This guide assumes Upbeet is already running and the source music folder is mounted at the same path as on the host.

## Before you start

- Only one import session runs at a time. If a session is already active, the Start import button is disabled.
- beets reads its config from `$UPBEET_MUSIC_DIR/beets-config`, or from `BEETSDIR` if you set it. Changing the config needs a container restart.
- The source directory must be writable. Imports move successful files into the library and remove them from the source directory.

## Steps

1. Open Upbeet in a browser and select the **Import** tab.
2. Pick the source folder from the **Source folder** dropdown. It is anchored at your `_inbox` (shown as a fixed prefix) and lists the folders inside it, so you just choose one (for example, `hiphop-es`).
3. Fill in **Genres** for downstream players (for example, `Rock; Jazz`). Hover the field for a reminder of its format.
4. **Autotag** is on by default, so beets looks up MusicBrainz/AcoustID candidates and shows the diff view. Uncheck it for quick as-is imports.
5. Click **Start import**. A progress line shows how many tracks you have tagged this session and how many are left.
6. If Autotag is on, Upbeet shows each track with its candidates. Choose:
    - **Apply** under a candidate to import with that match.
    - **Edit fields** to set the tags yourself, then **Import with edits** to add the file with your values. Fill in **Artists** (`; ` separated) once; the display artist is derived from it (`P Money & JME & Wiley`). This panel opens automatically when there are no candidates, so a track autotag cannot match still goes in with the right tags in one pass instead of being skipped and fixed later.
    - **Import as-is** to add the file with its current tags, unchanged.
    - **Skip** to *not* import this file: it stays where it is and the import moves to the next track.
    - **Abort** to stop the whole session.
7. If beets detects a duplicate, choose an action from the duplicate prompt.
8. When the session finishes, the status changes to "Import finished."

## What happens next

beets moves files from `_inbox` into `library/` according to its path template and writes tags. Upbeet does not trigger Navidrome, Symfonium, or any downstream tool.

## Troubleshooting

The import writes its progress to the container's logs (`docker logs upbeet` or `docker compose logs -f upbeet`). Each session logs when it starts, when it is waiting for a choice, and when it finishes.

If the status sits on "Import running..." and no track prompt appears, the run is almost always stuck in the Autotag lookup: with **Autotag** on, beets queries MusicBrainz/AcoustID for every track before the first prompt can show, and that lookup hangs when the container cannot reach the network. The logs stop after `Import session run() started`.

Set `UPBEET_LOG_LEVEL=DEBUG` (see [Configuration](../README.md#configuration)) and restart the container to also see beets' per-track `Looking up:` lines, which pin down the track it is stuck on. To rule out the network entirely, uncheck **Autotag** and import as-is.

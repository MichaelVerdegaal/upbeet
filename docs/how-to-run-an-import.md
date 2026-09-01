# Run an import through Upbeet

This guide assumes Upbeet is already running and the source music folder is mounted at the same path as on the host.

## Before you start

- Only one import session runs at a time. If a session is already active, the Start import button is disabled.
- beets reads its config from `$UPBEET_MUSIC_DIR/beets-config`, or from `BEETSDIR` if you set it. Changing the config needs a container restart.

## Steps

1. Open Upbeet in a browser and select the **Import** tab.
2. Enter the absolute path to the source folder. The field starts at your `_inbox` and suggests the folders under it, so you can usually pick from the list. The container path must match the host path (for example, `/home/michael/music/_inbox/hiphop-es`).
3. Fill in **Genre** if your path template uses it, and **Genres** for downstream players. Hover either field for a reminder of its format and purpose.
4. Check **Autotag** if you want beets to look up MusicBrainz/AcoustID candidates and show the diff view. Leave it unchecked for quick as-is imports.
5. Click **Start import**.
6. If Autotag is on, Upbeet shows each track with its candidates. Choose:
    - **Apply** under a candidate to import with that match.
    - **As-is** to import the file without changing tags.
    - **Skip** to leave the file out of the library.
    - **Abort** to stop the session.
7. If beets detects a duplicate, choose an action from the duplicate prompt.
8. When the session finishes, the status changes to "Import finished."

## What happens next

beets copies files from `_inbox` into `library/` according to its path template and writes tags. Upbeet does not trigger Navidrome, Symfonium, or any downstream tool.

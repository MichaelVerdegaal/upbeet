# Set genres on tracks already in the library

Use this to change the `genres` field on items that are already in beets, like renaming a genre across the back catalogue.

## Steps

1. Open Upbeet and select the **Library** tab.
2. Enter a beets query in the **Query** field. Use beets' own query syntax, for example:
    - `genres:Rock` to match items currently tagged Rock.
    - `artist:Radiohead` to match an artist.
    - Leave it empty to match everything.
3. Click **Query** to see the matched items.
4. Enter the new value in the **genres** field, for example `Hip-Hop; Spanish Hip-Hop`.
5. Click **Set genres**.
6. Review the count in the confirmation dialog. Upbeet shows how many items will change before writing anything.
7. Click **Apply** to write the tags and update the database.

## Find the tracks that have no genre yet

The **Genres** filter only matches genres that already exist, so it can't
surface the tracks that are still untagged. To work through those:

1. Tick **Only songs without a genre**. The table narrows to items whose
   `genres` field is empty.
2. Choose the genres to apply in the **Genres** select.
3. Click **Set genres**, review the count, and **Apply**. The tagged tracks
   drop out of the view, so the list is always what's still untagged.

The toggle overrides the Genres filter's normal matching, but the Genres select
still names the values that **Set genres** writes.

## How beets stores genres

`genres` is a multi-valued field. beets splits the string you type on semicolons, so `Hip-Hop; Spanish Hip-Hop` becomes two values. Upbeet displays them joined with `; ` in the table.

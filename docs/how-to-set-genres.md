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

## How beets stores genres

`genres` is a multi-valued field. beets splits the string you type on semicolons, so `Hip-Hop; Spanish Hip-Hop` becomes two values. Upbeet displays them joined with `; ` in the table.

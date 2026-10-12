# Set genres on tracks already in the library

Use this to change the `genres` field on items that are already in beets, like renaming a genre across the back catalogue.

## Steps

1. Open Upbeet and select the **Library** tab.
2. Enter a beets query in the **Query** field. Use beets' own query syntax, for example:
    - `genres:Rock` to match items currently tagged Rock.
    - `artist:Radiohead` to match an artist.
    - Leave it empty to match everything.
3. Click **Query** to see the matched items. The line under the controls says how many there are.
4. Optionally narrow them further with **Filter by genre**, which keeps songs that have any of the chosen genres.
5. Click **Set genres...**.
6. Type the new value in the **Genres** field, for example `Hip-Hop; Spanish Hip-Hop`. The dialog says how many items will change before anything is written.
7. Click **Apply** to write the tags and update the database.

Set genres replaces the whole genres value on the items shown, and acts on exactly those items, not on the whole library.

## Find the tracks that have no genre yet

The **Filter by genre** select only matches genres that already exist, so it can't
surface the tracks that are still untagged. To work through those:

1. Tick **Only songs without a genre**. The table narrows to items whose
   `genres` field is empty, and the genre filter switches off.
2. Click **Set genres...**, type the genres, and **Apply**. The tagged tracks
   drop out of the view, so the list is always what's still untagged.

## How beets stores genres

`genres` is a multi-valued field. beets splits the string you type on semicolons, so `Hip-Hop; Spanish Hip-Hop` becomes two values. Upbeet displays them joined with `; ` in the table.

## Moving around the table

The table shows 50 songs per page and loads only the page you are on. Click a column header to sort the whole result. With focus outside a text field, Up and Down move the cursor, Left and Right change page, and Enter opens the editor for the highlighted row.

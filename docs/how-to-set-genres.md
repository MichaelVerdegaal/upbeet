# Set genres on tracks already in the library

Use this to change the `genres` field on items that are already in beets, like renaming a genre across the back catalogue.

## Steps

1. Open Upbeet and select the **Library** tab.
2. Enter a beets query in the **Search** field and press Enter. Use beets' own query syntax, for example:
    - `genres:Rock` to match items currently tagged Rock.
    - `artist:Radiohead` to match an artist.
    - Leave it empty to match everything.
3. Optionally narrow the result with **Genre**, which keeps tracks that have any of the chosen genres.
4. Click **Set genres on N tracks**. The button says how many tracks the search and the genre filter show, over all pages.
5. Type the new value in the **Genres** field, for example `Hip-Hop; Spanish Hip-Hop`.
6. Click **Apply** to write the tags and update the database.

Set genres replaces the whole genres value on the tracks shown, and acts on exactly those tracks, not on the whole library.

## Find the tracks that have no genre yet

1. Pick **(no genre)** in the **Genre** filter. The table narrows to tracks whose `genres` field is empty.
2. Click **Set genres on N tracks**, type the genres, and **Apply**. The tagged tracks drop out of the view, so the list is always what is still untagged.

**(no genre)** combines with other genres: with `(no genre)` and `Rock` chosen, the table shows the untagged tracks and the Rock ones.

## How beets stores genres

`genres` is a multi-valued field. beets splits the string you type on semicolons, so `Hip-Hop; Spanish Hip-Hop` becomes two values. Upbeet displays them joined with `; ` in the table.

## Moving around the table

The table shows 50 tracks per page and loads only the page you are on. Click a column header to sort the whole result. With focus outside a text field, Up and Down move the highlight, Left and Right change page, and Enter opens the editor for the highlighted row.

In the editor, Ctrl+Enter saves and closes. Page Up and Page Down (or the arrows in the corner) save your changes and open the previous or next row, so you can work down a list without closing the dialog. Cancel and Esc close without saving.

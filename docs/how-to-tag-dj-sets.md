# Tag a DJ set or a full-set upload

A recorded DJ set, a festival stream, or an album ripped as one long file has no
song name and often no real album. The source title is usually a mix of three
things: the performer, the channel or festival that presented it, and the
edition or date. Four fields (`title`, `artist`, `album`, `year`) leave one of
those three without a home, which is why these uploads land in the wrong slots.

The `albumartist` field is the fourth home. Use it for the presenter, so the
performer keeps the `artist` slot.

## The mapping

| field          | holds                   | example                               |
| -------------- | ----------------------- | ------------------------------------- |
| `artists`      | performer               | `Ceeya; Nemesis`                      |
| `albumartists` | presenter               | `Let It Roll`                         |
| `album`        | presenter plus edition  | `Let It Roll 2024`                    |
| `title`        | performer plus occasion | `Ceeya & Nemesis at Let It Roll 2024` |
| `year`         | year of the performance | `2024`                                |

The editor fills in the `artist` and `albumartist` display names from these
(`Ceeya & Nemesis`, `Let It Roll`). Open **Display names** in the editor only if
you want to set either by hand.

The title repeats the artist and album on purpose. A set has no track name, so
the title is the only field carrying the set's own identity, and it is the field
a player shows in full in the queue and in search results. With a one-track
album there is nothing else in the album view for the repeat to crowd out.

## Steps

1. Open Upbeet and select the **Library** tab.
2. Query for the item and click its row to open the editor.
3. Fill the fields per the mapping above. The **Album artists** and **Album**
    inputs autocomplete from the album artists and albums already saved in your
    library, so a festival you have filed before completes as you type.
4. Click **Save**.

## Self-released mixes

When the performer and the presenter are the same person, set `artists` and
`albumartists` to that person and use `album` as a bucket for their mixes:

```
artists       pisca
albumartists  pisca
album         pisca
title         old d&b / breakcore / other mix to agonize to
year          2023
```

## Choosing the album

The album is the browse container, so pick the smallest one that holds more than
one set. Split a festival by edition only when you have more than one edition
(`Let It Roll 2022`, `Let It Roll 2024`). Keep a podcast series as one album and
put the episode number in the title. Splitting a series that only ever has one
set per year fills the album grid with one-track entries.

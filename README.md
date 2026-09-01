# Upbeet

A thin browser front-end for [beets](https://github.com/beetbox/beets).

Upbeet does two things:

1. Browse and edit items already in the beets library.
2. Drive an interactive beets `ImportSession` from the browser.

It is built with [NiceGUI](https://nicegui.io/), packaged with [uv](https://docs.astral.sh/uv/),
and uses beets as a library rather than reimplementing its data model or query syntax.

## Deploy with Docker

Needs Linux and Docker. Nothing else, and no checkout of this repository.

1. Point Upbeet at the directory holding your beets config and music:

    ```bash
    export UPBEET_MUSIC_DIR=/home/michael/music
    ```

2. Run it:

    ```bash
    docker run -d --name upbeet --restart unless-stopped -p 8317:8080 \
        --user "$(id -u):$(id -g)" \
        -e UPBEET_MUSIC_DIR -e HOME \
        -v "$UPBEET_MUSIC_DIR:$UPBEET_MUSIC_DIR" \
        ghcr.io/michaelverdegaal/upbeet
    ```

Open http://localhost:8317.

Copy step 2 as it stands. `-e UPBEET_MUSIC_DIR -e HOME` forward the host's values
rather than naming them, and `id` supplies the uid, so only step 1 differs
between hosts.

To update:

```bash
docker pull ghcr.io/michaelverdegaal/upbeet
docker rm -f upbeet
```

then run step 2 again.

## Deploy with Docker Compose

This one needs a checkout, because it builds the image from the `Dockerfile` in
this repository rather than pulling a published one. Edit the two values at the
top of [`compose.yaml`](compose.yaml), then:

```bash
docker compose up -d --build
```

Update with `git pull && docker compose up -d --build`.

## Configuration

`UPBEET_MUSIC_DIR` is the only variable Upbeet needs. It is a host path, mounted
into the container at that same path, so an absolute path means the same thing on
both sides. Hold onto that identity: a path that resolves on the host resolves to
the same place in the container. Every other setting below is about making the
paths agree with it.

Three places have to point at the same music and config:

- the deployment: `UPBEET_MUSIC_DIR`, the bind mount, and the uid the container
    runs as (`--user`, or `user:` in `compose.yaml`);
- beets' own `config.yaml`: `directory:`, `library:`, and `import.log:`;
- two variables for setups that do not follow the default layout: `BEETSDIR` and
    `HOME`.

### A worked example

One Linux host, user `michael`, uid and gid 1000. Music, database, and config all
live under one directory:

```
/home/michael/music/        <- UPBEET_MUSIC_DIR
├── beets-config/
│   ├── config.yaml
│   ├── beets.db
│   └── import.log
├── library/                <- the tagged, filed music
└── _inbox/                 <- drop new music here to import it
```

`UPBEET_MUSIC_DIR` is `/home/michael/music`. In `compose.yaml` that is the one
value the two anchors and the bind mount derive from:

```yaml
x-music-dir: &music-dir /home/michael/music

services:
  upbeet:
    user: "1000:1000"
    environment:
      UPBEET_MUSIC_DIR: *music-dir
    volumes:
      - type: bind
        source: *music-dir
        target: *music-dir
```

`config.yaml` names its paths in full, each one under
`/home/michael/music`:

```yaml
directory: /home/michael/music/library
library: /home/michael/music/beets-config/beets.db
import:
  log: /home/michael/music/beets-config/import.log
```

Every path there sits under the one directory the mount exposes, so each resolves
to the same place inside the container as on the host. Nothing points at a home
directory, so `HOME` is not needed and nothing depends on where beets is
installed, so `BEETSDIR` is not either.

### How config.yaml paths are interpreted

- Relative paths resolve against `BEETSDIR`, the directory holding `config.yaml`.
    Upbeet sets `BEETSDIR` to `$UPBEET_MUSIC_DIR/beets-config`, so the worked
    example can drop the repetition:

    ```yaml
    directory: ../library
    library: beets.db
    import:
      log: import.log
    ```

- Absolute paths are used verbatim. They work as long as they fall under
    `UPBEET_MUSIC_DIR`, the only host path the container can see.

- `~` expands against `HOME`. Inside the container `HOME` is `/app`, so `~` paths
    break unless you forward the host home (`-e HOME`) and it too sits under the
    mount. Prefer relative or absolute paths and leave `HOME` unset.

Every path must exist inside the container. A `library:` whose directory is not
mounted makes Upbeet stop at startup with the missing path named, rather than
opening an empty library somewhere else.

### Migrating an existing beets library

A stock beets install keeps `config.yaml` at `~/.config/beets/`, the database
beside it, and `directory:` pointing at wherever the music already is. Two things
carry stale paths into a fresh container: the `directory:` and `library:` lines,
and the absolute path beets has stored for every track in the database.

1. Pick the host directory that already holds your music as `UPBEET_MUSIC_DIR`.
    Because the mount keeps that path identical in the container, the track paths
    in the database still resolve. If music and config sit in different trees,
    choose a parent that contains both.

2. Copy `config.yaml` and the database into `$UPBEET_MUSIC_DIR/beets-config/`, or
    point `BEETSDIR` at their current directory and mount that directory too.

3. Rewrite `directory:` and `library:` to absolute paths under
    `$UPBEET_MUSIC_DIR`, or to paths relative to the config directory. Drop any
    `~` and any path left over from the old location.

4. Start Upbeet. If a path is wrong it stops at startup and names it.

Moving the audio files themselves to a new location is a separate step: the
database stores each track's absolute path, so run `beet update` or `beet move`
on the host first. Upbeet does not relocate an existing library for you.

### Plugins

The image ships the dependencies for the beets plugins most configs enable:
`chroma`, `lastgenre`, `web`, `fetchart`, `embedart`, `lyrics` and `scrub`.
Anything else in your `plugins:` line still loads if it is pure beets, but a
plugin needing a package that is not installed is skipped with an error in the
container log.

For `replaygain`, set `backend: ffmpeg` or `backend: mp3gain` - both commands are
in the image. The GStreamer backend is not.

Upbeet has no configuration of its own, and stores nothing outside the mount.

### Logs

Upbeet logs to stderr, so `docker logs upbeet` (or `docker compose logs -f
upbeet`) shows startup, the import lifecycle, and beets' own messages. The level
comes from `UPBEET_LOG_LEVEL`, `INFO` by default. Set it to `DEBUG` to see beets'
per-track `Looking up:` lines, which is where an Autotag import stalls when it
cannot reach MusicBrainz/AcoustID.

## Run from source

```bash
uv run python -m upbeet.ui.main
```

`UPBEET_MUSIC_DIR` and `BEETSDIR` apply here too; with neither set, beets uses
its default config location.

## Documentation

- [Run an import](docs/how-to-run-an-import.md)
- [Set genres on existing tracks](docs/how-to-set-genres.md)
- [Why this drives ImportSession directly](docs/explanation/why-importsession.md)

## Scope

- No playback, no Navidrome/Symfonium integration, no AI.
- No user accounts; single-user on a trusted network.
- No database of its own; `beets.db` is the source of truth.

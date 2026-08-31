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
into the container at that same path, so an absolute path typed into the import
screen means the same thing on both sides. Upbeet expects beets' config
directory inside it:

```
/home/michael/music/        <- UPBEET_MUSIC_DIR
├── beets-config/
│   ├── config.yaml
│   └── beets.db
├── library/
└── _inbox/
```

Two optional variables cover setups that do not match:

- `BEETSDIR` - the directory holding `config.yaml`, if it is not
    `$UPBEET_MUSIC_DIR/beets-config`. beets resolves relative paths in that config,
    such as `library:`, against it.

- `HOME` - only read if `config.yaml` uses `~` paths (`~/music/library`). It must
    be the host home those expand against. Writing those paths relative to the
    config directory instead drops the variable:

    ```yaml
    directory: ../library
    library: beets.db
    ```

Every path in `config.yaml` must exist inside the container. A `library:` whose
directory is not mounted makes Upbeet stop at startup with the missing path
named, rather than opening an empty library somewhere else.

### Plugins

The image ships the dependencies for the beets plugins most configs enable:
`chroma`, `lastgenre`, `web`, `fetchart`, `embedart`, `lyrics` and `scrub`.
Anything else in your `plugins:` line still loads if it is pure beets, but a
plugin needing a package that is not installed is skipped with an error in the
container log.

For `replaygain`, set `backend: ffmpeg` or `backend: mp3gain` - both commands are
in the image. The GStreamer backend is not.

Upbeet has no configuration of its own, and stores nothing outside the mount.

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

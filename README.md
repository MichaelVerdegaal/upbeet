# Upbeet

A thin browser front-end for [beets](https://github.com/beetbox/beets).

Upbeet does two things:

1. Browse and edit items already in the beets library.
2. Drive an interactive beets `ImportSession` from the browser.

It is built with [NiceGUI](https://nicegui.io/), packaged with [uv](https://docs.astral.sh/uv/),
and uses beets as a library rather than reimplementing its data model or query syntax.

## Run locally

```bash
uv run python -m upbeet.ui.main
```

Open http://localhost:8080. `BEETSDIR` applies here too; without it beets uses
its default config location.

## Run with Docker Compose

`compose.yaml` carries the paths literally; edit them to match your host, then:

```bash
docker compose up --build
```

## Run with Docker

Without Compose, pass the same configuration on the command line:

```bash
docker build -t upbeet .
docker run --rm -p 8080:8080 --user 1000:1000 \
  -e HOME=/home/michael \
  -e BEETSDIR=/home/michael/music/beets-config \
  -v /home/michael/music:/home/michael/music:rw \
  -v /home/michael/music/_inbox:/home/michael/music/_inbox:ro \
  upbeet
```

Each mount uses the same path inside the container as on the host, so an
absolute path typed into the import screen resolves in both.

## Configuration

Upbeet has no configuration of its own. Two environment variables control where
beets looks:

- `BEETSDIR` - the directory holding beets' `config.yaml`. beets resolves relative
  paths in that config, such as `library:`, against it.
- `HOME` - the `~` paths in `config.yaml` (`~/music/library`,
  `~/music/beets-config/beets.db`) expand against it, so it must match the host
  home for them to resolve to the mounted directories.

## Documentation

- [Run an import](docs/how-to-run-an-import.md)
- [Set genres on existing tracks](docs/how-to-set-genres.md)
- [Why this drives ImportSession directly](docs/explanation/why-importsession.md)

## Scope

- No playback, no Navidrome/Symfonium integration, no AI.
- No user accounts; single-user on a trusted network.
- No database of its own; `beets.db` is the source of truth.

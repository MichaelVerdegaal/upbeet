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

Open http://localhost:8080.

## Run with Docker Compose

Adjust the host paths in `.env` or set the environment variables, then:

```bash
docker compose up --build
```

## Documentation

- [Run an import](docs/how-to-run-an-import.md)
- [Set genres on existing tracks](docs/how-to-set-genres.md)
- [Why this drives ImportSession directly](docs/explanation/prior-art.md)

## Scope

- No playback, no Navidrome/Symfonium integration, no AI.
- No user accounts; single-user on a trusted network.
- No database of its own; `beets.db` is the source of truth.

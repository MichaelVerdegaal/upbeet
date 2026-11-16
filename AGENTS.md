# AGENTS.md

## Project

Upbeet is a thin NiceGUI front-end for beets. See the project brief for the full
specification, non-goals, and milestone plan.

## Stack

- Python 3.13
- uv for packaging
- nicegui for the UI
- beets as a library

## Layout

- `upbeet/bootstrap.py` - beets process-global bootstrap.
- `upbeet/services.py` - `Services`: the library, the import runner and the
    suggestions, built once in `ui/main.py` and passed to every view.
- `upbeet/items.py` - library item reads, writes, and the field table the views
    render. The functions that read or write items take the `Library` they work on.
- `upbeet/browser.py` - the library table's query, sort, page and cursor state,
    with no NiceGUI in it.
- `upbeet/suggestions.py`, `upbeet/folders.py` - input suggestions, from the
    library and from disk. The library ones follow `Library.revision`, so
    nothing invalidates them by hand.
- `upbeet/importing/` - ImportSession subclass, `genre_writer.py` (writes Genres
    to the files of as-is imports), the `ToUi`/`FromUi` message
    dataclasses (`messages.py`), the one-session runner, config overrides.
- `upbeet/ui/` - NiceGUI views and entry point. `library_view.py` and
    `import_view.py` each hold a panel class that owns the page's state;
    `import_prompt.py` renders the prompts the importer waits on.
- `tests/` - Unit tests.
- `docs/` - Documentation.

## Commands

Run locally:

```bash
uv run python -m upbeet.ui.main
```

Run tests:

```bash
uv run pytest
```

Build Docker image:

```bash
docker build -t upbeet .
```

## Testing the UI

UI tests run the real page in-process with nicegui's test client, no browser and
no server: `ui.run(root=lambda: build_ui(services))` under `nicegui.testing`. See
`tests/conftest.py` for the `user` and `temp_library` fixtures (`temp_library` is
the `Services` around a throwaway library) and `tests/test_import_view.py` for
the interactive-import poll loop.

The client has no Vue, so a table's `rowClick` and `request` events do not fire
by themselves and table rows are not text on the page. Read the rows from the
`ui.table` element and use `fire` in `tests/helpers.py` to deliver the event the
browser would send.

Drive the UI this way, not with a real browser. This project runs in a web
sandbox that kills spawned Chromium/server processes, so Playwright-style tests
are a dead end here; the `User` client runs timers and event handlers in the
app's own event loop, which is what the import view's poll loop needs.

One path is not reproducible in-process: a browser reconnecting after a server
restart (one process means one poll timer). If that regresses, reproduce it
against a running container and read the connect/disconnect and poll-loop log
lines in `ui/main.py` and `ui/import_view.py` to see which link fails.

## Deployment

`.github/workflows/publish.yml` runs the tests, then builds and pushes
`ghcr.io/michaelverdegaal/upbeet` on every push to `main` and every `v*` tag.
The `docker run` quick start in the README uses that published image and needs
no checkout. `compose.yaml` instead builds from the `Dockerfile` in the checkout
(`build: .`), so a compose deployment tracks the working tree, not the last
published tag.

## Non-goals

No playback, no downstream integrations, no AI, no auth, no multi-user, no
parallel library database, no REST API, no plugin system of our own.

## Formatting requirements

Avoid the stylistic tics common to LLM output. Don't inflate importance: skip phrases like "stands as a testament to", "plays a vital/pivotal/crucial role", "rich tapestry", "vibrant", "underscores its significance", or claims that some mundane detail "reflects a broader" trend. Don't tack present-participle commentary onto sentence ends ("..., highlighting its impact", "..., cementing its legacy"). Cut the recurring vocabulary: delve, boasts (meaning has), showcase, foster, robust, meticulous, landscape (figurative), realm, nestled, leverage. Don't overuse the rule of three or "not only X but Y" / "it's not just X, it's Y" parallelism. Prefer plain verbs (wrote, not authored;
used, not utilized; has, not features). Use straight quotes and apostrophes, no em-dashes, no curly quotes. Don't end with a "Conclusion" or "In summary" restatement, and don't add a "Despite its challenges..." wrap-up. Don't pad with hedges ("it's important to note", "it's worth mentioning").
Don't add knowledge- cutoff or "based on available information" disclaimers. Don't over-bold, don't turn every list item into "**Bolded label**: explanation", and don't put every section in Title Case. Match length and formality to the task; default to ASD-STE100 Simplified Technical English, concrete specifics over generic praise, and a real voice over a neutral encyclopedic hum.

Don't restate the takeaway after demonstrating it: if a section, example, or code sample already makes the point, don't add a sentence explaining what it shows or why it matters. In documentation, describe what something does once; skip the closing "this ensures/enables..." interpretation. State things plainly instead of through stock indirect formulas: write "this is slow" not "performance leaves something to be desired", "the team disagreed" not "tensions began to surface". Plain statements are shorter and easier to follow than dressed-up ones. Don't resolve everything in one pass. It's fine, often better, to deliver the core change, name what's left open, and stop. Prefer "X works now; Y and Z are untouched" over silently expanding scope to tie up every loose end. Open questions and known limitations are allowed to stay open.

For generated code: don't docstring or comment trivial functions; comment only where logic is non-obvious. Use specific, contextual names, not generic data/result/temp/process_data. Add error handling only where a failure can actually occur; never wrap everything in broad try/except that swallows exceptions. Don't over-engineer: no repository patterns, abstract base classes, factories, or dependency injection for problems that don't need them. Prefer stdlib over pulling a library per sub-problem; don't grow the dependency list unnecessarily. Clean up after iteration: remove dead code, unused functions, and orphaned imports rather than leaving them. Calibrate structure to the actual requirement instead of applying "best practice" boilerplate by default. Stay within the asked scope: don't opportunistically refactor, rename, or add tests/features that weren't requested.
Mention them as follow-ups instead.

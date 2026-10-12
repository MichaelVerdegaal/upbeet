# Why Upbeet drives ImportSession directly

## What Upbeet does

Upbeet runs a real beets `ImportSession` inside the same process as the NiceGUI web interface. When the importer needs a decision, it puts the task on a thread-safe queue and blocks. A NiceGUI timer polls that queue and renders the diff view. The user's choice goes back on a second queue, unblocking the importer.

This avoids:

- A separate database for import state.
- A REST API between the browser and the importer.
- Reimplementing beets' candidate lookup, distance scoring, or choice logic.

## Why

Driving a real `ImportSession` means Upbeet does exactly what beets does. The import runs through beets' own pipeline, so its behavior cannot drift from the `beet import` command. The browser only supplies the decisions a terminal prompt would.

Other web front-ends for beets rebuild parts of the import pipeline or run beets as a separate process behind an HTTP layer. Both add a layer that can diverge from beets and has to be kept in step with it. Upbeet has no such layer.

## How the two sides talk

The importer thread puts one message at a time on `to_ui`: a prompt for a track or an album, a duplicate prompt, a failure, or the end of the session. The page answers on `from_ui` with the choice and the Genres value as it reads at that moment, or with a request to stop. All of these are small dataclasses in `upbeet/importing/messages.py`.

beets reads its import settings from one global config while a session runs, so there can be only one session at a time and only the importer thread changes that config. `ImportRunner` enforces the first rule and `import_config` restores the settings when the session ends. Genres reach beets through the same config, written as each answer arrives, in the stage that applies the choice. That is why a correction applies from the next answered track on.

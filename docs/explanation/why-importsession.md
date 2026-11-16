# Why Upbeet drives ImportSession directly

## What Upbeet does

Upbeet runs a real beets `ImportSession` inside the same process as the NiceGUI web interface. When the importer needs a decision, it publishes the task as the session's pending prompt and blocks. A NiceGUI timer on each open page reads the session and renders the prompt. The user's answer unblocks the importer.

This avoids:

- A separate database for import state.
- A REST API between the browser and the importer.
- Reimplementing beets' candidate lookup, distance scoring, or choice logic.

## Why

Driving a real `ImportSession` means Upbeet does exactly what beets does. The import runs through beets' own pipeline, so its behavior cannot drift from the `beet import` command. The browser only supplies the decisions a terminal prompt would.

Other web front-ends for beets rebuild parts of the import pipeline or run beets as a separate process behind an HTTP layer. Both add a layer that can diverge from beets and has to be kept in step with it. Upbeet has no such layer.

## How the two sides talk

The session object holds everything a page needs as plain attributes: the prompt the importer is waiting on (a track, an album, or a duplicate), the progress counters, and how the session ended. The page answers with `session.answer(prompt, choice, genres)`, passing the Genres value as it reads at that moment, or stops the run with `session.abort()`. The prompt and answer types are small dataclasses in `upbeet/importing/messages.py`.

Because the prompt is state and not a message, a page that is reloaded or opened on another device mid-import shows the same prompt. The session only accepts an answer to the prompt it is waiting on, so a second answer from another page is ignored. Closing the browser does not stop an import: it waits at its prompt until a page answers or stops it.

beets reads its import settings from one global config while a session runs, so there can be only one session at a time and only the importer thread changes that config. `ImportRunner` enforces the first rule and `import_config` restores the settings when the session ends. Genres reach beets through the same config, written as each answer arrives, in the stage that applies the choice. That is why a correction applies from the next answered track on.

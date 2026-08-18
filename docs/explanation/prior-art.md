# Why Upbeet drives ImportSession directly

[TODO(user): This page needs the owner's rationale. The agent can verify the mechanics, but the "why" belongs to you.]

## What Upbeet does

Upbeet runs a real beets `ImportSession` inside the same process as the NiceGUI web interface. When the importer needs a decision, it puts the task on a thread-safe queue and blocks. A NiceGUI timer polls that queue and renders the diff view. The user's choice goes back on a second queue, unblocking the importer.

This avoids:

- A separate database for import state.
- A REST API between the browser and the importer.
- Reimplementing beets' candidate lookup, distance scoring, or choice logic.

## What the prior art did differently

Both projects in the workspace run beets from a web front-end, but neither takes the same approach.

`beets-flask` reimplements large parts of the beets import pipeline as async generators, wraps every stage in progress-tracking decorators, and stores session state in its own database tables. The result is a thick middle layer that mirrors beets internals rather than delegating to them.

`beets-web-manager` keeps beets on the host and communicates with it through a separate "beets control agent" process over HTTP. Import jobs are spawned as subprocesses and polled through a job store.

## Why this matters

[TODO(user): Why is the queue approach the right trade-off for your pipeline? What about subprocess or state-machine designs ruled them out?]

## Open questions

- [TODO(user)] Confirm whether the owner wants to mention specific pain points with beets-flask or beets-web-manager.
- [TODO(user)] Add any constraints from the TrueNAS/Compose setup that influenced the choice.

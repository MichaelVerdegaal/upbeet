#!/bin/bash
# Provision a Claude Code on the web session so the test suite can run.
set -euo pipefail

# Local checkouts bring their own toolchain; only the remote image needs this.
if [ "${CLAUDE_CODE_REMOTE:-}" != "true" ]; then
  exit 0
fi

export DEBIAN_FRONTEND=noninteractive

# Stay quiet unless a command actually fails. The image carries third-party
# PPAs this network cannot reach, and apt reports them on every update.
run_quietly() {
  local log status=0
  log="$(mktemp)"
  if [ "$(id -u)" -ne 0 ]; then
    set -- sudo "$@"
  fi
  "$@" >"$log" 2>&1 || status=$?
  if [ "$status" -ne 0 ]; then
    cat "$log" >&2
  fi
  rm -f "$log"
  return "$status"
}

# The same two system packages the Dockerfile installs: ffmpeg generates the
# audio fixtures the tests import, and libchromaprint-tools provides the fpcalc
# binary that bootstrap() looks for.
if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v fpcalc >/dev/null 2>&1; then
  run_quietly apt-get update
  run_quietly apt-get install -y --no-install-recommends \
    ffmpeg \
    libchromaprint-tools
fi

cd "$CLAUDE_PROJECT_DIR"

# Dev group included, so pytest is available.
uv sync --quiet

# ruff is not a project dependency, and the base image ships its own build.
# Match the revision prek.toml pins so a session lints the way the pre-commit
# hooks do rather than however old the image happens to be.
ruff_version="$(awk '/ruff-pre-commit/{f=1} f && /rev = /{gsub(/[^0-9.]/,"",$3); print $3; exit}' prek.toml)"
if [ -n "$ruff_version" ] && [ "$(ruff --version 2>/dev/null)" != "ruff $ruff_version" ]; then
  uv tool install --quiet "ruff==$ruff_version"
fi
